"""Independent, opt-in Admin gateway for the existing NVT Cloud VPC tunnel."""
import asyncio
import base64
import collections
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
<label>Mật khẩu Remote Admin<input name="password" type="password" autocomplete="current-password" required maxlength="128"></label>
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

class Access:
    def __init__(self, cfg):
        import jwt
        self.cfg = cfg
        self.jwk = jwt.PyJWKClient(cfg['iss']+'/cdn-cgi/access/certs', timeout=6)
        self.lock = asyncio.Lock()
        self.cache = None

    async def verify(self, token):
        import jwt
        if not token or len(token)>12288:
            return None
        digest = hashlib.sha256(token.encode()).digest()
        async with self.lock:
            if self.cache and self.cache[0] == digest and time.time() < self.cache[1]:
                return self.cache[2]
            try:
                key = await asyncio.to_thread(self.jwk.get_signing_key_from_jwt, token)
                claims = jwt.decode(token,key.key,algorithms=['RS256'],issuer=self.cfg['iss'],
                                    audience=self.cfg['aud'],options={'require':['exp','iss','aud','email','sub']})
                email = claims['email'].lower()
                if email not in self.cfg['emails']:
                    return None
                identity = (email, claims['sub'])
                self.cache = (digest,min(time.time()+30,claims['exp']),identity)
                return identity
            except Exception:
                return None

class Sessions:
    def __init__(self, cfg, state):
        self.cfg, self.state = cfg, state
        self.live = {}
        self.attempts = collections.deque()
        self.lock = asyncio.Lock()
        # Persist consumed TOTP step to survive a process restart.
        self.last = int(state.read_text()) if state.exists() else cfg['enrolled_step']
        self.last = max(self.last, cfg['enrolled_step'])
    async def login(self, password, code, identity):
        async with self.lock:
            now = time.monotonic()
            while self.attempts and now-self.attempts[0]>=60:
                self.attempts.popleft()
            if len(self.attempts)>=5:
                return 429, None
            self.attempts.append(now)
            if not isinstance(password,str) or not 12<=len(password)<=128:
                return 401, None
            digest = await asyncio.to_thread(password_hash,password,bytes.fromhex(self.cfg['salt']))
            if not hmac.compare_digest(digest,self.cfg['password_hash']):
                return 401, None
            step = otp_step(self.cfg['seed'],code,self.last)
            if step is None:
                return 401, None
            atomic(self.state,str(step))
            self.last = step
            self.live.clear()  # One administrative browser at a time.
            token = secrets.token_urlsafe(32)
            self.live[token] = (identity, now+1800)
            self.attempts.clear()
            return 200, token
    def allowed(self, token, identity):
        value = self.live.get(token)
        return bool(value and value[0]==identity and value[1]>time.monotonic())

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

def bridge(cfg, auth, sessions, upstream=None):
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
        identity = await auth.verify(h.get('X-NVT-Admin-JWT',''))
        if not identity:
            return web.Response(status=403,headers=HEAD)
        token = req.cookies.get(COOKIE,'')
        if req.path=='/':
            return redirect('/admin') if sessions.allowed(token,identity) else login_page()
        if req.path=='/login':
            if req.content_type!='application/x-www-form-urlencoded':
                return web.Response(status=415,headers=HEAD)
            form = await req.post()
            if set(form)!={'password','otp'} or len(form)!=2:
                return web.Response(status=400,headers=HEAD)
            status, new = await sessions.login(form['password'],form['otp'],identity)
            if not new:
                return login_page('Thử lại sau 60 giây.' if status==429 else 'Sai mật khẩu hoặc mã 2FA; hãy dùng mã mới.',status)
            response = redirect('/admin')
            response.set_cookie(COOKIE,new,max_age=1800,path='/',secure=True,httponly=True,samesite='Strict')
            return response
        if req.path=='/logout':
            if sessions.allowed(token,identity):
                sessions.live.pop(token,None)
            response = redirect('/')
            response.set_cookie(COOKIE,'',max_age=0,path='/',secure=True,httponly=True,samesite='Strict')
            return response
        if not sessions.allowed(token,identity):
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
            if not sessions.allowed(token,identity):
                return web.Response(status=401,headers=HEAD)
            out = dict(HEAD)
            for k in ('Content-Type','Content-Security-Policy','Content-Disposition'):
                if k in headers:
                    out[k] = headers[k]
            if not post and status==200 and 'text/html' in out.get('Content-Type',''):
                # Preserve the original Admin CSP and nonce. No new scripts.
                bar = b'<aside><p>Remote Admin: Cloudflare Tunnel chung. Link LAN/camera chi dung trong mang nha.</p><form method="post" action="/logout"><button type="submit">Thoat Remote Admin</button></form></aside>'
                if b'</html>' in body:
                    body = body.replace(b'</html>',bar+b'</html>',1)
                else:
                    return web.Response(status=502,headers=HEAD)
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
    import jwt
    host = input('Admin Worker hostname (nvt-admin.ACCOUNT.workers.dev): ').strip().lower()
    team = input('Cloudflare Access team: ').strip().lower()
    aud = input('Admin Access application AUD: ').strip()
    email = input('Admin Access email: ').strip().lower()
    dashboard_host = json.loads(Path('/etc/nvt-cloud/access').read_text())['host']
    if (not re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev',host)
        or host==dashboard_host or not re.fullmatch('[a-z0-9-]{1,63}',team)
        or not re.fullmatch('[a-fA-F0-9]{64}',aud) or not re.fullmatch(r'[^@\s]+@[^@\s]+',email)):
        raise SystemExit('Invalid or shared Admin/Dashboard configuration')
    dashboard_aud = json.loads(Path('/etc/nvt-cloud/access').read_text()).get('aud')
    if aud==dashboard_aud:
        raise SystemExit('Admin must use a separate Access application.')
    pw = getpass.getpass('New Remote Admin password (12–128 chars): ')
    if not 12<=len(pw)<=128 or pw!=getpass.getpass('Confirm password: '):
        raise SystemExit('Password mismatch/length')
    seed = base64.b32encode(secrets.token_bytes(20)).decode()
    print('Authenticator: add time-based account NVT Remote Admin with this secret (keep private):',seed)
    step = otp_step(seed,getpass.getpass('Authenticator 6 digits: '),-1)
    if step is None:
        raise SystemExit('Invalid OTP; check clock')
    salt = secrets.token_bytes(16)
    cfg = dict(host=host,iss='https://'+team+'.cloudflareaccess.com',aud=aud,emails=[email],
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
        web.run_app(bridge(cfg,Access(cfg),Sessions(cfg,STATE/'last-otp')),host='127.0.0.1',port=PORT,access_log=None,print=None)
        return
    if os.geteuid():
        raise SystemExit('Run with sudo')
    if sys.argv[1:]==['install']:
        install()
    elif sys.argv[1:]==['status']:
        for unit in ('nvt-remote-admin.service','nvt-link.service','nvt-admin.service'):
            print(unit,flush=True)
            subprocess.run(['systemctl','is-active',unit],check=False)
        if (BASE/'config.json').exists():
            print('Remote Admin:',json.loads((BASE/'config.json').read_text())['host'])
    elif sys.argv[1:]==['rollback']:
        if input('Remove Remote Admin only? Type YES: ')=='YES':
            rollback()
    else:
        raise SystemExit('sudo python3 -I nvt_remote_admin.py install|status|rollback')

if __name__=='__main__':
    main()
