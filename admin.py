"""TX3 administration, separate HTTPS listener. No shell or user-defined paths."""
import asyncio, base64, hashlib, hmac, ipaddress, json, os, re, secrets
import ssl, subprocess, sys, tempfile, time, uuid
from pathlib import Path
from urllib.parse import urlsplit
from aiohttp import web, ClientSession, ClientTimeout, DummyCookieJar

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
ReadOnlyPaths=/opt/nvt/admin.py /opt/nvt/dashboard.key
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
    if not isinstance(password,str) or not 8<=len(password)<=128:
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

ARCHIVE=ROOT/'archive'
WORKER='https://mq-dashboard-ipad.tvnguyen2k7.workers.dev'
CAMERAS=('c1c','cam2','cam3','cam4')

def cameras():
    return {k:v['source'] for k,v in obj(CAM)['paths'].items() if k in CAMERAS}

def camera_config(paths):
    if 'c1c' not in paths or set(paths)-set(CAMERAS):
        raise ValueError
    cam=obj(CAM)
    for k in CAMERAS:
        if k not in paths:
            cam['paths'].pop(k,None)
            continue
        validate(dict(session=None,source=paths[k]))
        cam['paths'].setdefault(k,dict(rtspTransport='tcp',sourceOnDemand=True))['source']=paths[k]
    users=[u for u in cam['authInternalUsers'] if u['user']=='admin']
    if len(users)!=1:
        raise ValueError
    u=users[0]
    u['permissions']=[a for a in u['permissions'] if a.get('path') not in CAMERAS or a.get('action')!='read']
    u['permissions'] += [dict(action='read',path=k) for k in paths]
    return json.dumps(cam).encode()

def archives():
    return sorted([p.name for p in ARCHIVE.glob('*.nvt') if re.fullmatch(r'[0-9]{10}\.nvt',p.name)],reverse=True)

def archive(force=False):
    ARCHIVE.mkdir(mode=0o700,exist_ok=True)
    now=int(time.time())
    files=archives()
    if files and not (ARCHIVE/'local.key').exists():
        raise ValueError
    if files and not force and 0<=now-int(files[0][:10])<86400:
        return
    data=snapshot()
    validate(data)
    if force and files and local_data(files[0])==data:
        return
    k=ARCHIVE/'local.key'
    if not k.exists():
        if files:
            raise ValueError
        write(k,secrets.token_hex(32).encode())
    while (ARCHIVE/(str(now)+'.nvt')).exists():
        now+=1
    write(ARCHIVE/(str(now)+'.nvt'),crypt(read(k).decode(),json.dumps(data).encode()))
    for old in archives()[7:]:
        (ARCHIVE/old).unlink()

def local_data(name):
    if name not in archives():
        raise ValueError
    data=json.loads(crypt(read(ARCHIVE/'local.key').decode(),read(ARCHIVE/name),True))
    validate(data)
    return data

def metrics(prev):
    vals=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    total,idle=sum(vals),sum(vals[3:5])
    cpu=None
    if prev and total>prev[0]:
        cpu=max(0,min(100,round(100*(1-(idle-prev[1])/(total-prev[0])),1)))
    mem={k:int(v.split()[0]) for k,v in (line.split(':') for line in Path('/proc/meminfo').read_text().splitlines())}
    ram=round(100*(1-mem['MemAvailable']/mem['MemTotal']),1)
    try:
        temp=round(int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000,1)
    except (OSError,ValueError):
        temp=None
    return (total,idle),[int(time.time()),cpu,ram,temp]

def service_status():
    try:
        out=subprocess.run(['systemctl','is-active',*SERVICES],capture_output=True,text=True,timeout=4)
        return dict(zip(SERVICES,out.stdout.splitlines()))
    except (OSError,subprocess.TimeoutExpired):
        return {}

def check_clients(clients,primary):
    if not isinstance(clients,dict) or len(clients)>16 or primary in clients:
        raise ValueError
    for address,role in clients.items():
        if not private(address) or role not in ('view','control'):
            raise ValueError


def update_access(request,server_ip):
    cfg=obj(SESSION)
    address=request['address']
    role=request['role']
    if (not cfg.get('cookie') or not isinstance(address,str) or
        not private(address) or address in (cfg['ip'],server_ip)):
        raise ValueError
    clients=dict(cfg.get('clients',{}))
    if request.get('previous')!=clients.get(address):
        raise ValueError
    if role=='remove':
        del clients[address]
    else:
        clients[address]=role
    check_clients(clients,cfg['ip'])
    archive(True)
    if cfg!=obj(SESSION):
        raise ValueError
    write(SESSION,json.dumps(dict(cfg,clients=clients)).encode())
    return clients


async def configure(d):
    from http.cookies import SimpleCookie
    old=obj(SESSION) if SESSION.exists() else {}
    ip=d['ipad']
    if not isinstance(ip,str) or not private(ip) or type(d['control']) is not bool:
        raise ValueError
    clients=old.get('clients',{})
    check_clients(clients,ip)
    sid=old.get('cookie','')
    gateway,token=[re.sub(r'^Bearer\s+','',d.get(k,'').strip(),flags=re.I) for k in ('gateway','mq')]
    ids=re.split(r'[,;\s]+',d.get('ids','').strip()) if d.get('ids','').strip() else []
    if len(ids)!=len(set(ids)) or len(ids)>100 or not all(re.fullmatch(r'(CHG|GTIL)[a-zA-Z0-9_-]+',v) for v in ids):
        raise ValueError
    if gateway and old.get('ids') and not token:
        raise ValueError
    async with ClientSession(timeout=ClientTimeout(total=24),cookie_jar=DummyCookieJar()) as client:
        async def call(path,body=None):
            nonlocal sid
            h={'X-MQ':'1','Origin':WORKER,'Referer':WORKER+'/','Cookie':sid,'Content-Type':'text/plain;charset=UTF-8'}
            async with client.request('POST' if body else 'GET',WORKER+path,headers=h,
                    data=json.dumps(body) if body else None,allow_redirects=False) as r:
                if r.status!=200:
                    raise ValueError
                if r.cookies:
                    jar=SimpleCookie()
                    jar.load(sid)
                    jar.update(r.cookies)
                    sid='; '.join(k+'='+v.coded_value for k,v in jar.items() if v['max-age']!='0')
                if not body:
                    return await r.json(content_type=None)
        if gateway:
            sid=''
            await call('/pair',dict(code=gateway))
        if not sid:
            raise ValueError
        if token:
            if not ids:
                raise ValueError
            await call('/mq-config',dict(key=token,ids=','.join(ids)))
        elif ids!=old.get('ids',[]):
            raise ValueError
        state=await call('/state')
        if not isinstance(state.get('devices'),list) or ids and (not state.get('solarEnabled') or set(state.get('mqIds') or [])!=set(ids)):
            raise ValueError
    cfg=dict(ip=ip,cookie=sid,control=d['control'],ids=ids,clients=clients)
    validate(dict(session=cfg,source=snapshot()['source']))
    if old!=(obj(SESSION) if SESSION.exists() else {}):
        raise ValueError
    write(SESSION,json.dumps(cfg).encode())

def snapshot():
    return dict(cameras=cameras(),session=obj(SESSION) if SESSION.exists() else None,
                source=obj(CAM)['paths']['c1c']['source'])

def validate(d):
    s=d['session']
    if s is not None:
        check_clients(s.get('clients',{}),s['ip'])
        if (not private(s['ip']) or type(s['control']) is not bool or
            not re.fullmatch(r'[ -~]{1,16384}',s['cookie']) or
            set(s)-{'ip','control','ids','cookie','clients'} or not isinstance(s.get('ids',[]),list)
            or not all(re.fullmatch(r'(CHG|GTIL)[A-Za-z0-9_-]+',v) for v in s.get('ids',[]))):
            raise ValueError
    if not isinstance(d['source'],str) or any(ord(c)<33 for c in d['source']):
        raise ValueError
    u=urlsplit(d['source'])
    if u.port==0:
        raise ValueError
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
                write(p,data,0o644 if p.suffix=='.py' else 0o600)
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
                write(p,data,0o644 if p.suffix=='.py' else 0o600)
        for name in services:
            ctl('restart',name+'.service')
        raise

def restore(d,ip):
    validate(d)
    paths=d.get('cameras',dict(cameras(),c1c=d['source']))
    config=camera_config(paths)
    install_changes({CAM:config,SESSION:json.dumps(d['session']).encode()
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

async def runtime_files(sha,code):
    # Only application modules executed by the unprivileged dashboard services.
    files={LAN:code}
    for name in ('server.py','dashboard.py','mq_house.py'):
        data=await fetch('https://raw.githubusercontent.com/'+REPO+'/'+sha+'/'+name)
        compile(data,name,'exec')
        files[ROOT/name]=data
    return files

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
    history=[]
    health={'error':False}
    tickets={}
    async def lifetime(app):
        ready=asyncio.Event()
        async def sample():
            prev=None
            while True:
                try:
                    prev,point=metrics(prev)
                    history.append(point)
                    del history[:-1440]
                    async with lock:
                        await asyncio.to_thread(archive)
                    health['error']=False
                except Exception as exc:
                    health['error']=True
                    print('Monitor:',type(exc).__name__,flush=True)
                ready.set()
                await asyncio.sleep(60 if prev else 120)
        task=asyncio.create_task(sample())
        await ready.wait()
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    site.cleanup_ctx.append(lifetime)
    async def handle(req):
        nonlocal candidate,secret,password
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
                tickets_copy=[k for k,v in tickets.items() if v<now]
                for k in tickets_copy:
                    del tickets[k]
                valid=(d.get('action')=='status' and d.get('ticket') in tickets) or hmac.compare_digest(await asyncio.to_thread(key,d['password'],secret[:16]),secret[16:])
            except Exception:
                valid=False
            if not valid:
                failures.append(now)
                return reply(401,error='Sai mật khẩu quản trị.')
            action=d.get('action')
            try:
                if action=='passwd':
                    kind=d.get('kind')
                    try:
                        result=await asyncio.to_thread(apply_password,kind,d.get('new'),d.get('confirm'),True)
                    except PasswordError as err:
                        return reply(400,error=str(err))
                    if kind=='admin':
                        secret=result
                    else:
                        password=d['new']
                    tickets.clear()
                    return reply(done=True)
                if action=='status':
                    ticket=d.get('ticket')
                    if ticket not in tickets or not ticket:
                        ticket=secrets.token_urlsafe(32)
                        tickets[ticket]=now+310
                    cfg=obj(SESSION) if SESSION.exists() else {}
                    return reply(**await overview(ip,password),services=await asyncio.to_thread(service_status),
                        history=history,archives=archives(),archiveError=health['error'],ticket=ticket,
                        ids=cfg.get('ids',[]),cameras=list(cameras()),caller=req.remote,
                        clients=cfg.get('clients',{}),paired=bool(cfg.get('cookie')))
                if action=='access':
                    try:
                        clients=await asyncio.to_thread(update_access,d,ip)
                    except (ValueError,KeyError,FileNotFoundError):
                        return reply(400,error='Kiểm tra IP nội bộ, tránh IP iPad chính và TX3. Làm mới nếu quyền đã đổi.')
                    return reply(done=True,clients=clients)
                if action=='configure':
                    await asyncio.to_thread(archive,True)
                    await configure(d)
                elif action=='camera':
                    paths=cameras()
                    name=d['camera']
                    if name not in CAMERAS:
                        raise ValueError
                    if d.get('remove') and name!='c1c':
                        del paths[name]
                    else:
                        paths[name]=d['source']
                    config=camera_config(paths)
                    await asyncio.to_thread(archive,True)
                    services=['nvt-camera','nvt'] if name=='c1c' else ['nvt-camera']
                    await asyncio.to_thread(install_changes,{CAM:config},services,ip)
                elif action=='local':
                    data=await asyncio.to_thread(local_data,d['name'])
                    await asyncio.to_thread(archive,True)
                    await asyncio.to_thread(restore,data,ip)
                elif action=='restart':
                    await asyncio.to_thread(restart,d['name'])
                elif action=='backup':
                    data=snapshot()
                    validate(data)
                    blob=await asyncio.to_thread(crypt,d['passphrase'],json.dumps(data).encode())
                    return web.Response(body=blob,content_type='application/octet-stream',headers=HEAD)
                elif action=='restore':
                    encrypted=base64.b64decode(d['data'],validate=True)
                    raw=await asyncio.to_thread(crypt,d['passphrase'],encrypted,True)
                    data=json.loads(raw)
                    validate(data)
                    await asyncio.to_thread(archive,True)
                    await asyncio.to_thread(restore,data,ip)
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
                    files=await runtime_files(d['sha'],code)
                    services=['nvt']
                    if files[ROOT/'dashboard.py']!=read(ROOT/'dashboard.py'):
                        services.insert(0,'nvt-dashboard')
                    await asyncio.to_thread(install_changes,files,services,ip)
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
body{background:radial-gradient(ellipse at 8% 0,#153a48,transparent 48%),radial-gradient(ellipse at 96% 20%,#1b304b,transparent 55%),#071521;background-attachment:fixed;max-width:1250px}
section{background:rgba(20,43,62,.76);border:1px solid #ffffff20;box-shadow:0 12px 36px #0002;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px)}
#note{background:#0b1f30ed;padding:8px 14px;border-radius:12px;margin:12px 0}#note:empty{display:none}
.wide{grid-column:1/-1}.metrics{display:flex;flex-wrap:wrap;margin:0 -6px}.metric{flex:1;min-width:180px;padding:14px;margin:6px;border-radius:14px;background:#06182794}.metric strong{display:block;font-size:26px}.metric canvas{width:100%;height:85px;display:block}
label{display:block;font-size:14px;color:#bdd3e1;margin-top:9px}input[type=checkbox]{width:auto}
#services button{display:block;width:100%;text-align:left;margin:7px 0}#services span{float:right;color:#f7bd76}#services span.good{color:#72edd6}#services span.bad{color:#ff9499}
select{width:100%;padding:12px;border-radius:10px;border:1px solid #3b6078;background:#091d2b;color:#fff;font:inherit}
a{color:#88ead8;display:inline-block;margin:0 16px 6px 0}button:hover{filter:brightness(1.14)}button:active{transform:scale(.98)}
#aclRows>div{display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding:10px 0;border-bottom:1px solid #ffffff1c}
#aclRows b{flex:1;min-width:145px}#aclRows button{font-size:14px;padding:8px 12px}
#aclRows .remove{color:#ffbda8;background:#492e38}
#aclRows span{min-width:120px}#aclEntry{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
#aclEntry input,#aclEntry select{flex:1;min-width:150px;width:auto}
</style><small>NVT HOME SERVER &nbsp; / &nbsp; TX3 MINI &nbsp; / &nbsp; ADMIN 1.1.4</small><h1>Quản trị máy chủ</h1>
<section id="login"><label>Mật khẩu quản trị HTTPS<input id="pw" type="password" autocomplete="current-password"></label><button id="enter">Đăng nhập</button></section>
<div id="note" role="status"></div>
<main id="panel" hidden>
<section class="wide"><h2>Hiệu năng · 24 giờ qua</h2><div class="metrics"><div class="metric">CPU<strong id="cpuVal"></strong><canvas width="560" height="170" id="cpu"></canvas></div><div class="metric">RAM đã dùng<strong id="ramVal"></strong><canvas width="560" height="170" id="ram"></canvas></div><div class="metric">Nhiệt độ<strong id="tempVal"></strong><canvas width="560" height="170" id="temp"></canvas></div></div><p id="stamp">Mẫu mỗi phút · Lưu trong RAM</p></section><section><h2>Tổng quan <b id="ver"></b></h2><div id="stats"></div><p id="devices"></p>
<button id="refresh">Làm mới</button><button class="alt" id="exit">Đăng xuất</button></section>
<section><h2>Dịch vụ</h2><p>Chọn dịch vụ cần khởi động lại. Kết nối liên quan sẽ gián đoạn ngắn.</p>
<div id="services"></div></section>
<section class="wide"><h2>Quyền truy cập Dashboard</h2>
<p id="who"></p><div id="aclRows"></div>
<p>Chỉ thêm IP của thiết bị tin cậy. Nên đặt IP cố định trên router. Quyền này áp dụng cho Gateway và MQ Solar trên Dashboard LAN.</p>
<div id="aclEntry"><input id="addr" aria-label="IPv4 thiết bị" placeholder="IPv4 thiết bị">
<select id="role" aria-label="Quyền"><option value="view">Chỉ xem</option><option value="control">Điều khiển</option></select>
<button id="addClient">Thêm thiết bị</button></div></section>
<section><h2>Gateway và MQ Solar</h2>
<p>Để trống token để giữ phiên. Nếu ghép Gateway mới, nhập lại token MQ và danh sách ID hiện có.</p>
<label>IPv4 iPad<input id="ipad"></label>
<label><input id="control" type="checkbox"> Cho phép điều khiển qua HTTP trong LAN</label>
<label>Gateway Token<input autocomplete="off" type="password" id="gw"></label>
<label>Device ID · CHG trước, GTIL sau<input id="ids"></label>
<label>MQ Solar API Token<input autocomplete="off" type="password" id="mq"></label>
<button id="savecfg">Kiểm tra và lưu</button></section>
<section><h2>Camera trong mạng nhà</h2><div id="links"></div>
<p>Chọn vị trí rồi nhập URL RTSP đầy đủ để thêm hoặc thay camera. Chuông cửa dùng C1C. Camera bổ sung xem qua HLS.</p>
<select id="cam"><option value="c1c">C1C · Camera cổng</option><option value="cam2">Camera 2</option><option value="cam3">Camera 3</option><option value="cam4">Camera 4</option></select>
<label>RTSP · IPv4 nội bộ<input id="source" type="password" autocomplete="off" placeholder="rtsp://…"></label>
<button id="savecam">Lưu camera</button><button id="deletecam" class="alt" disabled>Gỡ camera</button>
<h2 style="margin-top:24px">Bản sao trên TX3</h2>
<p id="archiveStatus"></p><select id="copies"></select><button class="alt" id="local">Khôi phục bản đã chọn</button></section>
<section><h2>Sao lưu và khôi phục</h2><p>Gồm nguồn RTSP, phiên Gateway, quyền iPad và ID Solar. Giữ mật khẩu sao lưu riêng để mở lại tệp.</p>
<label>Mật khẩu sao lưu · 8–128 ký tự<input type="password" autocomplete="new-password" id="pass"></label>
<button id="backup">Tải bản sao mã hóa</button><input type="file" id="file" accept=".nvt">
<button id="restore" class="alt">Khôi phục từ tệp</button></section>
<section><h2>Cập nhật ứng dụng NVT</h2><p id="info">Kiểm tra GitHub · Cập nhật Dashboard LAN, máy chủ, Dashboard HTTPS và ảnh MQ. Quản trị và hệ điều hành cập nhật riêng.</p>
<button id="check">Kiểm tra GitHub</button><button id="update" hidden>Cài phiên bản mới</button>
<h2 style="margin-top:22px">Nhật ký trong RAM</h2><div id="events"></div></section>
<section><h2>Đổi mật khẩu</h2>
<label>Tài khoản<select id="kind"><option value="admin">Quản trị HTTPS</option><option value="web">Dashboard và luồng camera NVT</option></select></label>
<p id="rules"></p>
<label>Mật khẩu Admin hiện tại<input id="currentPass" type="password" autocomplete="current-password" maxlength="128"></label>
<label>Mật khẩu mới<input id="newPass" type="password" autocomplete="new-password" maxlength="128"></label>
<label>Nhập lại mật khẩu mới<input id="confirmPass" type="password" autocomplete="new-password" maxlength="128"></label>
<button id="changePass">Đổi mật khẩu</button></section>
</main><script nonce="NONCE">
function el(id){return document.getElementById(id)}
var password='',sha='',expiry,busy=false
function clearPass(){el('currentPass').value=el('newPass').value=el('confirmPass').value=''}
el('kind').onchange=function(){
 clearPass();
 el('rules').textContent=this.value==='admin'?'8–128 ký tự ASCII, có thể dùng dấu câu. Đổi xong cần đăng nhập lại.':'8–96 chữ cái không dấu hoặc chữ số. Dashboard và camera sẽ gián đoạn vài giây. Mật khẩu EZVIZ giữ nguyên.'
};
el('kind').onchange();
el('changePass').onclick=function(){
 if(!el('currentPass').value){el('note').textContent='Nhập lại mật khẩu Admin hiện tại.';return}
 run('passwd',{kind:el('kind').value,password:el('currentPass').value,new:el('newPass').value,confirm:el('confirmPass').value})
};
function logout(){clearPass();el('aclRows').textContent='';el('addr').value='';el('role').value='view';ticket='';loaded=false;['source','gw','mq','ids','ipad'].forEach(function(k){el(k).value=''}) ;password='';sha='';el('pw').value=el('pass').value=el('file').value='';el('panel').hidden=true;el('login').hidden=false;el('note').textContent='';el('update').hidden=true;clearTimeout(expiry)}
function draw(d){
 refreshView(d);el('stamp').textContent='Mẫu mỗi phút · Lưu trong RAM · Làm mới 15 giây · '+new Date().toLocaleTimeString();var h=d.health,c=h.camera||{};
 el('panel').hidden=false;el('login').hidden=true;el('pw').value='';
 el('ver').textContent='LAN v'+d.version;
 el('stats').textContent=h.service==null?'Chưa đọc được dịch vụ NVT':(h.temp==null?'—':h.temp+' °C')+' · '+h.ram+' MiB RAM trống · '+h.free+' GiB ổ trống';
 el('devices').textContent='iPad '+(d.ipad||'chưa ghép')+' · '+(d.control?'Cho phép điều khiển':'Chỉ xem')+' · '+(h.gateway_status||'Chưa có kết quả Gateway')+' · '+(h.solar||'MQ chưa rõ')+' · '+(c.active?c.fps_5s+' fps':'Camera nghỉ hoặc chưa rõ');
 el('events').textContent=(h.events||[]).map(function(e){return new Date(e[0]*1000).toLocaleString()+' · '+e[1]+(e[2]?' đã phục hồi':' gián đoạn')}).join('\\n')||'Chưa có sự kiện'
}
async function run(action,extra,auto){
 if(busy){if(!auto)el('note').textContent='Đang tải dữ liệu. Vui lòng thử lại.';return}
 if(action==='status'&&!password)password=el('pw').value;
 if(!password){el('note').textContent='Nhập mật khẩu quản trị.';return}
 busy=true;if(!auto){clearTimeout(expiry);el('note').textContent='Đang xử lý…'}
 try{
 var r=await fetch('/admin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.assign({password:auto?'':password,ticket:auto?ticket:'',action:action},extra||{}))});
 if(r.status===401)logout();
 if(!r.ok)throw Error((await r.json()).error||'Yêu cầu thất bại');
 if(!password)return;
 if(action==='backup'){
 var a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download='TX3-'+Date.now()+'.nvt';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(a.href)},60000)
 }else{
 var d=await r.json();
 if(action==='passwd'&&d.done){logout();el('note').textContent='Đã đổi mật khẩu. Vui lòng đăng nhập lại.';return}
 if(action==='status')draw(d);
 if(action==='access'){renderClients(d.clients);el('addr').value='';el('role').value='view'}
 if(d.done&&['configure','local','restore'].indexOf(action)>=0)loaded=false;
 if(action==='check'){sha=d.sha;el('info').textContent=(d.newer?'Có bản mới v':'GitHub v')+d.version+' · '+sha.slice(0,10);el('update').hidden=!d.newer}
 if(action==='update')el('update').hidden=true
 }
 if(!auto)el('note').textContent=action==='access'?'Đã lưu quyền. Tải lại Dashboard trên thiết bị vừa cấp quyền.':action==='status'?'Dữ liệu lúc '+new Date().toLocaleTimeString():'Đã hoàn tất. Nhấn Làm mới để xem trạng thái.'
 }catch(e){el('note').textContent=e.message}
 finally{busy=false;if(action==='passwd')clearPass();if(!auto){if(action==='configure'){el('gw').value=el('mq').value=''}if(action==='camera')el('source').value='';if(action==='backup'||action==='restore')el('pass').value='';expiryAt=Date.now()+300000;expiry=setTimeout(logout,300000)}}
}
el('enter').onclick=el('refresh').onclick=function(){run('status')};
el('pw').onkeydown=function(e){if(e.key==='Enter')run('status')};
el('exit').onclick=logout;
window.addEventListener('pagehide',logout);
var names={'nvt':'Máy chủ NVT','nvt-camera':'Camera','mosquitto':'MQTT','nvt-wifi':'Giám sát Wi-Fi','nvt-dashboard':'Dashboard HTTPS'};
Object.keys(names).forEach(function(k){var b=document.createElement('button');b.className='alt';b.textContent=names[k];var dot=document.createElement('span');dot.id='svc-'+k;b.appendChild(dot);b.onclick=function(){if(confirm('Khởi động lại '+names[k]+'?'))run('restart',{name:k})};el('services').appendChild(b)});
el('check').onclick=function(){run('check')};
el('update').onclick=function(){if(confirm('Cài ứng dụng NVT '+sha.slice(0,10)+' và khởi động lại NVT?'))run('update',{sha:sha})};
el('backup').onclick=function(){if(Array.from(el('pass').value).length<8||Array.from(el('pass').value).length>128)return alert('Cần 8–128 ký tự');run('backup',{passphrase:el('pass').value})};
el('restore').onclick=function(){
 var f=el('file').files[0];if(!f||f.size>65536)return alert('Chọn tệp .nvt hợp lệ');
 if(!confirm('Thay thế phiên Gateway, quyền iPad, MQ và nguồn camera bằng bản sao đã chọn? NVT và camera sẽ khởi động lại.'))return;
 var reader=new FileReader();reader.onload=function(){run('restore',{passphrase:el('pass').value,data:reader.result.split(',')[1]})};reader.readAsDataURL(f)
}
var ticket='',loaded=false,expiryAt=0;
function chart(id,rows,index,color,unit){
 var a=el(id),ctx=a.getContext('2d'),w=a.width,h=a.height;
 ctx.clearRect(0,0,w,h);ctx.lineWidth=2;
 for(var i=0;i<4;i++){ctx.strokeStyle='#294659';ctx.beginPath();ctx.moveTo(0,6+i*(h-12)/3);ctx.lineTo(w,6+i*(h-12)/3);ctx.stroke()}
 var last=null,t=Date.now()/1000;ctx.fillStyle=ctx.strokeStyle=color;ctx.lineWidth=4;
 if(rows.length)t=rows[rows.length-1][0];
 rows.forEach(function(r){if(r[index]==null||r[0]<t-86400)return;
 var x=6+(w-12)*(1-(t-r[0])/86400),y=h-6-(h-12)*Math.min(100,Math.max(0,r[index]))/100;
 if(last&&r[0]-last[2]<150){ctx.beginPath();ctx.moveTo(last[0],last[1]);ctx.lineTo(x,y);ctx.stroke()}
 last=[x,y,r[0],r[index]]});
 if(last){ctx.beginPath();ctx.arc(last[0],last[1],6,0,2*Math.PI);ctx.fill()}
 el(id+'Val').textContent=last?last[3]+unit:'Đang đo'
}
var primaryIP='',primaryCan=false,clientIP='',roles={};
function changeAccess(address,role){
 if(!address||address===primaryIP)return alert('Nhập IP khác iPad chính.');
 var label=role==='remove'?'Thu hồi quyền của ':role==='control'?'Cho phép điều khiển thiết bị và cổng từ ':'Chỉ cho xem từ ';
 if(confirm(label+address+'?'))run('access',{address:address,role:role,previous:roles[address]||null})
}
function renderClients(list){
 roles=list;var box=el('aclRows');box.textContent='';
 function row(ip,role,main){
  var r=document.createElement('div'),title=document.createElement('b'),tag=document.createElement('span');
  title.textContent=ip+(main?' · iPad chính':ip===clientIP?' · Máy này':'');
  tag.textContent=role==='control'?'Điều khiển':'Chỉ xem';r.appendChild(title);r.appendChild(tag);
  function add(text,to,cls){var b=document.createElement('button');b.className=cls;b.textContent=text;b.onclick=function(){changeAccess(ip,to)};r.appendChild(b)}
  if(!main){add(role==='control'?'Chuyển sang chỉ xem':'Cho điều khiển',role==='control'?'view':'control','alt');add('Thu hồi','remove','remove')}
  box.appendChild(r)
 }
 if(primaryIP)row(primaryIP,primaryCan?'control':'view',true);
 Object.keys(list).forEach(function(ip){row(ip,list[ip],false)})
}
el('addClient').onclick=function(){var ip=el('addr').value.trim();if(roles[ip])return alert('IP đã có trong danh sách. Đổi quyền ở dòng tương ứng.');changeAccess(ip,el('role').value)};
function refreshView(d){
 primaryIP=d.ipad;primaryCan=d.control;clientIP=d.caller;
 el('who').textContent='IP đang truy cập Admin · '+clientIP;
 renderClients(d.clients);
 el('addClient').disabled=!d.paired;
 el('gw').placeholder=d.paired?'******** · Đã ghép':'Chưa ghép';
 el('mq').placeholder=d.paired&&d.ids.length?'******** · Đã cấu hình':'Chưa cấu hình';
 if(!loaded&&clientIP!==primaryIP&&!roles[clientIP])el('addr').value=clientIP;

 ticket=d.ticket;
 chart('cpu',d.history,1,'#70e7cf','%');chart('ram',d.history,2,'#81bafa','%');chart('temp',d.history,3,'#ffbe76',' °C');
 Object.keys(names).forEach(function(k){var v=d.services[k],node=el('svc-'+k);
 node.textContent=v==='active'?'● Đang chạy':v==='inactive'?'● Đã dừng':v==='failed'?'● Lỗi':v||'Chưa rõ';node.className=v==='active'?'good':v==='failed'||v==='inactive'?'bad':''});
 if(!loaded){el('ipad').value=d.ipad||'';el('ids').value=d.ids.join(', ');el('control').checked=d.control;loaded=true}
 var copies=el('copies'),before=copies.value;
 if(copies.dataset.items!==d.archives.join()){
 copies.textContent='';copies.dataset.items=d.archives.join();
 d.archives.forEach(function(k){var o=new Option(new Date(parseInt(k,10)*1000).toLocaleString(),k);copies.add(o)});
 if(d.archives.indexOf(before)>=0)copies.value=before}
 el('local').disabled=!copies.value;
 el('archiveStatus').textContent=d.archiveError?'Chưa sao lưu hoặc thu thập được số liệu. Kiểm tra nhật ký.':'Mỗi 24 giờ và trước khi đổi cấu hình · '+d.archives.length+'/7 bản. Tải bản riêng về máy để dự phòng hỏng thẻ.';
 el('links').textContent='';d.cameras.forEach(function(k){if(!/^(c1c|cam[234])$/.test(k))return;var a=document.createElement('a');a.href='http://'+location.hostname+':8888/'+k+'/';a.target='_blank';a.rel='noopener noreferrer';a.textContent=k.toUpperCase()+' ↗';el('links').appendChild(a)})
}
el('savecfg').onclick=function(){if(confirm('Xác minh và lưu cấu hình mới cho iPad?'))run('configure',{ipad:el('ipad').value.trim(),control:el('control').checked,gateway:el('gw').value,mq:el('mq').value,ids:el('ids').value})};
el('cam').onchange=function(){el('deletecam').disabled=this.value==='c1c';el('source').value=''};
function setCamera(remove){if(confirm((remove?'Gỡ ':'Thay nguồn ')+el('cam').value+' và khởi động lại dịch vụ camera?'))run('camera',{camera:el('cam').value,remove:remove,source:el('source').value.trim()})}
el('savecam').onclick=function(){setCamera(false)};el('deletecam').onclick=function(){setCamera(true)};
el('local').onclick=function(){if(confirm('Thay thế cấu hình iPad, Gateway, MQ và camera bằng bản đã chọn?'))run('local',{name:el('copies').value})};
setInterval(function(){if(password&&ticket&&!busy&&!document.hidden&&Date.now()<expiryAt)run('status',{},true)},15000);
</script></html>"""

def change_password(kind):
    import lan
    if kind=='admin':
        prompt='Mật khẩu Admin mới (8–128 ký tự ASCII): '
    elif kind=='web':
        prompt='Mật khẩu Dashboard và luồng camera (8–96 chữ hoặc số ASCII): '
    else:
        sys.exit('Chọn admin hoặc web.')
    pw=lan.masked_token(prompt)
    try:
        apply_password(kind,pw,lan.masked_token('Nhập lại mật khẩu mới: '))
    except PasswordError as err:
        sys.exit(str(err))
    print('Đã đổi mật khẩu. Đăng nhập lại trên các thiết bị liên quan.')


class PasswordError(ValueError):
    pass

def apply_password(kind,pw,confirmation,online=False):
    if kind not in ('admin','web') or not isinstance(pw,str) or not re.fullmatch('[ -~]{8,128}',pw):
        raise PasswordError('Cần 8–128 ký tự ASCII in được.')
    cfg=obj(ROOT/'nvt.json')
    old=read(AUTH)
    if kind=='web' and not re.fullmatch('[A-Za-z0-9]{8,96}',pw):
        raise PasswordError('Cần 8–96 chữ hoặc số ASCII.')
    if not 8<=len(pw)<=128 or not pw.strip() or pw==cfg['password'] or hmac.compare_digest(key(pw,old[:16]),old[16:]):
        raise PasswordError('Cần mật khẩu mới khác hai mật khẩu đang dùng, từ 8 ký tự.')
    if pw!=confirmation:
        raise PasswordError('Hai lần nhập không khớp.')
    if kind=='admin':
        salt=os.urandom(16)
        changes={AUTH:salt+key(pw,salt)}
        units=['nvt-admin.service']
    else:
        cam=obj(CAM)
        users=[u for u in cam['authInternalUsers'] if u.get('user')=='admin']
        if len(users)!=1 or users[0].get('pass')!=cfg['password']:
            raise PasswordError('Cần kiểm tra cấu hình tài khoản camera trước khi đổi.')
        users[0]['pass']=cfg['password']=pw
        changes={ROOT/'nvt.json':json.dumps(cfg).encode(),CAM:json.dumps(cam).encode()}
        units=['nvt-camera.service','nvt.service','nvt-dashboard.service','nvt-admin.service']
        if Path('/etc/systemd/system/nvt-ipad.service').exists():
            units.append('nvt-ipad.service')
    if online:
        units.remove('nvt-admin.service')
    before={p:read(p) for p in changes}
    try:
        for path,data in changes.items():
            write(path,data)
        if not units:
            return changes[AUTH]
        ctl('restart',*units)
        time.sleep(4)
        for unit in units:
            ctl('is-active','--quiet',unit)
    except BaseException:
        for path,data in before.items():
            write(path,data)
        if units:
            ctl('restart',*units)
        raise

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
        pw=lan.masked_token('Tạo mật khẩu quản trị riêng (8–128 ký tự): ')
        if not 8<=len(pw)<=128 or not pw.strip() or pw==cfg['password'] or pw!=lan.masked_token('Nhập lại mật khẩu quản trị: '):
            sys.exit('Cần mật khẩu riêng, đủ dài và nhập trùng khớp.')
        salt=os.urandom(16)
        write(AUTH,salt+key(pw,salt))
    if version(read(Path(__file__).with_name('lan.py'))) < (1,1,4):
        sys.exit('Cần Dashboard LAN từ v1.1.4')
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
    elif len(sys.argv)==3 and sys.argv[1]=='passwd':
        change_password(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='install':
        setup(str(uuid.UUID(sys.argv[2])))
    else:
        sys.exit('sudo python3 admin.py install UUID')
