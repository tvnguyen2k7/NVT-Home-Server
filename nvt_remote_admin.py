"""Independent, opt-in Admin gateway for the existing NVT Cloud VPC tunnel."""
import asyncio
import base64
import getpass
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from aiohttp import ClientSession, ClientTimeout, DummyCookieJar, Fingerprint, web

BASE = Path('/etc/nvt-remote-admin')
CODE = Path('/usr/local/lib/nvt-remote-admin.py')
UNIT = Path('/etc/systemd/system/nvt-remote-admin.service')
ROOT = Path('/opt/nvt')
STATE = Path('/var/lib/nvt-remote-admin')
CLOUD_CONFIG = Path('/etc/nvt-cloud/access')
PORT = 18748
COOKIE = '__Host-nvtadmin'
HTTP_CLIENT = web.AppKey('client', ClientSession)
HEAD = {'Cache-Control':'private, no-store', 'X-Frame-Options':'DENY',
        'Referrer-Policy':'same-origin', 'X-Content-Type-Options':'nosniff'}
LOGIN = """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NVT Remote Admin</title><style>
body{background:#091622;color:#eff8ff;font:16px system-ui;display:grid;place-items:center;min-height:90vh}
form{width:min(84vw,360px);padding:24px;background:#142c40;border-radius:18px}
input,button{box-sizing:border-box;width:100%;padding:12px;margin:8px 0 16px;font:inherit;border-radius:8px;border:1px solid #527084}
button{background:#78e7d2;color:#062330;font-weight:bold}
p{color:#fbcaa1}</style><form action="/login" method="post">
<h1>NVT Remote Admin</h1><p>Đăng nhập riêng, sau đó dùng mật khẩu Admin TX3 hiện tại.</p>
<label>Mật khẩu Remote Admin<input name="password" type="password" autocomplete="current-password" required minlength="8" maxlength="128"></label>
<label>Mã Authenticator<input name="otp" autocomplete="one-time-code" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" required></label>
<button>Tiếp tục</button><p role="alert">MESSAGE</p></form></html>"""
UNIT_TEXT = """[Unit]
Description=NVT Remote Admin private VPC gateway
After=network-online.target nvt-admin.service
Wants=network-online.target
[Service]
DynamicUser=yes
StateDirectory=nvt-remote-admin
StateDirectoryMode=0700
LoadCredential=config:/etc/nvt-remote-admin/config.json
ExecStart=/usr/bin/python3 -I /usr/local/lib/nvt-remote-admin.py serve
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectKernelTunables=yes
ProtectControlGroups=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
UMask=0077
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
"""

def atomic(path, value, mode=0o600):
    if isinstance(value, str):
        value = value.encode()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(value)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
            os.replace(f.name, path)
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            Path(f.name).unlink(missing_ok=True)

def valid_password(value):
    return isinstance(value,str) and 8<=len(value)<=128 and bool(value.strip())

def password_hash(value, salt):
    return hashlib.pbkdf2_hmac('sha256', value.encode(), salt, 600000).hex()

def otp_step(seed, code, last, now=None):
    if not isinstance(code, str) or not re.fullmatch('[0-9]{6}', code):
        return None
    key = base64.b32decode(seed)
    step = int(time.time() if now is None else now)//30
    for candidate in (step, step-1, step+1):
        if candidate <= last:
            continue
        digest = hmac.digest(key, candidate.to_bytes(8,'big'), 'sha1')
        i = digest[-1] & 15
        value = (int.from_bytes(digest[i:i+4],'big') & 0x7fffffff) % 1000000
        if hmac.compare_digest(f'{value:06d}', code):
            return candidate
    return None

def source_bucket(ip):
    address = ipaddress.ip_address(ip)
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    if isinstance(address, ipaddress.IPv6Address):
        return str(ipaddress.ip_network((address,64),strict=False))
    return str(address)

class Sessions:
    """Public login, with durable per-source and global throttling."""
    def __init__(self, cfg, state):
        self.cfg, self.state = cfg, state
        self.rate_path = state.with_name('login-attempts.json')
        self.live = {}
        self.lock = asyncio.Lock()
        # Rate records contain only keyed hashes of source buckets, not raw IPs.
        self.attempts = json.loads(self.rate_path.read_text()) if self.rate_path.exists() else []
        if (not isinstance(self.attempts,list) or len(self.attempts)>20 or
            any(not isinstance(v,list) or len(v)!=2 or type(v[0]) not in (int,float) or
                not isinstance(v[1],str) or not re.fullmatch('[a-f0-9]{64}',v[1]) for v in self.attempts)):
            raise ValueError('Invalid login throttle state')
        self.last = int(state.read_text()) if state.exists() else cfg['enrolled_step']
        self.last = max(self.last, cfg['enrolled_step'])
    async def login(self, password, code, source):
        # Do not let a public request queue accumulate expensive password hashes.
        if self.lock.locked():
            return 429, None
        async with self.lock:
            now = time.time()
            key = hmac.new(bytes.fromhex(self.cfg['edge']),source_bucket(source).encode(),'sha256').hexdigest()
            # Keep at most 20 admitted attempts globally in the last minute and
            # 5 per IPv4 address/IPv6 /64. Persist before hashing; restart is not a reset.
            self.attempts = [v for v in self.attempts if now-v[0]<60]
            if len(self.attempts)>=20 or sum(v[1]==key for v in self.attempts)>=5:
                return 429, None
            self.attempts.append([now,key])
            atomic(self.rate_path,json.dumps(self.attempts))
            if not valid_password(password):
                return 401, None
            # Always hash a correctly-sized password before checking OTP.
            # Do not expose an OTP-validity timing oracle.
            digest = await asyncio.to_thread(password_hash,password,bytes.fromhex(self.cfg['salt']))
            step = otp_step(self.cfg['seed'],code,self.last)
            if not hmac.compare_digest(digest,self.cfg['password_hash']) or step is None:
                return 401, None
            atomic(self.state,str(step))
            self.last = step
            self.live.clear()
            token = secrets.token_urlsafe(32)
            self.live[token] = time.monotonic()+1800
            print('Remote Admin login accepted',flush=True)
            return 200, token
    def allowed(self, token):
        return self.live.get(token,0)>time.monotonic()

def redirect(path):
    return web.Response(status=303,headers={**HEAD,'Location':path})

def login_page(message='',status=200):
    return web.Response(status=status,text=LOGIN.replace('MESSAGE',message),content_type='text/html',
                        headers={**HEAD,'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})

# Never allow remote changes that can sever the shared recovery path or issue
# LAN-only Dashboard session tickets. Normal Admin and Tailscale tools remain.
def permitted(data):
    if not isinstance(data,dict) or not isinstance(data.get('action'),str):
        return False
    if data['action'] in {'cloud31','ops4','check','update','studio','adminHome29','adminOther30'}:
        return False
    if data['action']=='tool' and data.get('id') in {'tailscaled','tailscale'}:
        return data.get('op') in {'start','restart','auto'}
    return True

def dashboard_host_for(admin_host, candidate):
    if (not isinstance(candidate,str) or
        not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev',candidate) or
        candidate==admin_host):
        raise ValueError('Invalid or shared Dashboard Worker hostname')
    return candidate

def cloud_dashboard_host(admin_host):
    return dashboard_host_for(admin_host,json.loads(CLOUD_CONFIG.read_text())['host'])

def remote_admin_html(body, cfg):
    # Keep the original script nonce/CSP; do not mint LAN tickets or pass credentials
    # across origins. Dashboard must authenticate using its existing personal account.
    bar = b'<aside><p>Remote Admin: Cloudflare Tunnel chung. Link LAN/camera chi dung trong mang nha.</p>'
    if cfg.get('dashboard_host'):
        host = dashboard_host_for(cfg['host'],cfg['dashboard_host'])
        url = ('https://'+host+'/').encode('ascii')
        # Installed UI3 / Admin Home / Dashboard Options each define leave().
        # Early return prevents the LAN-only choice dialog and ticket request.
        body = body.replace(b'function leave(){',b'function leave(){location.assign("'+url+b'");return;',1)
        body = body.replace(b"el('url22').href='https://'+location.hostname+':8446/';",
                            b"el('url22').href='"+url+b"';")
        bar += b'<p><a href="'+url+b'" rel="noopener noreferrer">Ve Dashboard tu xa (dang nhap tai khoan Dashboard)</a></p>'
    bar += b'<form method="post" action="/logout"><button type="submit">Thoat Remote Admin</button></form></aside>'
    if b'</html>' not in body:
        raise ValueError('Unsupported Admin HTML')
    return body.replace(b'</html>',bar+b'</html>',1)

def bridge(cfg, sessions, upstream=None):
    app = web.Application(client_max_size=100000)
    base = 'https://'+cfg['ip']+':8445'
    pin = Fingerprint(bytes.fromhex(cfg['cert']))
    async def client(app):
        async with ClientSession(timeout=ClientTimeout(total=90),cookie_jar=DummyCookieJar()) as session:
            app[HTTP_CLIENT] = session
            yield
    app.cleanup_ctx.append(client)
    async def forward(req,data):
        headers = {'Origin':base,'Content-Type':'application/json'} if data is not None else {}
        async with app[HTTP_CLIENT].request(req.method,base+'/admin',json=data,headers=headers,
                                         ssl=pin,allow_redirects=False) as r:
            return r.status, dict(r.headers), await r.read()
    async def handle(req):
        h = req.headers
        if not hmac.compare_digest(h.get('X-NVT-Admin-Edge','').encode(),cfg['edge'].encode()) or h.get('X-NVT-Admin-Site')!=cfg['host']:
            return web.Response(status=403,headers=HEAD)
        post = req.method=='POST'
        routes = {'/login','/logout','/admin'} if post else {'/','/admin'} if req.method=='GET' else set()
        if req.path not in routes or req.query_string:
            return web.Response(status=404,headers=HEAD)
        origin = h.get('X-NVT-Admin-Origin','')
        if (post or origin) and origin!='https://'+cfg['host']:
            return web.Response(status=403,headers=HEAD)
        try:
            source = str(ipaddress.ip_address(h.get('X-NVT-Admin-IP','')))
        except ValueError:
            return web.Response(status=403,headers=HEAD)
        token = req.cookies.get(COOKIE,'')
        if req.path=='/':
            return redirect('/admin') if sessions.allowed(token) else login_page()
        if req.path=='/login':
            if req.content_type!='application/x-www-form-urlencoded':
                return web.Response(status=415,headers=HEAD)
            form = await req.post()
            if set(form)!={'password','otp'} or len(form)!=2:
                return web.Response(status=400,headers=HEAD)
            status, new = await sessions.login(form['password'],form['otp'],source)
            if not new:
                return login_page('Thử lại sau 60 giây.' if status==429 else 'Sai mật khẩu hoặc mã 2FA; hãy dùng mã mới.',status)
            response = redirect('/admin')
            response.set_cookie(COOKIE,new,max_age=1800,path='/',secure=True,httponly=True,samesite='Strict')
            return response
        if req.path=='/logout':
            if sessions.allowed(token):
                sessions.live.pop(token,None)
            response = redirect('/')
            response.set_cookie(COOKIE,'',max_age=0,path='/',secure=True,httponly=True,samesite='Strict')
            return response
        if not sessions.allowed(token):
            return web.json_response({'error':'Phiên Remote Admin hết hạn. Mở lại / để đăng nhập.'},status=401,headers=HEAD) if post else redirect('/')
        data = None
        if post:
            if req.content_type!='application/json':
                return web.Response(status=415,headers=HEAD)
            try:
                data = await req.json()
                if not permitted(data):
                    return web.json_response({'error':'Thao tác chỉ được thực hiện trong LAN/Tailscale để giữ đường phục hồi.'},status=403,headers=HEAD)
            except (ValueError,TypeError,RecursionError):
                return web.Response(status=400,headers=HEAD)
        try:
            status, headers, body = await (upstream or forward)(req,data)
            if 300<=status<400:
                return web.Response(status=502,headers=HEAD)
            if not sessions.allowed(token):
                return web.Response(status=401,headers=HEAD)
            out = dict(HEAD)
            for k in ('Content-Type','Content-Security-Policy','Content-Disposition'):
                if k in headers:
                    out[k] = headers[k]
            if not post and status==200 and 'text/html' in out.get('Content-Type',''):
                body = remote_admin_html(body,cfg)
            return web.Response(status=status,body=body,headers=out)
        except Exception:
            return web.Response(status=502,headers=HEAD)
    app.router.add_route('*','/{tail:.*}',handle)
    return app

def system(*args):
    subprocess.run(['systemctl',*args],check=True,timeout=60)

def probe(ip, fingerprint):
    import http.client
    conn = http.client.HTTPSConnection(ip,8445,timeout=5,context=ssl._create_unverified_context())
    try:
        conn.connect()
        if hashlib.sha256(conn.sock.getpeercert(True)).hexdigest()!=fingerprint:
            raise RuntimeError('Admin certificate mismatch')
        conn.request('GET','/admin')
        response = conn.getresponse()
        if response.status!=200 or b'/admin' not in response.read():
            raise RuntimeError('Admin HTTPS probe failed')
    finally:
        conn.close()

def install():
    if any(p.exists() for p in (BASE,CODE,UNIT)):
        raise SystemExit('Existing Remote Admin files; use status or rollback first.')
    system('is-active','--quiet','nvt-admin.service')
    system('is-active','--quiet','nvt-link.service')
    ip = str(ipaddress.IPv4Address(json.loads((ROOT/'nvt.json').read_text())['ip']))
    cert = hashlib.sha256(ssl.PEM_cert_to_DER_cert((ROOT/'dashboard.crt').read_text())).hexdigest()
    probe(ip,cert)
    host = input('Admin Worker hostname (nvt-admin.ACCOUNT.workers.dev): ').strip().lower()
    dashboard_host = cloud_dashboard_host(host)
    if (not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev',host) or host==dashboard_host):
        raise SystemExit('Invalid or shared Admin/Dashboard hostname')
    pw = getpass.getpass('New Remote Admin password (8–128 chars; unique, random 16+ recommended): ')
    if not valid_password(pw) or pw!=getpass.getpass('Confirm password: '):
        raise SystemExit('Password mismatch/length')
    admin_auth = (ROOT/'admin.auth').read_bytes()
    if len(admin_auth)!=48:
        raise SystemExit('Unsupported admin.auth format')
    if (pw==json.loads((ROOT/'nvt.json').read_text())['password'] or
        hmac.compare_digest(password_hash(pw,admin_auth[:16]),admin_auth[16:].hex())):
        raise SystemExit('Choose a password distinct from existing Admin/Dashboard passwords')
    seed = base64.b32encode(secrets.token_bytes(20)).decode()
    print('Authenticator: add time-based account NVT Remote Admin with this secret (keep private):',seed)
    step = otp_step(seed,getpass.getpass('Authenticator 6 digits: '),-1)
    if step is None:
        raise SystemExit('Invalid OTP; check clock')
    salt = secrets.token_bytes(16)
    cfg = dict(host=host,mode='personal',dashboard_host=dashboard_host,
               ip=ip,cert=cert,edge=secrets.token_hex(32),seed=seed,enrolled_step=step,
               salt=salt.hex(),password_hash=password_hash(pw,salt))
    if input('Install isolated bridge only? Type YES: ')!='YES':
        return
    BASE.mkdir(mode=0o700)
    try:
        atomic(BASE/'config.json',json.dumps(cfg))
        atomic(CODE,Path(__file__).read_bytes(),0o644)
        atomic(UNIT,UNIT_TEXT,0o644)
        system('daemon-reload')
        system('enable','--now','nvt-remote-admin.service')
        import http.client
        for _ in range(12):
            try:
                c = http.client.HTTPConnection('127.0.0.1',PORT,timeout=2)
                c.request('GET','/')
                if c.getresponse().status==403:
                    break
            except OSError:
                pass
            finally:
                c.close()
            time.sleep(1)
        else:
            raise RuntimeError('Bridge did not deny unauthenticated probe')
        print('Bridge installed; no existing Dashboard changes. Configure Worker secret ADMIN_EDGE_KEY:')
        print(cfg['edge'])
    except BaseException:
        if UNIT.exists():
            rollback()
        else:
            CODE.unlink(missing_ok=True)
            (BASE/'config.json').unlink(missing_ok=True)
            BASE.rmdir()
        raise

def gateway_probe(cfg):
    import http.client
    for _ in range(12):
        try:
            c = http.client.HTTPConnection('127.0.0.1',PORT,timeout=2)
            try:
                c.request('GET','/')
                r=c.getresponse()
                if r.status!=403:
                    raise RuntimeError('Unauthenticated gateway probe must return 403')
                r.read()
            finally:
                c.close()
            c = http.client.HTTPConnection('127.0.0.1',PORT,timeout=2)
            try:
                c.request('GET','/',headers={'X-NVT-Admin-Edge':cfg['edge'],
                    'X-NVT-Admin-Site':cfg['host'],'X-NVT-Admin-IP':'127.0.0.1'})
                r=c.getresponse()
                if r.status==200 and b'action="/login"' in r.read():
                    return
            finally:
                c.close()
        except OSError:
            pass
        time.sleep(1)
    raise RuntimeError('Remote Admin gateway probe failed')

def upgrade():
    # Upgrade only the opt-in gateway. Preserve existing passwords, OTP seed,
    # edge secret, rate/replay state and worker deployment.
    path = BASE/'config.json'
    if not all(p.is_file() for p in (path,CODE,UNIT)):
        raise SystemExit('Remote Admin not installed. Run install.')
    old_config = path.read_bytes()
    cfg = json.loads(old_config)
    if cfg.get('mode')!='personal':
        raise SystemExit('Only Personal mode can be upgraded.')
    cfg['dashboard_host'] = cloud_dashboard_host(cfg['host'])
    old_code = CODE.read_bytes()
    probe(cfg['ip'],cfg['cert'])
    if input('Upgrade Remote Admin only (current session will end)? Type YES: ')!='YES':
        return
    try:
        atomic(path,json.dumps(cfg))
        atomic(CODE,Path(__file__).read_bytes(),0o644)
        system('restart','nvt-remote-admin.service')
        gateway_probe(cfg)
    except BaseException:
        atomic(path,old_config)
        atomic(CODE,old_code,0o644)
        system('restart','nvt-remote-admin.service')
        raise
    print('Remote Admin upgraded. Dashboard:', 'https://'+cfg['dashboard_host']+'/')
    print('Login again. Existing passwords, Authenticator and Worker secret retained.')


def rollback():
    if not UNIT.exists():
        raise SystemExit('Remote Admin service not installed; no changes.')
    system('disable','--now','nvt-remote-admin.service')
    UNIT.unlink(missing_ok=True)
    CODE.unlink(missing_ok=True)
    (BASE/'config.json').unlink(missing_ok=True)
    BASE.rmdir()
    system('daemon-reload')
    print('Remote Admin removed; Dashboard and Tunnel untouched. Remove Admin Worker/VPC only.')

def main():
    if sys.argv[1:]==['serve']:
        cfg = json.loads((Path(os.environ['CREDENTIALS_DIRECTORY'])/'config').read_text())
        if cfg.get('mode')!='personal':
            raise SystemExit('Configuration is not Personal mode. Roll back and reinstall from LAN.')
        web.run_app(bridge(cfg,Sessions(cfg,STATE/'last-otp')),host='127.0.0.1',port=PORT,access_log=None,print=None)
        return
    if os.geteuid():
        raise SystemExit('Run with sudo')
    if sys.argv[1:]==['install']:
        install()
    elif sys.argv[1:]==['upgrade']:
        upgrade()
    elif sys.argv[1:]==['status']:
        for unit in ('nvt-remote-admin.service','nvt-link.service','nvt-admin.service'):
            print(unit,flush=True)
            subprocess.run(['systemctl','is-active',unit],check=False)
        if (BASE/'config.json').exists():
            cfg = json.loads((BASE/'config.json').read_text())
            print('Remote Admin:',cfg['host'],'mode:',cfg.get('mode','Access (old)'))
    elif sys.argv[1:]==['secret']:
        print(json.loads((BASE/'config.json').read_text())['edge'])
    elif sys.argv[1:]==['rollback']:
        if input('Remove Remote Admin only? Type YES: ')=='YES':
            rollback()
    else:
        raise SystemExit('sudo python3 -I nvt_remote_admin.py install|upgrade|status|secret|rollback')

if __name__=='__main__':
    main()
