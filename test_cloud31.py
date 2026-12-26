import asyncio,json,ssl,hashlib,tempfile,time,subprocess as sp,types,os,ast
from pathlib import Path
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
import nvt_cloud as n
async def test():
    cfg=dict(ip='127.0.0.1',host='nvt-home.example.workers.dev',iss='https://test.cloudflareaccess.com',aud='123',emails=['owner@example.com'])
    k=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    auth=n.Access(cfg)
    auth.client.get_signing_key_from_jwt=lambda t:types.SimpleNamespace(key=k.public_key())
    def tok(**kw):
        fields=dict(email=cfg['emails'][0],iss=cfg['iss'],aud=cfg['aud'],exp=int(time.time())+120)
        fields.update(kw)
        return jwt.encode(fields,k,algorithm='RS256')
    for bad in (tok(email='bad@example.com'),tok(aud='wrong'),tok(iss='bad'),tok(exp=2),'junk'):
        assert not await auth.verify(bad)
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)
        sp.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(p/'key'),'-out',str(p/'cert'),'-subj','/CN=localhost'],check=True,stderr=sp.DEVNULL)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(p/'cert',p/'key')
        fp=hashlib.sha256(ssl.PEM_cert_to_DER_cert((p/'cert').read_text())).digest()
        async def upstream(req):
            assert not req.headers.get('X-Wall-Edit') and not req.headers.get('X-NVT-JWT')
            if req.path=='/login':
                assert req.headers['Origin']=='https://127.0.0.1:8446'
                r=web.json_response({'ok':True});r.set_cookie('__Host-nvt22','x'*43);return r
            if req.path=='/':return web.Response(text='<style></style>setInterval(externalState6,2000)',content_type='text/html')
            assert req.cookies.get('__Host-nvt22')=='x'*43
            return web.json_response({'ring':1,'ok':True})
        app=web.Application();app.router.add_route('*','/{rest:.*}',upstream)
        runner=web.AppRunner(app)
        await runner.setup()
        site=web.TCPSite(runner,'127.0.0.1',8446,ssl_context=ctx)
        await site.start()
        try:
            async with TestClient(TestServer(n.bridge(cfg,auth,fp,b'test',{}))) as cl:
                h={'X-NVT-Site':cfg['host'],'X-Wall-Edit':'ignore'}
                assert (await cl.get('/',headers=h)).status==403
                h['X-NVT-JWT']=tok()
                for path in ['/admin','/wall-editor','/camera.jpg','/api/status','/cam-wall','/lan/tabs','/ez-frame','/login']:
                    assert (await cl.get(path,headers=h)).status==404
                assert (await cl.post('/login',headers=h)).status==403
                h['X-NVT-Origin']='https://'+cfg['host']
                assert '12000' in await (await cl.get('/',headers=h)).text()
                r=await cl.post('/login',headers=h,json={})
                assert r.status==200 and '__Host-nvt22' not in r.cookies
                h['Cookie']='__Host-nvtcloud='+r.cookies['__Host-nvtcloud'].value
                assert await (await cl.get('/lan/state',headers=h)).json()=={'ok':True}
                assert (await cl.get('/api/bms',headers=h)).status==200
                assert (await cl.post('/lan/command',headers=h,json={})).status==200
        finally:await runner.cleanup()
if __name__=='__main__':
    asyncio.run(test())
    print('Access, TLS proxy, cookies, allowlist, BMS, command mock OK')
