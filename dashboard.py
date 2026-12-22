"""LAN dashboard for NVT. Keep camera and doorbell traffic on the TX3."""
import mq_house
import asyncio
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import ssl
import subprocess
import urllib.request

ROOT = Path('/opt/nvt')
CLOUD = 'https://mq-dashboard-ipad.tvnguyen2k7.workers.dev'
DIGEST = '9fe8f4f4f82897d4fd8fbedcf7ab236b32b59885e5916f1d97b503a0b1ae594f'
VERSION = 'v1.0.1'
UI = """
var nvtTimer,nvtWatch,nvtImage,nvtRing=0,nvtBusy=false;
function nvtCancel(){
 clearTimeout(nvtTimer);clearTimeout(nvtWatch);
 if(nvtImage){nvtImage.onload=nvtImage.onerror=null;nvtImage.removeAttribute('src');nvtImage=null}
}
function nvtNext(gen){
 if(document.hidden||gen!==camGen5||!media5)return;
 var x=nvtImage=new Image(),t=Date.now();
 function retry(){
  if(nvtImage!==x)return;
  nvtCancel();camText5('Đang chờ hình mới…');
  nvtTimer=setTimeout(function(){nvtNext(gen)},350)
 }
 x.onerror=retry;
 x.onload=function(){
  if(x!==nvtImage||gen!==camGen5)return;
  clearTimeout(nvtWatch);nvtImage=null;
  media5.getContext('2d').drawImage(x,0,0,768,432);
  camText5('Trực tiếp');
  nvtTimer=setTimeout(function(){nvtNext(gen)},Math.max(0,98-Date.now()+t))
 };
 nvtWatch=setTimeout(retry,2500);x.src='/camera.jpg?t='+t
}
function frame(){
 var full=pop==='cam',target=full?$('camArea5'):$('livebox');
 if(!target||document.hidden||(!full&&($('cam').hidden||cfg.standbyOnly||cfg.mode==='calendar'))){
  if(media5)stopMedia5();
  $('preview').hidden=!cfg.standby;$('placeholder').hidden=!!cfg.standby;
  if(cfg.standby&&$('preview').getAttribute('src')!==cfg.standby)$('preview').src=cfg.standby;
  return
 }
 $('preview').hidden=$('placeholder').hidden=true;
 if(!media5){
  media5=document.createElement('canvas');media5.width=768;media5.height=432;
  media5.style.cssText='display:block;width:100%;height:100%;object-fit:contain;background:#07121d';
  target.appendChild(media5);camText5('Đang kết nối…');nvtNext(camGen5)
 }else if(media5.parentNode!==target)target.appendChild(media5)
}
function camSettings5(){
 modal('cameraSetup','<div class=row><h2>Camera cổng · TX3</h2><button onclick="closeBox()">Hủy</button></div><p>EZVIZ C1C · 768 × 432 · Mạng nội bộ</p>'+field('time5','Tự đóng sau (giây)',cfg.timeout,'number')+'<label>Khung bên phải<select id=view5><option value=calendar>Lịch</option><option value=live>Camera</option><option value=both>Lịch và camera</option></select></label>'+check('pause5','Chỉ phát khi mở camera',cfg.standbyOnly)+check('ringNvt','Tự mở khi có chuông MQTT',localStorage.nvtBell!=='off')+'<button id=saveCam5>Lưu</button><button id=testCam5>Thử chuông</button><button id=watch5>Xem camera</button>');
 $('view5').value=cfg.mode;
 $('saveCam5').onclick=function(){
  cfg.timeout=Math.round(clip(+$('time5').value||30,5,600));cfg.mode=$('view5').value;
  cfg.standbyOnly=$('pause5').checked;localStorage.nvtBell=$('ringNvt').checked?'on':'off';
  save();closeBox();layout();frame()
 };
 $('testCam5').onclick=function(){camera(true,{timeout:cfg.timeout})};
 $('watch5').onclick=function(){camera(false)}
}
function pollBell5(){
 if(nvtBusy||document.hidden||localStorage.nvtBell==='off'||pop==='pair'||editing||demo)return;
 var x=new XMLHttpRequest();nvtBusy=true;x.open('GET','/api/status');x.timeout=3000;
 x.onloadend=function(){nvtBusy=false};
 x.onload=function(){
  if(x.status!==200||document.hidden||localStorage.nvtBell==='off'||demo||editing)return;
  var s=JSON.parse(x.responseText);
  if(s.ring&&s.ring>nvtRing&&s.now-s.ring>=0&&s.now-s.ring<6&&(!pop||pop==='month'||pop==='cam')){
   nvtRing=s.ring;camera(true)
  }
 };x.send()
}
document.addEventListener('visibilitychange',function(){if(document.hidden)stopMedia5();else{frame();pollBell5()}});
setInterval(pollBell5,1000);
"""

def build(raw):
    if hashlib.sha256(raw).hexdigest()!=DIGEST:
        raise ValueError('Dashboard Cloudflare đã thay đổi. Giữ nguyên bản đang chạy.')
    s=raw.decode()
    def cut(a,b,replacement):
        nonlocal s
        i=s.index(a)
        s=s[:i]+replacement+s[s.index(b,i):]
    cut('function camSettings5()', 'var media5=', '')
    cut('function frame(){var full=', 'function gateChoice5()', UI)
    cut('function pollBell5(){if(asleep6', 'function field(', '')
    cut("+(cfg.standby&&(!c.stream5", "+'</div><button hidden id=startVideo>", '')
    cut(';(function(){var b=document.getElementById(\'build11\')', '</script>', "$('build11').onclick=function(){camera(false)};")
    s=s.replace('v1.0.0 ↻',VERSION+' · Camera').replace('Tải lại Dashboard','Xem camera cổng')
    s=s.replace('function stopMedia5(){','function stopMedia5(){nvtCancel();')
    s=s.replace("if(cfg.mode==='calendar'||cfg.standbyOnly||source5!==cfg.stream5)", "if(cfg.mode==='calendar'||cfg.standbyOnly)")
    s=s.replace("if(s.ring&&s.ring!==ring", "if(localStorage.nvtBell!=='off'&&s.ring&&s.ring!==ring")
    s=s.replace("  api('command',{platform:d.platform,deviceId:d.id,capability:c.id,value:true,gate:true}", "  if(pop!=='cam')camera(false);\n  api('command',{platform:d.platform,deviceId:d.id,capability:c.id,value:true,gate:true}")
    s=s.replace('function poll(){if(asleep6', 'var nvtLocal=false;function poll(){if(nvtLocal||asleep6')
    s=s.replace('function pair(){if(', 'function pair(){nvtLocal=false;if(')
    s=s.replace('<details id=demoOptions>', '<button id=nvtOnly type=button>Chỉ xem camera TX3</button><details id=demoOptions>')
    s=s.replace("$('sample').onclick=function(){", "$('nvtOnly').onclick=function(){nvtLocal=true;closeBox();camera(false)};$('sample').onclick=function(){")
    s=s.replace("$('sync').onclick=function(){if(demo)", "$('sync').onclick=function(){if(nvtLocal)return pair();if(demo)")
    return s

def application(ip, password, html, port=8443):
    from aiohttp import web, ClientSession, ClientTimeout, DummyCookieJar, WSMsgType
    from yarl import URL
    import secrets
    from aiohttp import CookieJar
    from collections import OrderedDict
    sessions=OrderedDict()
    origin='https://'+ip+':'+str(port)
    auth='Basic '+base64.b64encode(('admin:'+password).encode()).decode()
    token='__Host-nvtSession' if port==8443 else '__Host-nvtPad'
    app=web.Application(client_max_size=2**20)
    async def resources(app):
        nonlocal http
        async with ClientSession(cookie_jar=DummyCookieJar(),timeout=ClientTimeout(total=26)) as http:
            yield
    http=None
    app.cleanup_ctx.append(resources)
    headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Frame-Options':'DENY',
             'X-Content-Type-Options':'nosniff'}

    async def handle(req):
        if req.headers.get('Host')!=origin[8:] or req.headers.get('Origin',origin)!=origin:
            raise web.HTTPForbidden()
        path=req.path
        sid=req.cookies.get(token,'')
        if path=='/solar':
            if req.headers.get('Origin')!=origin or sid not in sessions:
                raise web.HTTPForbidden()
        elif not hmac.compare_digest(req.headers.get('Authorization','').encode(),auth.encode()):
            raise web.HTTPUnauthorized(headers={'WWW-Authenticate':'Basic realm="NVT Dashboard"'})
        if path in mq_house.IMAGES and req.method in ('GET','HEAD'):
            return mq_house.image_response(ROOT,path)
        if path=='/':
            if sid not in sessions:
                sid=secrets.token_urlsafe(32)
                sessions[sid]=CookieJar()
                if len(sessions)>20:
                    sessions.popitem(last=False)
            response=web.Response(text=html,content_type='text/html',headers=headers)
            response.set_cookie(token,sid,secure=True,httponly=True,samesite='Strict',path='/')
            return response
        if path in ('/camera.jpg','/api/status'):
            async with http.get('http://'+ip+':8080'+path,headers={'Authorization':auth},
                                allow_redirects=False,timeout=3) as r:
                return web.Response(body=await r.read(),status=r.status,headers=headers,
                                    content_type='image/jpeg' if path=='/camera.jpg' else 'application/json')
        if sid not in sessions:
            return web.Response(status=401,text='{}')
        jar=sessions[sid]
        if path=='/state' and not len(jar):
            return web.json_response({},status=401,headers=headers)
        url=URL(CLOUD+path)
        upstream={'User-Agent':'NVT-Home-Server/1.0.1','Origin':CLOUD,'Referer':CLOUD+'/'}
        cookies=jar.filter_cookies(url).output(header='',sep=';').strip()
        if cookies:
            upstream['Cookie']=cookies
        if path=='/solar':
            async with http.ws_connect(CLOUD.replace('https:', 'wss:')+path,headers=upstream,heartbeat=25) as remote:
                ws=web.WebSocketResponse(heartbeat=25)
                await ws.prepare(req)
                async def transfer(src,dst):
                    async for msg in src:
                        if msg.type==WSMsgType.TEXT:
                            await dst.send_str(msg.data)
                        elif msg.type==WSMsgType.BINARY:
                            await dst.send_bytes(msg.data)
                tasks=[asyncio.create_task(transfer(a,b)) for a,b in ((ws,remote),(remote,ws))]
                try:
                    await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for t in tasks:
                        t.cancel()
                    await asyncio.gather(*tasks,return_exceptions=True)
                    await ws.close()
                return ws
        if req.headers.get('X-MQ')!='1':
            raise web.HTTPForbidden()
        upstream['X-MQ']='1'
        if req.method=='POST':
            upstream['Content-Type']=req.content_type
        async with http.request(req.method,url,data=await req.read() if req.method=='POST' else None,
                                headers=upstream,allow_redirects=False) as r:
            jar.update_cookies(r.cookies,url)
            if path=='/logout':
                jar.clear()
            return web.Response(body=await r.read(),status=r.status,headers=headers,content_type='application/json')

    for path in mq_house.IMAGES:
        app.router.add_get(path,handle)
    for path in ['/', '/camera.jpg','/api/status','/solar','/state']:
        app.router.add_get(path,handle)
    for name in ['pair','prefs','mq-config','command','sync','learn','logout']:
        app.router.add_post('/'+name,handle)
    return app


def install_dashboard():
    from install import run, write
    if os.geteuid():
        raise SystemExit('Cần sudo')
    os.umask(0o077)
    ip=json.loads((ROOT/'nvt.json').read_text())['ip']
    with urllib.request.urlopen(urllib.request.Request(CLOUD+'/',headers={'User-Agent':'NVT-Home-Server/1.0.1'}),timeout=25) as r:
        html=build(r.read(200000))
    run('apt-get','update')
    run('apt-get','install','-y','--no-install-recommends','python3-aiohttp','openssl')
    run('/usr/bin/python3','-c','from aiohttp import web; import yarl')
    cert=ROOT/'dashboard.crt'
    key=ROOT/'dashboard.key'
    if not key.exists() and not cert.exists():
        run('openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','365',
            '-subj','/CN='+ip,'-addext','subjectAltName=IP:'+ip,
            '-addext','basicConstraints=critical,CA:FALSE','-addext','extendedKeyUsage=serverAuth',
            '-out',str(cert),'-keyout',str(key))
    if not key.exists() or not cert.exists():
        sys.exit('Cần kiểm tra cặp chứng chỉ Dashboard')
    if ('IP Address:'+ip) not in subprocess.check_output(
            ['openssl','x509','-in',str(cert),'-noout','-ext','subjectAltName'], text=True).strip().splitlines()[-1].strip().split(', '):
        sys.exit('IP đã thay đổi, cần cấp lại chứng chỉ Dashboard')
    mq_house.install_images(ROOT,CLOUD,write)
    write(ROOT/'dashboard.html',html,0o644)
    write(ROOT/'dashboard.py',Path(__file__).read_bytes(),0o644)
    write(Path('/etc/systemd/system/nvt-dashboard.service'),"""[Unit]
Description=NVT LAN Dashboard
Wants=nvt.service
After=network-online.target nvt.service
[Service]
DynamicUser=yes
WorkingDirectory=/opt/nvt
LoadCredential=config:/opt/nvt/nvt.json
LoadCredential=cert:/opt/nvt/dashboard.crt
LoadCredential=key:/opt/nvt/dashboard.key
ExecStart=/usr/bin/python3 /opt/nvt/dashboard.py
Restart=on-failure
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
UMask=0077
[Install]
WantedBy=multi-user.target
""",0o644)
    run('systemctl','daemon-reload')
    run('systemctl','enable','nvt-dashboard')
    run('systemctl','restart','nvt-dashboard')
    import time
    time.sleep(4)
    run('systemctl','is-active','nvt-dashboard')
    run('openssl','x509','-in',str(cert),'-noout','-fingerprint','-sha256')
    print('https://'+ip+':8443/ · admin')


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--ipad']:
        from aiohttp import web
        d=Path(os.environ['CREDENTIALS_DIRECTORY'])
        cfg=json.loads((d/'config').read_text())
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version=ctx.maximum_version=ssl.TLSVersion.TLSv1_2
        ctx.set_alpn_protocols(['http/1.1'])
        ctx.load_cert_chain(d/'cert',d/'key')
        web.run_app(application(cfg['ip'],cfg['password'],(ROOT/'dashboard.html').read_text(),8444),
                    host=cfg['ip'],port=8444,ssl_context=ctx,access_log=None)
    elif len(sys.argv)>1:
        import install,uuid
        if len(sys.argv)!=3 or sys.argv[1]!='--usb-root-uuid':
            sys.exit('Cần --usb-root-uuid UUID')
        install.check(str(uuid.UUID(sys.argv[2])))
        install_dashboard()
    else:
        from aiohttp import web
        d=Path(os.environ['CREDENTIALS_DIRECTORY'])
        cfg=json.loads((d/'config').read_text())
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(d/'cert',d/'key')
        web.run_app(application(cfg['ip'],cfg['password'],(ROOT/'dashboard.html').read_text()),
                    host=cfg['ip'],port=8443,ssl_context=ctx,access_log=None)
