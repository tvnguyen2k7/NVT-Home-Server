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
from http.cookies import SimpleCookie

from aiohttp import ClientSession, ClientTimeout, DummyCookieJar, Fingerprint, web

BASE = Path('/etc/nvt-remote-admin')
CODE = Path('/usr/local/lib/nvt-remote-admin.py')
UNIT = Path('/etc/systemd/system/nvt-remote-admin.service')
ROOT = Path('/opt/nvt')
STATE = Path('/var/lib/nvt-remote-admin')
CLOUD_CONFIG = Path('/etc/nvt-cloud/access')
PORT = 18748
RELEASE = '2026.12.29.1'
COOKIE = '__Host-nvtadmin'
HTTP_CLIENT = web.AppKey('client', ClientSession)
DASH_IMAGES = {'/mq-day.png','/mq-night.png'}
DASH_READ = {'/dashboard','/me','/profile','/admin-layout-sources30','/lan/state','/lan/solar','/api/bms','/api/health','/api/history'} | DASH_IMAGES
DASH_WRITE = {'/profile','/admin-layout-copy30'}
DASH_ROUTES = DASH_READ | DASH_WRITE
VIEWS = {'phone','tablet','desktop','wall'}
PROFILE_LIMIT = 1_100_000
LAN_COOKIE = '__Host-nvt22'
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
        self.dashboard = {}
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
            self.dashboard.clear()
            token = secrets.token_urlsafe(32)
            self.live[token] = time.monotonic()+1800
            print('Remote Admin login accepted',flush=True)
            return 200, token
    def allowed(self, token):
        if self.live.get(token,0)>time.monotonic():
            return True
        self.live.pop(token,None)
        self.dashboard.pop(token,None)
        return False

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
    if data['action']=='tool':
        name=data.get('id')
        if not isinstance(name,str):return False
        name=name.lower().removesuffix('.service')
        if name in {'tailscaled','tailscale'}:return data.get('op') in {'start','restart','auto'}
        if name in {'cloudflared','nvt-link','nvt-cloud','nvt-remote-admin','nvt-update-worker','nvt-update-web'}:return False
    if data['action']=='restart':
        name=data.get('name')
        if not isinstance(name,str):return False
        if name.lower().removesuffix('.service') in {'cloudflared','nvt-link','nvt-cloud','nvt-remote-admin','nvt-update-worker','nvt-update-web','tailscaled','tailscale'}:return False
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
    # Inject into the existing nonce-bearing Admin script, without altering LAN Admin.
    bar = '<aside><p><a href="/recovery">Phục hồi Tailscale</a></p><p>Remote Admin: Cloudflare Tunnel chung. Link LAN/camera chi dung trong mang nha.</p>'.encode('utf-8')
    if cfg.get('dashboard_host'):
        host = dashboard_host_for(cfg['host'],cfg['dashboard_host'])
        url = ('https://'+host+'/').encode('ascii')
        choice = r"""
if(!password||busy||document.getElementById('remoteDashChoice'))return;
var overlay=document.createElement('div');overlay.id='remoteDashChoice';
overlay.style.cssText='position:fixed;inset:0;z-index:2147483647;background:#0009;display:flex;align-items:center;justify-content:center;padding:20px';
var box=document.createElement('div');box.style.cssText='background:#142333;color:#edf6ff;border:1px solid #38536c;border-radius:16px;padding:22px;width:100%;max-width:380px';
overlay.appendChild(box);document.body.appendChild(overlay);
var caption=document.createElement('h2');caption.textContent='Về Dashboard';box.appendChild(caption);
function btn(label,fn){var b=document.createElement('button');b.type='button';b.textContent=label;b.style.cssText='display:block;width:100%;margin-top:10px';b.onclick=fn;box.appendChild(b);return b}
var admin=btn('Tiếp tục Dashboard admin',async function(){
  admin.disabled=true;try{var r=await fetch('/admin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'adminHome29',password:password})});
  if(!r.ok)throw Error('Không mở được Dashboard Admin. Hãy kiểm tra đăng nhập Admin và thử lại.');
  location.assign('/dashboard');}catch(e){caption.textContent=e.message;admin.disabled=false}
});
btn('Đăng nhập tài khoản khác',function(){location.assign(DASH_URL)});
btn('Hủy',function(){overlay.remove()});admin.focus();return;
""".replace('DASH_URL',json.dumps(url.decode('ascii'))).encode()
        body = body.replace(b'function leave(){',b'function leave(){'+choice,1)
        body = body.replace(b"el('url22').href='https://'+location.hostname+':8446/';",
                            b"el('url22').href='"+url+b"';")
        bar += b'<p><a href="'+url+b'" rel="noopener noreferrer">Dashboard tai khoan khac</a></p>'
    bar += b'<form method="post" action="/logout"><button type="submit">Thoat Remote Admin</button></form></aside>'
    if b'</html>' not in body:
        raise ValueError('Unsupported Admin HTML')
    return body.replace(b'</html>',bar+b'</html>',1)

RECOVERY_STYLE = '''body{background:#091622;color:#eff8ff;font:16px system-ui;margin:0;padding:20px}
main{max-width:460px;margin:auto;background:#142c40;border-radius:18px;padding:22px}
a{color:#78e7d2}label,input,button{display:block;width:100%;box-sizing:border-box}
input,button{font:inherit;padding:12px;margin:10px 0;border:1px solid #527084;border-radius:8px}
input{background:#091c2b;color:white}button{background:#78e7d2;color:#062330;font-weight:bold}
p{line-height:1.5}.note{color:#fbcaa1}nav{display:flex;justify-content:space-between;gap:12px}'''
RECOVERY_OPS = {'status','start','restart','auto'}
RECOVERY_STATES = {'active':'Đang chạy','inactive':'Đã dừng','failed':'Lỗi',
                   'activating':'Đang khởi động','deactivating':'Đang dừng',
                   'missing':'Chưa cài','unknown':'Chưa rõ'}
TAIL_BACKEND = {'Running':'Đã kết nối','Stopped':'Đã dừng','NeedsLogin':'Cần đăng nhập Tailscale',
                'NeedsMachineAuth':'Cần phê duyệt thiết bị','Starting':'Đang khởi động',
                'NoState':'Chưa có trạng thái','InUseOtherUser':'Đang dùng tài khoản khác'}

def recovery_status(body):
    # Report only the known status values; never return passwords, tickets,
    # IP addresses, peer lists or the rest of the Admin status response.
    obj=json.loads(body)
    if not isinstance(obj,dict):raise ValueError('Invalid status')
    tools=obj.get('tools',[])
    row=next((x for x in tools if isinstance(x,dict) and x.get('id')=='tailscaled'),{}) if isinstance(tools,list) else {}
    ops=obj.get('ops4')
    cloud=ops.get('cloud31') if isinstance(ops,dict) else None
    backend=cloud.get('ts') if isinstance(cloud,dict) else None
    state=RECOVERY_STATES.get(row.get('state'),'Chưa xác định')
    link=TAIL_BACKEND.get(backend,'Chưa xác định')
    auto='Có' if row.get('auto') is True else 'Không' if row.get('auto') is False else 'Chưa rõ'
    return 'Dịch vụ: '+state+' · Tailscale: '+link+' · Tự khởi động: '+auto

def recovery_page(message='',status=200):
    from html import escape
    body='''<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Phục hồi Tailscale</title>
<style>'''+RECOVERY_STYLE+'''</style><main><nav><a href="/admin">Về Admin</a><a href="/dashboard">Dashboard</a></nav>
<h1>Phục hồi Tailscale</h1><p>Đường Cloudflare độc lập với Tailscale. Chỉ dùng các hành động có sẵn của Admin TX3.</p>
<p class="note" role="status">'''+escape(message)+'''</p>
<form action="/recovery" method="post"><label>Mật khẩu Admin TX3
<input name="password" type="password" autocomplete="current-password" minlength="8" maxlength="128" required></label>
<button name="op" value="status">Kiểm tra trạng thái</button>
<button name="op" value="start">Khởi động Tailscale</button>
<button name="op" value="restart">Khởi động lại Tailscale</button>
<button name="op" value="auto">Bật tự khởi động</button></form>
<p>Không tắt Tailscale, Tunnel hoặc khởi động lại TX3 ở đây. Nếu Tailscale cần đăng nhập lại, hãy xử lý trên LAN.</p>
<small>Remote Admin '''+RELEASE+'''</small></main></html>'''
    return web.Response(text=body,status=status,content_type='text/html',headers={**HEAD,
        'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"})

def valid_dash_query(path, query):
    if len(query)!=len(set(query)):
        return False
    # The installed MQ Solar widget requests these PNGs with ?v=1.0.0.
    # Permit only that exact asset version, not arbitrary query parameters.
    if path in DASH_IMAGES:
        return not query or (set(query)=={'v'} and query.get('v')=='1.0.0')
    if path in {'/dashboard','/profile','/admin-layout-sources30','/admin-layout-copy30'}:
        if not query:
            return path=='/dashboard'
        return (set(query)<=({'view','ui'} if path in {'/dashboard','/profile'} else {'view'})
                and query.get('view') in VIEWS and query.get('ui','3')=='3')
    return not query

def dashboard_page():
    # Choose the same form factor as the local dashboard; allow explicit view links.
    nonce=secrets.token_urlsafe(24)
    text='<html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Dashboard Admin</title><body><p>Đang mở Dashboard Admin…</p><script nonce="'+nonce+'">var v=localStorage.getItem("view22");if(["phone","tablet","desktop","wall"].indexOf(v)<0)v=Math.min(innerWidth,innerHeight)<600?"phone":innerWidth<1200||navigator.maxTouchPoints>1?"tablet":"desktop";location.replace("/dashboard?view="+v+"&ui=3")</script></body></html>'
    return web.Response(text=text,content_type='text/html',headers={**HEAD,'Content-Security-Policy':"default-src 'none'; script-src 'nonce-"+nonce+"'; frame-ancestors 'none'; base-uri 'none'"})

REMOTE_EDIT_HEADER = (
    '<button type="button" id="remoteDesign33" title="Di chuyển, thay đổi kích thước và thêm widget">Chỉnh bố cục</button>'
    '<button type="button" id="remoteTabs33">Quản lý tab</button>'
    '<button type="button" id="remoteSettings33">Giao diện</button>'
    '<select id="remoteView33" aria-label="Bố cục theo màn hình"><option value="phone">Điện thoại</option>'
    '<option value="tablet">Máy tính bảng</option><option value="desktop">Máy tính</option>'
    '<option value="wall">Màn hình gia đình</option></select>'
)
REMOTE_EDIT_JS = r'''
; (function(){
 function mountRemoteEditor33(){
  function bind(id,action){
   var button=document.getElementById(id);
   if(!button)return;
   button.onclick=function(){
    if(!person22.edit)return alert('Tài khoản này không có quyền chỉnh bố cục.');
    if((typeof work21!=='undefined'&&work21)||(typeof editing!=='undefined'&&editing)||(typeof pop!=='undefined'&&pop))
      return alert('Hãy lưu hoặc đóng trình chỉnh sửa đang mở trước.');
    try{action()}catch(e){alert('Không mở được trình chỉnh sửa Dashboard: '+e.message)}
   };
  }
  bind('remoteDesign33',function(){if(typeof start21!=='function')throw Error('Không tìm thấy start21');start21()});
  bind('remoteTabs33',function(){if(typeof editor20!=='function')throw Error('Không tìm thấy editor20');editor20()});
  bind('remoteSettings33',function(){if(typeof settings!=='function')throw Error('Không tìm thấy settings');settings()});
  var view=document.getElementById('remoteView33');
  if(view){
   view.value=person22.view;
   view.onchange=function(){
    if((typeof dirty22!=='undefined'&&dirty22)||(typeof saving22!=='undefined'&&saving22)||
       (typeof work21!=='undefined'&&work21)||(typeof editing!=='undefined'&&editing)||(typeof pop!=='undefined'&&pop)){
      view.value=person22.view;return alert('Hãy lưu hoặc đóng chỉnh sửa trước khi đổi màn hình.');
    }
    if(['phone','tablet','desktop','wall'].indexOf(view.value)>=0)
      location.assign('/dashboard?view='+view.value+'&ui=3');
   };
  }
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mountRemoteEditor33);
 else setTimeout(mountRemoteEditor33,0);
})();
'''

def remote_dashboard_html(body):
    # Preserve the local Admin's edit rights and profile; camera and device
    # control remain separate. Gateway permits only explicitly listed layout writes.
    text=body.decode('utf-8')
    anchor='var person22='
    if anchor not in text:
        raise ValueError('Unsupported Dashboard response')
    pos=text.index(anchor)+len(anchor)
    info,length=json.JSONDecoder().raw_decode(text[pos:])
    if info.get('name')!='@admin' or info.get('uid')!='0'*32:
        raise ValueError('Not an Admin Dashboard')
    # Keep the authenticated Admin model's scope and edit flag. The gateway,
    # not client-side scope flags, blocks device commands and camera routes.
    info.update(camera=False,wall=False)
    text=text[:pos]+json.dumps(info,ensure_ascii=True).replace('<',chr(92)+'u003c')+text[pos+length:]
    text=text.replace("location.replace('/?view","location.replace('/dashboard?view").replace("location.assign('/?view","location.assign('/dashboard?view")
    text=text.replace("location.href='/'","location.href='/dashboard'").replace('setInterval(externalState6,2000)','setInterval(externalState6,12000)').replace('bmsNext=bmsLast+(ok?850:2500)','bmsNext=bmsLast+(ok?3500:8000)')
    text=text.replace('</style>','#navAdmin3,#ezNav,#ezWall,#camera5,#cam{display:none!important}'
                      '#remoteDesign33,#remoteTabs33,#remoteSettings33,#remoteView33{display:inline-flex!important;align-items:center;flex-shrink:0;white-space:nowrap;'
                      'font-size:12px;min-height:36px}#remoteDesign33{background:#78e7d2;color:#082436}'
                      '</style>',1)
    # Add direct entry points using the existing editor. Embed the JS in the
    # original script containing person22, retaining its CSP authorization.
    controls=''
    if info.get('edit') is True:
        marker=text.index(anchor)
        script_end=text.find('</script>',marker)
        if script_end<0 or '</header>' not in text:
            raise ValueError('Unsupported Dashboard editor markup')
        text=text[:script_end]+REMOTE_EDIT_JS+text[script_end:]
        controls=REMOTE_EDIT_HEADER
    text=text.replace('</header>',controls+'<a href="/admin" style="color:#78e7d2">Về Admin</a> <a href="/recovery" style="color:#78e7d2">Tailscale</a></header>',1)
    return text.encode('utf-8')


def bridge(cfg, sessions, upstream=None, dashboard_upstream=None):
    app = web.Application(client_max_size=PROFILE_LIMIT)
    base = 'https://'+cfg['ip']+':8445'
    dash_base = 'https://'+cfg['ip']+':8446'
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
    async def dash_forward(path,ticket,query,data=None):
        headers={'Cookie':LAN_COOKIE+'='+ticket,'X-Account':'0'*32,'X-MQ':'1'}
        if data is not None:
            headers.update({'Origin':dash_base,'Content-Type':'application/json'})
        async with app[HTTP_CLIENT].request('POST' if data is not None else 'GET',
                        dash_base+path,params=query,headers=headers,json=data,
                        ssl=pin,allow_redirects=False) as r:
            return r.status,dict(r.headers),await r.read()
    async def recovery_request(req, token):
        if req.method=='GET':
            return recovery_page()
        if req.content_type!='application/x-www-form-urlencoded':
            return recovery_page('Yêu cầu không hợp lệ.',415)
        if (req.content_length or 0)>2048:
            return recovery_page('Yêu cầu quá lớn.',413)
        try:
            if len(await req.read())>2048:
                return recovery_page('Yêu cầu quá lớn.',413)
            form=await req.post()
            if len(form)!=2 or set(form)!={'op','password'} or form['op'] not in RECOVERY_OPS:
                return recovery_page('Thao tác không hợp lệ.',400)
            if not valid_password(form['password']):
                return recovery_page('Kiểm tra mật khẩu Admin TX3.',400)
            op=form['op']
            data={'action':'status','password':form['password']} if op=='status' else {
                'action':'tool','id':'tailscaled','op':op,'password':form['password']}
            status,_,body=await (upstream or forward)(req,data)
            if not sessions.allowed(token):
                return recovery_page('Phiên đã hết hạn. Đăng nhập lại.',401)
            if status!=200:
                return recovery_page('Kiểm tra mật khẩu Admin, trạng thái dịch vụ hoặc thử lại sau.',
                                     status if status in (400,401,403,409,429,503) else 502)
            if op=='status':
                return recovery_page(recovery_status(body))
            if json.loads(body).get('queued') is not True:
                return recovery_page('Admin chưa xác nhận đã nhận yêu cầu.',502)
            return recovery_page('Đã gửi yêu cầu. Chờ dịch vụ xử lý, sau đó kiểm tra lại trạng thái. Chưa xác nhận kết nối thành công.')
        except (ValueError,TypeError,AttributeError,RecursionError):
            return recovery_page('Không đọc được phản hồi Admin.',502)
        except Exception:
            return recovery_page('Không kết nối được đến Admin TX3.',502)
    async def dash_request(req, token):
        ticket=sessions.dashboard.get(token)
        if not ticket:
            return redirect('/admin') if req.path=='/dashboard' else web.Response(status=401,headers=HEAD)
        if req.path=='/dashboard' and not req.query:
            return dashboard_page()
        data=None
        if req.method=='POST':
            if req.content_type!='application/json':
                return web.Response(status=415,headers=HEAD)
            limit=PROFILE_LIMIT if req.path=='/profile' else 2048
            if (req.content_length or 0)>limit:
                return web.Response(status=413,headers=HEAD)
            try:
                raw=await req.read()
                if len(raw)>limit:
                    return web.Response(status=413,headers=HEAD)
                data=json.loads(raw)
                required={'layout','settings','idle','rev'} if req.path=='/profile' else {'source','rev'}
                if not isinstance(data,dict) or set(data)!=required:
                    return web.Response(status=400,headers=HEAD)
                if req.path=='/admin-layout-copy30' and not isinstance(data['source'],str):
                    return web.Response(status=400,headers=HEAD)
            except (ValueError,TypeError,RecursionError):
                return web.Response(status=400,headers=HEAD)
        try:
            path='/' if req.path=='/dashboard' else req.path
            query=list(req.query.items())
            # Remote dashboard uses UI3; save/check the same modern profile as local.
            if path in {'/','/profile'} and 'ui' not in req.query:
                query.append(('ui','3'))
            forward_dash=dashboard_upstream or dash_forward
            status,headers,body=await forward_dash(path,ticket,query,data)
            if not sessions.allowed(token) or sessions.dashboard.get(token)!=ticket:
                return web.Response(status=401,headers=HEAD)
            if status==401 or (path=='/' and b'id="login"' in body):
                sessions.dashboard.pop(token,None)
                return redirect('/admin') if path=='/' else web.Response(status=401,headers=HEAD)
            # Preserve revision conflicts, validation errors and all other upstream status.
            if status!=200:
                return web.Response(status=502 if 300<=status<400 else status,headers=HEAD)
            if path=='/':
                body=remote_dashboard_html(body)
            elif path=='/lan/state':
                state=json.loads(body)
                state.pop('ring',None)
                state['lanControl']=False
                body=json.dumps(state).encode()
            elif path=='/me':
                if json.loads(body).get('uid')!='0'*32:
                    sessions.dashboard.pop(token,None)
                    return web.Response(status=401,headers=HEAD)
            out=dict(HEAD)
            for k in ('Content-Type','Content-Security-Policy'):
                if k in headers:out[k]=headers[k]
            return web.Response(body=body,headers=out)
        except Exception:
            return web.Response(status=502,headers=HEAD)
    async def handle(req):
        h = req.headers
        if not hmac.compare_digest(h.get('X-NVT-Admin-Edge','').encode(),cfg['edge'].encode()) or h.get('X-NVT-Admin-Site')!=cfg['host']:
            return web.Response(status=403,headers=HEAD)
        post = req.method=='POST'
        routes = {'/login','/logout','/admin','/recovery'}|DASH_WRITE if post else {'/','/admin','/recovery'}|DASH_READ if req.method=='GET' else set()
        if req.path not in routes or (req.path in DASH_ROUTES and not valid_dash_query(req.path,req.query)) or (req.path not in DASH_ROUTES and req.query_string):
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
            if (req.content_length or 0)>8192 or len(await req.read())>8192:
                return web.Response(status=413,headers=HEAD)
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
                sessions.dashboard.pop(token,None)
            response = redirect('/')
            response.set_cookie(COOKIE,'',max_age=0,path='/',secure=True,httponly=True,samesite='Strict')
            return response
        if not sessions.allowed(token):
            if post or (req.path in DASH_READ and req.path!='/dashboard'):
                return web.json_response({'error':'Phiên Remote Admin hết hạn. Mở lại / để đăng nhập.'},status=401,headers=HEAD)
            return redirect('/')
        if req.path=='/recovery':
            return await recovery_request(req,token)
        if req.path in DASH_ROUTES:
            return await dash_request(req,token)
        data = None
        if post:
            if req.content_type!='application/json':
                return web.Response(status=415,headers=HEAD)
            try:
                if (req.content_length or 0)>100000 or len(await req.read())>100000:
                    return web.Response(status=413,headers=HEAD)
                data = await req.json()
                if isinstance(data,dict) and data.get('action')=='adminHome29':
                    # Only this password-authenticated action mints a dashboard
                    # ticket. Ignore any supplied ticket, extra fields or cookies.
                    pw=data.get('password')
                    if not valid_password(pw):
                        return web.Response(status=401,headers=HEAD)
                    data={'action':'adminHome29','password':pw}
                elif not permitted(data):
                    return web.json_response({'error':'Thao tác chỉ được thực hiện trong LAN/Tailscale để giữ đường phục hồi.'},status=403,headers=HEAD)
            except (ValueError,TypeError,RecursionError):
                return web.Response(status=400,headers=HEAD)
        try:
            status, headers, body = await (upstream or forward)(req,data)
            if 300<=status<400:
                return web.Response(status=502,headers=HEAD)
            if not sessions.allowed(token):
                return web.Response(status=401,headers=HEAD)
            if post and data.get('action')=='adminHome29':
                # LAN cookie never leaves TX3 gateway memory. Validate /me
                # before authorizing this browser's dashboard.
                if status!=200:
                    return web.json_response({'error':'Không xác thực được Admin.'},status=status,headers=HEAD)
                jar=SimpleCookie()
                jar.load(headers.get('Set-Cookie',''))
                ticket=jar[LAN_COOKIE].value if LAN_COOKIE in jar else ''
                if not re.fullmatch(r'[A-Za-z0-9_-]{43}',ticket):
                    return web.Response(status=502,headers=HEAD)
                ms,_,mb=await (dashboard_upstream or dash_forward)('/me',ticket,[],None)
                if ms!=200 or json.loads(mb).get('uid')!='0'*32 or not sessions.allowed(token):
                    return web.Response(status=403,headers=HEAD)
                sessions.dashboard[token]=ticket
                return web.json_response({'ok':True},headers=HEAD)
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
