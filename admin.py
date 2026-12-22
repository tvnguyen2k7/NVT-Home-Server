"""TX3 administration, separate HTTPS listener. No shell or user-defined paths."""
import asyncio, base64, hashlib, hmac, ipaddress, json, os, re, secrets
import ssl, subprocess, sys, tempfile, time, uuid
from pathlib import Path
from urllib.parse import urlsplit
from aiohttp import web, ClientSession, ClientTimeout

ROOT=Path('/opt/nvt')
STATE=Path('/var/lib/private/nvt')
SESSION=STATE/'lan-session.json'
CAM=ROOT/'nvt-camera.json'
LAN=ROOT/'lan.py'
AUTH=ROOT/'admin.auth'
UNIT=Path('/etc/systemd/system/nvt-admin.service')
SERVICES=('nvt','nvt-camera','mosquitto','nvt-wifi','nvt-dashboard')
REPO='tvnguyen2k7/NVT-Home-Server'
HEAD={'Cache-Control':'no-store','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer',
      'X-Content-Type-Options':'nosniff'}
SERVICE="""[Unit]
Description=NVT local HTTPS administration
After=network-online.target nvt.service
Wants=nvt.service
[Service]
ExecStart=/usr/bin/python3 -I /opt/nvt/admin.py serve
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectHome=yes
ProtectSystem=strict
ReadWritePaths=/opt/nvt /var/lib/private/nvt
ReadOnlyPaths=/opt/nvt/admin.py /opt/nvt/admin.auth /opt/nvt/nvt.json /opt/nvt/dashboard.key
ProtectKernelTunables=yes
ProtectControlGroups=yes
CapabilityBoundingSet=CAP_DAC_OVERRIDE CAP_CHOWN
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
UMask=0077
[Install]
WantedBy=multi-user.target
"""

def read(path):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        return f.read(131072)

def obj(path):
    return json.loads(read(path))

def write(path,data,mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.fchmod(f.fileno(),mode)
            if path==SESSION:
                st=STATE.stat()
                os.fchown(f.fileno(),st.st_uid,st.st_gid)
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)

def key(password,salt):
    if not isinstance(password,str) or not 12<=len(password)<=128:
        raise ValueError
    return hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000,32)

def crypt(password,data,decode=False):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    magic=b'NVT9'
    if decode:
        if not data.startswith(magic) or len(data)>65536:
            raise ValueError
        return AESGCM(key(password,data[4:20])).decrypt(data[20:32],data[32:],magic)
    salt,iv=os.urandom(16),os.urandom(12)
    return magic+salt+iv+AESGCM(key(password,salt)).encrypt(iv,data,magic)

def private(ip):
    return any(ipaddress.IPv4Address(ip) in ipaddress.ip_network(net)
               for net in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))

def snapshot():
    return dict(session=obj(SESSION) if SESSION.exists() else None,
                source=obj(CAM)['paths']['c1c']['source'])

def validate(d):
    s=d['session']
    if s is not None:
        if (not private(s['ip']) or type(s['control']) is not bool or
            not re.fullmatch(r'[ -~]{1,16384}',s['cookie']) or
            set(s)-{'ip','control','ids','cookie'} or not isinstance(s.get('ids',[]),list)
            or not all(re.fullmatch(r'(CHG|GTIL)[A-Za-z0-9_-]+',v) for v in s.get('ids',[]))):
            raise ValueError
    u=urlsplit(d['source'])
    if u.scheme!='rtsp' or not private(u.hostname) or len(d['source'])>2048:
        raise ValueError

def ctl(*args):
    subprocess.run(['systemctl',*args],check=True,timeout=45,stdout=subprocess.DEVNULL)

def restart(name):
    if name not in SERVICES:
        raise ValueError
    ctl('restart',name+'.service')
    time.sleep(3)
    ctl('is-active','--quiet',name+'.service')

def install_changes(changes,services,ip):
    old={p:read(p) if p.exists() else None for p in changes}
    try:
        for p,data in changes.items():
            if data is None:
                p.unlink(missing_ok=True)
            else:
                write(p,data,0o644 if p==LAN else 0o600)
        for name in services:
            restart(name)
        if 'nvt' in services:
            import http.client
            with_http=http.client.HTTPConnection(ip,8080,timeout=5)
            try:
                with_http.request('GET','/dashboard')
                if with_http.getresponse().status!=401:
                    raise ValueError
            finally:
                with_http.close()
    except Exception:
        for p,data in old.items():
            if data is None:
                p.unlink(missing_ok=True)
            else:
                write(p,data,0o644 if p==LAN else 0o600)
        for name in services:
            ctl('restart',name+'.service')
        raise

def restore(d,ip):
    validate(d)
    cam=obj(CAM)
    cam['paths']['c1c']['source']=d['source']
    install_changes({CAM:json.dumps(cam).encode(),SESSION:json.dumps(d['session']).encode()
                     if d['session'] is not None else None},['nvt-camera','nvt'],ip)

def version(data):
    return tuple(map(int,re.search(r"'v1[.]0[.]1 · Camera','v(\d+)[.](\d+)[.](\d+) · Camera'",data.decode()).groups()))

async def fetch(url):
    async with ClientSession(timeout=ClientTimeout(total=18)) as http:
        async with http.get(url,allow_redirects=False) as r:
            if r.status!=200:
                raise ValueError
            data=await r.read()
            if len(data)>131072:
                raise ValueError
            return data

async def latest():
    sha=json.loads(await fetch('https://api.github.com/repos/'+REPO+'/git/ref/heads/main'))['object']['sha']
    if not re.fullmatch('[a-f0-9]{40}',sha):
        raise ValueError
    code=await fetch('https://raw.githubusercontent.com/'+REPO+'/'+sha+'/lan.py')
    compile(code,'lan.py','exec')
    return sha,code

def tag(code):
    return '.'.join(map(str,version(code)))

async def overview(ip,password):
    auth='Basic '+base64.b64encode(('admin:'+password).encode()).decode()
    h={}
    try:
        async with ClientSession(timeout=ClientTimeout(total=4)) as http:
            async with http.get('http://'+ip+':8080/api/health',headers={'Authorization':auth},allow_redirects=False) as r:
                h=await r.json()
    except Exception:
        pass
    s=obj(SESSION) if SESSION.exists() else {}
    return dict(health=h,ipad=s.get('ip'),control=s.get('control'),version=tag(read(LAN)))

def app(ip,password,secret):
    site=web.Application(client_max_size=100000)
    host=ip+':8445'
    lock=asyncio.Lock()
    failures=[]
    candidate=None
    async def handle(req):
        nonlocal candidate
        if req.host!=host:
            raise web.HTTPForbidden()
        if req.method=='GET':
            nonce=secrets.token_urlsafe(20)
            return web.Response(text=HTML.replace('NONCE',nonce),content_type='text/html',
                headers={**HEAD,'Content-Security-Policy':"default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'nonce-"+nonce+"'; frame-ancestors 'none'; base-uri 'none'"})
        if req.headers.get('Origin')!='https://'+host or req.content_type!='application/json':
            raise web.HTTPForbidden()
        def reply(status=200,**data):
            return web.json_response(data,status=status,headers=HEAD)
        if lock.locked():
            return reply(409,error='Máy chủ đang bận, thử lại sau.')
        async with lock:
            now=time.monotonic()
            failures[:]=[t for t in failures if now-t<60]
            if len(failures)>=6:
                return reply(429,error='Chờ 60 giây rồi thử lại.')
            try:
                d=await req.json()
                valid=hmac.compare_digest(await asyncio.to_thread(key,d['password'],secret[:16]),secret[16:])
            except Exception:
                valid=False
            if not valid:
                failures.append(now)
                return reply(401,error='Sai mật khẩu quản trị.')
            action=d.get('action')
            try:
                if action=='status':
                    return reply(**await overview(ip,password))
                if action=='restart':
                    await asyncio.to_thread(restart,d['name'])
                elif action=='backup':
                    data=snapshot()
                    validate(data)
                    blob=await asyncio.to_thread(crypt,d['passphrase'],json.dumps(data).encode())
                    return web.Response(body=blob,content_type='application/octet-stream',headers=HEAD)
                elif action=='restore':
                    encrypted=base64.b64decode(d['data'],validate=True)
                    raw=await asyncio.to_thread(crypt,d['passphrase'],encrypted,True)
                    await asyncio.to_thread(restore,json.loads(raw),ip)
                elif action=='check':
                    candidate=None
                    sha,code=await latest()
                    newer=version(code)>version(read(LAN))
                    if newer:
                        candidate=(sha,code)
                    return reply(newer=newer,sha=sha,version=tag(code))
                elif action=='update':
                    if not candidate or candidate[0]!=d['sha'] or version(candidate[1])<=version(read(LAN)):
                        return reply(409,error='Vui lòng kiểm tra lại phiên bản.')
                    code=candidate[1]
                    candidate=None
                    await asyncio.to_thread(install_changes,{LAN:code},['nvt'],ip)
                else:
                    raise ValueError
                return reply(done=True)
            except Exception as exc:
                print('Admin error',type(exc).__name__,flush=True)
                return reply(400,error='Thao tác chưa hoàn tất. Kiểm tra tệp, mật khẩu, dịch vụ hoặc kết nối.')
    site.router.add_get('/admin',handle,allow_head=False)
    site.router.add_post('/admin',handle)
    return site

HTML="""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NVT · Quản trị TX3</title><style>
*{box-sizing:border-box}body{background:#091622;color:#eff8ff;font:16px/1.5 -apple-system,Segoe UI,sans-serif;margin:auto;padding:32px 5%;max-width:1120px}
small,b{color:#78e7d2}small{letter-spacing:2px}h1{margin:6px 0 18px;font-size:30px}h2{font-size:19px;margin:0 0 12px}
p{color:#b6cddd;font-size:15px}main{display:grid;grid-template-columns:1fr 1fr;gap:16px}
section{padding:20px;border-radius:18px;background:#142c40;min-width:0;border:1px solid #264156}
input,button{max-width:100%;border:0;border-radius:10px;padding:12px;margin:5px 4px 5px 0;font:inherit}
input{background:#081c2d;color:white;border:1px solid #3b6078;width:100%}button{background:#78e7d2;color:#062330;font-weight:600;cursor:pointer}
button.alt{background:#254c64;color:white}button:disabled{opacity:.45}#login{max-width:440px}#note{position:sticky;top:0;background:#091622;color:#ffce87;padding:10px 0;z-index:3}
#stats{font-size:19px;white-space:pre-line}#events{max-height:230px;overflow:auto;white-space:pre-line}
[hidden]{display:none!important}@media(max-width:720px){main{display:block}section{margin-bottom:14px}}
</style><small>NVT HOME SERVER &nbsp; / &nbsp; TX3 MINI</small><h1>Quản trị máy chủ</h1>
<section id="login"><label>Mật khẩu quản trị HTTPS<input id="pw" type="password" autocomplete="current-password"></label><button id="enter">Đăng nhập</button></section>
<div id="note" role="status"></div>
<main id="panel" hidden>
<section><h2>Tổng quan <b id="ver"></b></h2><div id="stats"></div><p id="devices"></p>
<button id="refresh">Làm mới</button><button class="alt" id="exit">Đăng xuất</button></section>
<section><h2>Dịch vụ</h2><p>Chọn dịch vụ cần khởi động lại. Kết nối liên quan sẽ gián đoạn ngắn.</p>
<div id="services"></div></section>
<section><h2>Sao lưu và khôi phục</h2><p>Gồm nguồn RTSP, phiên Gateway, quyền iPad và ID Solar. Giữ mật khẩu sao lưu riêng để mở lại tệp.</p>
<label>Mật khẩu sao lưu · 12–128 ký tự<input type="password" autocomplete="new-password" id="pass"></label>
<button id="backup">Tải bản sao mã hóa</button><input type="file" id="file" accept=".nvt">
<button id="restore" class="alt">Khôi phục từ tệp</button></section>
<section><h2>Cập nhật Dashboard LAN</h2><p id="info">Kiểm tra mã lan.py trên nhánh main của NVT-Home-Server.</p>
<button id="check">Kiểm tra GitHub</button><button id="update" hidden>Cài phiên bản mới</button>
<h2 style="margin-top:22px">Nhật ký trong RAM</h2><div id="events"></div></section>
</main><script nonce="NONCE">
function el(id){return document.getElementById(id)}
var password='',sha='',expiry,busy=false
function logout(){password='';sha='';el('pw').value=el('pass').value=el('file').value='';el('panel').hidden=true;el('login').hidden=false;el('note').textContent='';el('update').hidden=true;clearTimeout(expiry)}
function draw(d){
 var h=d.health,c=h.camera||{};
 el('panel').hidden=false;el('login').hidden=true;el('pw').value='';
 el('ver').textContent='v'+d.version;
 el('stats').textContent=h.service==null?'Chưa đọc được dịch vụ NVT':(h.temp==null?'—':h.temp+' °C')+' · '+h.ram+' MiB RAM trống · '+h.free+' GiB ổ trống';
 el('devices').textContent='iPad '+(d.ipad||'chưa ghép')+' · '+(d.control?'Cho phép điều khiển':'Chỉ xem')+' · '+(h.gateway_status||'Chưa có kết quả Gateway')+' · '+(h.solar||'MQ chưa rõ')+' · '+(c.active?c.fps_5s+' fps':'Camera nghỉ hoặc chưa rõ');
 el('events').textContent=(h.events||[]).map(function(e){return new Date(e[0]*1000).toLocaleString()+' · '+e[1]+(e[2]?' đã phục hồi':' gián đoạn')}).join('\\n')||'Chưa có sự kiện'
}
async function run(action,extra){
 if(busy)return;
 if(action==='status'&&!password)password=el('pw').value;
 if(!password){el('note').textContent='Nhập mật khẩu quản trị.';return}
 busy=true;clearTimeout(expiry);el('note').textContent='Đang xử lý…';
 try{
 var r=await fetch('/admin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.assign({password:password,action:action},extra||{}))});
 if(r.status===401)logout();
 if(!r.ok)throw Error((await r.json()).error||'Yêu cầu thất bại');
 if(!password)return;
 if(action==='backup'){
 var a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download='TX3-'+Date.now()+'.nvt';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(a.href)},60000)
 }else{
 var d=await r.json();
 if(action==='status')draw(d);
 if(action==='check'){sha=d.sha;el('info').textContent=(d.newer?'Có bản mới v':'GitHub v')+d.version+' · '+sha.slice(0,10);el('update').hidden=!d.newer}
 if(action==='update')el('update').hidden=true
 }
 el('note').textContent=action==='status'?'Dữ liệu lúc '+new Date().toLocaleTimeString():'Đã hoàn tất. Nhấn Làm mới để xem trạng thái.'
 }catch(e){el('note').textContent=e.message}
 finally{busy=false;el('pass').value='';expiry=setTimeout(logout,300000)}
}
el('enter').onclick=el('refresh').onclick=function(){run('status')};
el('pw').onkeydown=function(e){if(e.key==='Enter')run('status')};
el('exit').onclick=logout;
window.addEventListener('pagehide',logout);
var names={'nvt':'Máy chủ NVT','nvt-camera':'Camera','mosquitto':'MQTT','nvt-wifi':'Giám sát Wi-Fi','nvt-dashboard':'Dashboard HTTPS'};
Object.keys(names).forEach(function(k){var b=document.createElement('button');b.className='alt';b.textContent=names[k];b.onclick=function(){if(confirm('Khởi động lại '+names[k]+'?'))run('restart',{name:k})};el('services').appendChild(b)});
el('check').onclick=function(){run('check')};
el('update').onclick=function(){if(confirm('Cài Dashboard '+sha.slice(0,10)+' và khởi động lại NVT?'))run('update',{sha:sha})};
el('backup').onclick=function(){if(el('pass').value.length<12)return alert('Cần ít nhất 12 ký tự');run('backup',{passphrase:el('pass').value})};
el('restore').onclick=function(){
 var f=el('file').files[0];if(!f||f.size>65536)return alert('Chọn tệp .nvt hợp lệ');
 if(!confirm('Thay thế phiên Gateway, quyền iPad, MQ và nguồn camera bằng bản sao đã chọn? NVT và camera sẽ khởi động lại.'))return;
 var reader=new FileReader();reader.onload=function(){run('restore',{passphrase:el('pass').value,data:reader.result.split(',')[1]})};reader.readAsDataURL(f)
}
</script></html>"""

def setup(identifier):
    import install,lan
    install.check(identifier)
    for p in (ROOT/'dashboard.crt',ROOT/'dashboard.key',CAM,ROOT/'nvt.json',LAN,STATE):
        if not p.exists():
            sys.exit('Thiếu '+str(p))
    if not Path('/usr/bin/python3').exists():
        sys.exit('Cần python3')
    if subprocess.call(['/usr/bin/python3','-I','-c','import aiohttp; from cryptography.hazmat.primitives.ciphers.aead import AESGCM'],stderr=subprocess.DEVNULL):
        install.run('apt-get','install','-y','--no-install-recommends','python3-cryptography','python3-aiohttp')
    cfg=obj(ROOT/'nvt.json')
    if not AUTH.exists():
        pw=lan.masked_token('Tạo mật khẩu quản trị riêng (12–128 ký tự): ')
        if not 12<=len(pw)<=128 or pw==cfg['password'] or pw!=lan.masked_token('Nhập lại mật khẩu quản trị: '):
            sys.exit('Cần mật khẩu riêng, đủ dài và nhập trùng khớp.')
        salt=os.urandom(16)
        write(AUTH,salt+key(pw,salt))
    if version(read(Path(__file__).with_name('lan.py'))) < (1,0,9):
        sys.exit('Cần Dashboard LAN từ v1.0.9')
    lan.install_lan(identifier)
    install.write(ROOT/'admin.py',Path(__file__).read_bytes(),0o600)
    install.write(UNIT,SERVICE,0o644)
    ctl('daemon-reload')
    ctl('enable','nvt-admin.service')
    ctl('restart','nvt-admin.service')
    time.sleep(3)
    ctl('is-active','--quiet','nvt-admin.service')
    install.run('openssl','x509','-in',str(ROOT/'dashboard.crt'),'-noout','-fingerprint','-sha256')
    print('https://'+cfg['ip']+':8445/admin')

if __name__=='__main__':
    if os.geteuid():
        sys.exit('Cần sudo')
    if sys.argv[1:]==['serve']:
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(ROOT/'dashboard.crt',ROOT/'dashboard.key')
        cfg=obj(ROOT/'nvt.json')
        if not private(cfg['ip']):
            sys.exit('Cần IP LAN')
        web.run_app(app(cfg['ip'],cfg['password'],read(AUTH)),host=cfg['ip'],port=8445,ssl_context=ctx,access_log=None)
    elif len(sys.argv)==3 and sys.argv[1]=='install':
        setup(str(uuid.UUID(sys.argv[2])))
    else:
        sys.exit('sudo python3 admin.py install UUID')
