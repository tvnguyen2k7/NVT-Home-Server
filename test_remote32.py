import asyncio,base64,hashlib,ssl,subprocess,tempfile,time
from pathlib import Path
from aiohttp import web
from aiohttp.test_utils import TestServer,TestClient
import nvt_remote as t

async def run(p):
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(p/'key'),'-out',str(p/'cert'),'-subj','/CN=localhost'],check=True,stderr=subprocess.DEVNULL)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(p/'cert',p/'key')
    fp=hashlib.sha256(ssl.PEM_cert_to_DER_cert((p/'cert').read_text())).hexdigest()
    async def upstream(req):
        assert not req.headers.get('X-NVT-Edge')
        if req.path=='/login':
            assert await req.json()==dict(name='test',password='demo-password',remember=False)
            r=web.json_response({'ok':True});r.set_cookie('__Host-nvt22','x'*43);return r
        assert req.cookies.get('__Host-nvt22')=='x'*43
        if req.path=='/me':return web.json_response({'uid':'abc'})
        return web.json_response({'ring':True,'ok':True})
    app=web.Application()
    app.router.add_route('*','/{tail:.*}',upstream)
    runner=web.AppRunner(app)
    await runner.setup()
    try:
        await web.TCPSite(runner,'127.0.0.1',8446,ssl_context=ctx).start()
        cfg=dict(ip='127.0.0.1',host='example.workers.dev',cert=fp,edge='a'*64)
        m=t.Manager(p/'data')
        def do(op,**kw):return m.manage(dict(op=op,name='test',uid='abc',**kw))
        seed=do('begin')['seed']
        otp=t.TOTP(base64.b32decode(seed),6,t.SHA1(),30)
        now=int(time.time())
        do('confirm',otp=otp.generate(now-30).decode())
        assert not do('view')['allowed']
        async with TestClient(TestServer(t.bridge(cfg,m,{}))) as c:
            h={'X-NVT-Site':cfg['host'],'X-NVT-IP':'192.0.2.5'}
            assert (await c.get('/',headers=h)).status==403
            h['X-NVT-Edge']=cfg['edge']
            for path in ['/admin','/camera.jpg','/wall-editor','/api/status']:
                assert (await c.get(path,headers=h)).status==404
            assert (await c.post('/login',headers=h)).status==403
            h['X-NVT-Origin']='https://'+cfg['host']
            assert 'Authenticator' in await (await c.get('/',headers=h)).text()
            d=dict(name='test',password='demo-password',otp=otp.generate(now).decode())
            r=await c.post('/login',headers=h,json=d)
            assert r.status==200 and '__Host-nvt22' not in r.cookies
            h['Cookie']=t.COOKIE+'='+r.cookies[t.COOKIE].value
            assert (await c.post('/login',headers=h,json=d)).status==401
            assert await (await c.get('/lan/state',headers=h)).json()=={'ok':True}
            assert (await c.get('/api/bms',headers=h)).status==200
            h['X-Account']='abc'
            cmd=dict(platform='smart',deviceId='door',capability='switch',value=True)
            assert (await c.post('/lan/command',headers=h,json=cmd)).status==403
            do('channels',allowed=[t.channel(cmd)])
            assert (await c.post('/lan/command',headers=h,json=cmd)).status==200
            assert (await c.post('/lan/command',headers=h,json=dict(cmd,deviceId='gate'))).status==403
            do('kick',sid=do('view')['sessions'][0]['sid'])
            assert (await c.get('/me',headers=h)).status==401
            assert t.Manager(p/'data').db['users']['test']['last']==now//30
            do('disable')
            assert not do('view')['enabled']
            for _ in range(4):m.attempt('test','192.0.2.5')
            try:m.attempt('test','192.0.2.5')
            except web.HTTPTooManyRequests:pass
            else:raise AssertionError
    finally:await runner.cleanup()
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:asyncio.run(run(Path(folder)))
    print('NVT Personal tests OK')
