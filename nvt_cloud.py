"""NVT private Dashboard bridge. See python3 nvt_cloud.py guide."""
import asyncio,datetime,getpass,hashlib,hmac,http.client,ipaddress,json,os,re,secrets,shutil,ssl,stat,subprocess as sp,sys,tempfile,time
from pathlib import Path
ROOT=Path('/opt/nvt')
BASE=Path('/etc/nvt-cloud')
CODE=Path('/usr/local/lib/nvt-cloud.py')
ADMIN=ROOT/'admin.py'
UNIT=Path('/etc/systemd/system')
DATA=Path('/var/lib/nvt-cloud')
HOST=re.compile(r'[a-z0-9][a-z0-9-]{0,62}\.[a-z0-9-]+\.workers\.dev')
GET={'/','/me','/profile','/lan/state','/lan/solar','/api/bms','/api/health','/api/history','/mq-day.png','/mq-night.png'}
POST={'/login','/logout','/lan/command','/profile'}
WORKER="""export default {
 async fetch(req,env){
  const u=new URL(req.url), method=req.method;
  const deny=(status)=>new Response('NVT Remote: '+status,{status,headers:{'Cache-Control':'no-store'}});
  const jwt=req.headers.get('Cf-Access-Jwt-Assertion');
  if(!jwt||u.protocol!=='https:')return deny(403);
  const routes=method==='GET'?GET_LIST:method==='POST'?POST_LIST:[];
  if(!routes.includes(u.pathname)||u.search.length>512)return deny(404);
  const origin=req.headers.get('Origin');
  if((method==='POST'||origin)&&origin!==u.origin)return deny(403);
  if(!env.NVT)return deny(503);
  const headers=new Headers({'X-NVT-JWT':jwt,'X-NVT-Site':u.hostname,'X-NVT-Origin':origin||''});
  for(const name of ['Content-Type','X-MQ','X-Account']){
   if(req.headers.has(name))headers.set(name,req.headers.get(name))
  }
  const cookie=(req.headers.get('Cookie')||'').split(';').map(x=>x.trim()).find(x=>x.startsWith('__Host-nvtcloud='));
  if(cookie)headers.set('Cookie',cookie);
  try{
   const r=await env.NVT.fetch('http://nvt.internal'+u.pathname+u.search,{method,headers,body:method==='POST'?req.body:undefined,redirect:'manual'});
   if(r.status>=300&&r.status<400)return deny(502);
   const out=new Response(r.body,r);
   out.headers.set('Cache-Control','private, no-store');
   out.headers.set('Referrer-Policy','no-referrer');
   out.headers.set('X-Frame-Options','DENY');
   out.headers.set('X-Content-Type-Options','nosniff');
   return out
  }catch{return deny(502)}
 }
}""".replace('GET_LIST',json.dumps(sorted(GET))).replace('POST_LIST',json.dumps(sorted(POST)))
def need(ok,msg):
    if not ok:raise SystemExit(msg)
def put(path,data,mode=0o600):
    if isinstance(data,str):data=data.encode()
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        try:
            f.write(data);f.flush();os.fchmod(f.fileno(),mode);os.fsync(f.fileno())
            os.replace(f.name,path)
        finally:Path(f.name).unlink(missing_ok=True)
def day():return datetime.datetime.now(datetime.timezone.utc).date().isoformat()
def local_html(body):
    # Reduce background traffic on remote clients only.
    return (body.replace('"camera": true, "wall": true, "saved":','"camera": false, "wall": false, "saved":').replace('setInterval(externalState6,2000)','setInterval(externalState6,12000)')
            .replace('retryAt=Date.now()+1000','retryAt=Date.now()+7000')
            .replace('bmsNext=bmsLast+(ok?850:2500)','bmsNext=bmsLast+(ok?3500:8000)')
            .replace('setInterval(check22,20000)','setInterval(check22,90000)')
            .replace('</style>','#navAdmin3,#admin3,#ezNav,#ezWall,#camera5,#cam{display:none!important}</style>',1)
            .replace("if(typeof person22!==\x27undefined\x27&&person22.wall){var ez=","if(false){var ez=")
            .replace('function camera(bell,test){',"function camera(bell,test){return msg('Camera chỉ dùng trong nhà hoặc qua EZVIZ');"))
class Access:
    def __init__(self,cfg):
        import jwt
        self.cfg=cfg
        self.client=jwt.PyJWKClient(cfg['iss']+'/cdn-cgi/access/certs',timeout=6)
        self.last=None
        self.lock=asyncio.Lock()
    async def verify(self,token):
        import jwt
        if not self.cfg['emails'] or not token or len(token)>12288:return
        digest=hashlib.sha256(token.encode()).digest()
        async with self.lock:
            if self.last and digest==self.last[0] and time.time()<self.last[1]:return self.last[2]
            try:
                key=await asyncio.to_thread(self.client.get_signing_key_from_jwt,token)
                claims=jwt.decode(token,key.key,algorithms=['RS256'],issuer=self.cfg['iss'],audience=self.cfg['aud'],options={'require':['exp','iss','aud','email']})
                email=claims['email'].lower()
                if email not in self.cfg['emails']:return
                self.last=(digest,min(time.time()+45,claims['exp']),email)
                return email
            except Exception:return
def bridge(cfg,auth,fingerprint,secret,stats):
    from aiohttp import web,ClientSession,ClientTimeout,DummyCookieJar,Fingerprint
    app=web.Application(client_max_size=1048576)
    base='https://'+cfg['ip']+':8446'
    async def client(app):
        async with ClientSession(cookie_jar=DummyCookieJar(),timeout=ClientTimeout(total=24)) as session:
            app['client']=session
            yield
    app.cleanup_ctx.append(client)
    async def handle(req):
        path=req.path
        if path not in (GET if req.method=='GET' else POST if req.method=='POST' else set()) or len(req.query_string)>512:raise web.HTTPNotFound()
        if req.method=='POST' and req.headers.get('X-NVT-Origin')!='https://'+cfg['host']:raise web.HTTPForbidden()
        if req.headers.get('X-NVT-Site')!=cfg['host']:raise web.HTTPForbidden()
        email=await auth.verify(req.headers.get('X-NVT-JWT',''))
        if not email:raise web.HTTPForbidden()
        if stats.get('day')!=day():stats.update(day=day(),count=0)
        stats['count']+=1
        stats['last']=int(time.time())
        headers={k:req.headers[k] for k in ('Content-Type','X-MQ','X-Account') if k in req.headers}
        def sign(val):return hmac.new(secret,(email+'|'+val).encode(),'sha256').hexdigest()
        val,_,sig=req.cookies.get('__Host-nvtcloud','').partition('.')
        if re.fullmatch('[a-zA-Z0-9_-]{32,100}',val) and sig.isascii() and hmac.compare_digest(sign(val),sig):
            headers['Cookie']='__Host-nvt22='+val
        body=None
        if req.method=='POST':
            headers['Origin']=base
            body=await req.read()
        try:
            async with app['client'].request(req.method,base+path,params=list(req.query.items()),headers=headers,data=body,ssl=Fingerprint(fingerprint),allow_redirects=False) as r:
                if 300<=r.status<400:raise web.HTTPBadGateway()
                data=await r.read()
                if path=='/lan/state' and r.status==200:
                    payload=json.loads(data);payload.pop('ring',None);data=json.dumps(payload).encode()
                if path=='/' and r.content_type=='text/html':data=local_html(data.decode()).encode()
                out=web.Response(body=data,status=r.status,headers={'Content-Type':r.headers.get('Content-Type','application/octet-stream'),'Cache-Control':'no-store'})
                if r.status==200 and path=='/login' and '__Host-nvt22' in r.cookies:
                    v=r.cookies['__Host-nvt22'].value
                    out.set_cookie('__Host-nvtcloud',v+'.'+sign(v),secure=True,httponly=True,samesite='Lax',path='/',max_age=28800)
                if path=='/logout':out.set_cookie('__Host-nvtcloud','',secure=True,httponly=True,samesite='Lax',path='/',max_age=0)
                return out
        except web.HTTPException:raise
        except Exception:raise web.HTTPBadGateway()
    app.router.add_route('*','/{tail:.*}',handle)
    return app
def serve():
    from aiohttp import web
    creds=Path(os.environ['CREDENTIALS_DIRECTORY'])
    cfg=json.loads((creds/'access').read_bytes())
    stats={}
    path=DATA/'status.json'
    try:stats.update(json.loads(path.read_text()))
    except (OSError,ValueError):pass
    app=bridge(cfg,Access(cfg),bytes.fromhex(cfg['cert']),bytes.fromhex(cfg['secret']),stats)
    async def tick():
        while True:
            try:
                async with app['client'].get('http://127.0.0.1:18747/ready',timeout=2) as r:ready=r.status==200
            except Exception:ready=False
            stats.update(ready=ready,time=int(time.time()),host=cfg['host'])
            put(path,json.dumps(stats),0o644)
            await asyncio.sleep(30)
    async def monitor(app):
        task=asyncio.create_task(tick())
        try:yield
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    app.cleanup_ctx.append(monitor)
    web.run_app(app,host='127.0.0.1',port=18746,access_log=None,print=None)
ADMIN_CODE="""
def cloud31():
    state={}
    try:state=json.loads(Path('/var/lib/nvt-cloud/status.json').read_bytes())
    except (OSError,ValueError):pass
    state['enabled']=not (ROOT/'cloud31.off').exists()
    state['ready']=state['enabled'] and time.time()-state.get('time',0)<70 and state.get('ready',False)
    try:
        ts=json.loads(subprocess.check_output(['tailscale','status','--json'],timeout=2,stderr=subprocess.DEVNULL))
        state['ts']=ts.get('BackendState','?')
    except Exception:state['ts']='Chưa đọc được'
    return state
"""
ACTION="""
                if action=='cloud31':
                    if type(d.get('enable'))!=bool:raise ValueError
                    off=ROOT/'cloud31.off'
                    if d['enable']:
                        off.unlink(missing_ok=True)
                        await asyncio.to_thread(ctl,'start','nvt-cloud.service','nvt-link.service')
                    else:
                        write(off,b'off')
                        await asyncio.to_thread(ctl,'stop','nvt-link.service','nvt-cloud.service')
                    return reply(ok=True)
"""
VIEW="""var cf=o.cloud31||{},remote=add115(box,'div','');add115(remote,'h3','Truy cập từ xa');line('Cloudflare Tunnel',!cf.enabled?'Đã tắt':cf.ready?'Đã kết nối':'Đang chờ kết nối',cf.enabled&&!cf.ready);line('Tailscale',cf.ts||'Chưa rõ',cf.ts!=='Running');if(cf.host){line('Dashboard','https://'+cf.host,false)}line('Yêu cầu tới TX3 hôm nay (UTC)',cf.day===new Date().toISOString().slice(0,10)?cf.count||0:0,false);line('Lần gần nhất',cf.last?new Date(cf.last*1000).toLocaleString():'Chưa có yêu cầu',false);add115(box,'button',cf.enabled?'Tắt truy cập Cloudflare':'Bật truy cập Cloudflare',function(){if(confirm('Thay đổi kết nối Cloudflare? LAN và Tailscale vẫn hoạt động.'))run('cloud31',{enable:!cf.enabled})});"""
def patch(b):
    s=b.decode()
    def sub(a,z):
        nonlocal s
        need(s.count(a)==1,'Không khớp Admin: '+a)
        s=s.replace(a,z)
    sub('def ops_data():',ADMIN_CODE+'\ndef ops_data():')
    sub('ops4=ops_data()', 'ops4=dict(ops_data(),cloud31=await asyncio.to_thread(cloud31))')
    sub("                if action=='ops4':",ACTION+"                if action=='ops4':")
    sub("line('Admin từ xa',",VIEW+"line('Admin từ xa',")
    sub("if(action==='status')draw(d);","if(action==='cloud31'){setTimeout(function(){run('status')},500);return}if(action==='status')draw(d);")
    compile(s,'admin.py','exec')
    return s.encode()
def system(*a):sp.run(['systemctl',*a],check=True,timeout=90)
def files():
    return [UNIT/'nvt-cloud.service',UNIT/'nvt-link.service']
def units(binary):
    start="""[Unit]
After=network-online.target
Wants=network-online.target
ConditionPathExists=!/opt/nvt/cloud31.off
[Service]
DynamicUser=yes
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
Restart=always
RestartSec=8
"""
    end="""
[Install]
WantedBy=multi-user.target
"""
    return [start+"""StateDirectory=nvt-cloud
LoadCredential=access:/etc/nvt-cloud/access
ExecStart=/usr/bin/python3 -I /usr/local/lib/nvt-cloud.py serve
"""+end,start+"""LoadCredential=token:/etc/nvt-cloud/token
ExecStart="""+binary+""" tunnel --no-autoupdate --metrics 127.0.0.1:18747 run --token-file %d/token
"""+end]
def check_admin():
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    cert=ssl.PEM_cert_to_DER_cert((ROOT/'dashboard.crt').read_text())
    for _ in range(15):
        time.sleep(1)
        try:
            c=http.client.HTTPSConnection(ip,8445,timeout=3,context=ssl._create_unverified_context())
            c.connect()
            need(c.sock.getpeercert(True)==cert,'Certificate mismatch')
            c.request('GET','/admin')
            r=c.getresponse()
            if r.status==200 and b'cloud31' in r.read():return
        except OSError:pass
        finally:c.close()
    raise RuntimeError('Admin health check failed')
def validate():
    need(ADMIN.resolve()==ADMIN and ADMIN.stat().st_uid==0 and not ADMIN.stat().st_mode&0o022,'Check admin.py')
    old=ADMIN.read_bytes()
    need(b'cloud31' not in old and not any(x.exists() for x in [BASE,CODE,*files(),ROOT/'cloud31.off']),'Already installed or existing files. Use status.')
    ip=str(ipaddress.IPv4Address(json.loads((ROOT/'nvt.json').read_bytes())['ip']))
    cert=ssl.PEM_cert_to_DER_cert((ROOT/'dashboard.crt').read_text())
    c=http.client.HTTPSConnection(ip,8446,timeout=5,context=ssl._create_unverified_context())
    try:
        c.connect()
        need(c.sock.getpeercert(True)==cert,'Dashboard certificate mismatch')
        c.request('GET','/me')
        need(c.getresponse().status==401,'Check NVT UI3 port 8446')
    finally:c.close()
    return old,patch(old),ip,hashlib.sha256(cert).hexdigest()
def ask(prompt,hidden=False):
    while True:
        try:
            if hidden:
                value=getpass.getpass(prompt)
            else:
                print(prompt,end='',flush=True)
                raw=sys.stdin.buffer.readline()
                if not raw:raise EOFError
                value=raw.rstrip(b'\r\n').decode('ascii')
            if value.isascii() and value.isprintable():return value
        except UnicodeDecodeError:pass
        except EOFError:raise SystemExit('Input closed')
        print('Invalid input. Switch to English keyboard and retry (ASCII only).')

def worker_host():
    while True:
        host=ask('Worker hostname (example: nvthome.example.workers.dev): ').strip().lower()
        if HOST.fullmatch(host):return host
        print('Expected <worker>.<account>.workers.dev without https:// or path.')

def access_input():
    team=ask('Zero Trust team (phần trước .cloudflareaccess.com): ').strip().lower()
    aud=ask('Access Application Audience (AUD): ').strip()
    emails=[x.strip().lower() for x in ask('Email được phép, cách nhau bằng dấu phẩy: ').split(',')]
    need(re.fullmatch('[a-z0-9-]{1,63}',team) and re.fullmatch('[a-fA-F0-9]{64}',aud) and all(re.fullmatch(r'[^@\s]+@[^@\s]+',e) for e in emails),'Thông tin Access không hợp lệ')
    return dict(iss='https://'+team+'.cloudflareaccess.com',aud=aud,emails=emails)
def packages():
    if not shutil.which('cloudflared'):
        key=Path('/usr/share/keyrings/nvt-cloudflare.gpg')
        src=Path('/etc/apt/sources.list.d/nvt-cloudflare.list')
        put(key,sp.check_output(['curl','-fsSL','--max-time','30','--proto','=https','--proto-redir','=https','https://pkg.cloudflare.com/cloudflare-main.gpg']),0o644)
        put(src,'deb [signed-by='+str(key)+'] https://pkg.cloudflare.com/cloudflared any main\n',0o644)
    sp.run(['apt-get','update'],check=True)
    deps=['python3-aiohttp','python3-jwt','python3-cryptography']
    if not shutil.which('cloudflared'):deps.append('cloudflared')
    sp.run(['apt-get','install','-y','--no-install-recommends',*deps],check=True)
    sp.run(['/usr/bin/python3','-I','-c','import aiohttp,jwt,cryptography;assert hasattr(jwt,"PyJWKClient")'],check=True)
    binary=shutil.which('cloudflared')
    need(binary in ('/usr/bin/cloudflared','/usr/local/bin/cloudflared'),'Check cloudflared')
    need('--token-file' in sp.check_output([binary,'tunnel','run','--help'],text=True),'Upgrade cloudflared')
    return binary
def install():
    old,new,ip,cert=validate()
    host=worker_host()
    need(sys.stdin.isatty(),'Use interactive SSH')
    token=ask('Tunnel token (hidden, paste token only): ',hidden=True)
    need(re.fullmatch('[A-Za-z0-9_+=/-]{80,4096}',token),'Token format')
    cfg=dict(host=host,ip=ip,cert=cert,secret=secrets.token_hex(32),emails=[],aud='',iss='https://disabled.cloudflareaccess.com')
    need(ask('Install cloudflared and restart Admin? YES: ').strip()=='YES','Cancelled')
    binary=packages()
    need(ADMIN.read_bytes()==old,'Admin changed')
    BASE.mkdir(mode=0o700)
    try:
        put(BASE/'before',old);put(BASE/'after',new)
        put(BASE/'access',json.dumps(cfg));put(BASE/'token',token)
        put(CODE,Path(__file__).read_bytes(),0o644)
        for p,content in zip(files(),units(binary)):put(p,content,0o644)
    except BaseException:
        for p in [*files(),CODE]:p.unlink(missing_ok=True)
        shutil.rmtree(BASE)
        raise
    try:
        system('daemon-reload')
        system('enable','--now','nvt-cloud.service','nvt-link.service')
        put(ADMIN,new,stat.S_IMODE(ADMIN.stat().st_mode))
        system('restart','nvt-admin.service')
        check_admin()
        system('is-active','nvt-cloud.service','nvt-link.service')
        for _ in range(10):
            if (DATA/'status.json').exists():break
            time.sleep(1)
        need((DATA/'status.json').exists(),'Bridge status missing')
        for name in ('nvt-cloud','nvt-link'):system('is-active',name)
    except BaseException:
        rollback()
        raise
    print('Đã cài. Remote đang khóa. Cấu hình Worker và Access rồi chạy authorize.')
def rollback():
    old=(BASE/'before').read_bytes()
    need(ADMIN.read_bytes() in [old,(BASE/'after').read_bytes()],'Admin changed. Stop cloud services first and review backup.')
    system('disable','--now','nvt-link.service','nvt-cloud.service')
    put(ADMIN,old,stat.S_IMODE(ADMIN.stat().st_mode))
    system('restart','nvt-admin.service')
    for p in [*files(),CODE,ROOT/'cloud31.off',BASE/'token',BASE/'access']:p.unlink(missing_ok=True)
    BASE.rename(BASE.with_name('nvt-cloud-old-'+str(time.time_ns())))
    system('daemon-reload')
    print('Đã gỡ kết nối TX3. Xóa Worker, VPC Service và Tunnel riêng trong Cloudflare.')
def authorize():
    cfg=json.loads((BASE/'access').read_bytes())
    cfg.update(access_input())
    put(BASE/'access',json.dumps(cfg))
    if not (ROOT/'cloud31.off').exists():system('restart','nvt-cloud.service')
    print('Đã lưu Access. Kiểm tra https://'+cfg['host'])
def status():
    sp.run(['systemctl','is-active','nvt-cloud','nvt-link','tailscaled'])
    if (DATA/'status.json').exists():print((DATA/'status.json').read_text())
    if (BASE/'access').exists():print('Access configured:',bool(json.loads((BASE/'access').read_bytes())['emails']))
GUIDE="""NVT Cloud · TX3 / Armbian ARM64

1. Cập nhật bằng git pull --ff-only trong ~/NVT-Home-Server.
   sudo python3 -I nvt_cloud.py check
   Cần UI3, NVT Ops, HTTPS 8446, curl và systemd. BMS cần widget đã cài.
2. Cloudflare Dashboard > Networking > Tunnels. Tạo Cloudflare Tunnel riêng
   nvt-tx3, loại cloudflared quản lý từ xa. Không thêm Public Hostname, IP route
   hoặc Published Application. Chỉ lấy token cuối lệnh cài connector.
   sudo python3 -I nvt_cloud.py install
   Nhập tên Worker mới trong tài khoản, ví dụ nvt-home.tvnguyen2k7.workers.dev,
   dán token vào lời nhắc ẩn, gõ YES. Không gửi token lên GitHub hoặc chat.
   Tự cài cloudflared từ kho APT chính thức. Không chạy thêm service install.
3. Chờ Tunnel Healthy. Cloudflare > Workers VPC > Services > Create:
   tên nvt-dashboard, HTTP, IPv4 127.0.0.1, HTTP port 18746, tunnel nvt-tx3.
   Không dùng 8080, 8445, 8446 hay IP của thiết bị khác.
4. Workers & Pages > Create Worker > Hello World. Đặt đúng tên nvt-home
   (hoặc tên riêng đã chọn). Dùng Worker mới, không thay Worker Smart Home cũ.
   Worker > Settings > Domains & Routes > workers.dev > Enable Cloudflare Access.
   Zero Trust > Access > Applications > ứng dụng Worker: thay chính sách mặc định
   bằng Allow chỉ email cá nhân, đăng nhập One-time PIN. Không dùng Everyone
   hay Bypass. Kiểm tra không có chính sách khác cho phép rộng hơn.
   Worker > Bindings > Add binding > VPC Service, tên biến NVT, chọn nvt-dashboard.
   Edit code: thay toàn bộ mã bằng kết quả lệnh sau và Deploy:
   python3 -I nvt_cloud.py worker
   Nếu thiếu mục binding, xem lệnh export bên dưới.
5. Sao chép Application Audience (AUD) của ứng dụng Access và tên team từ
   <team>.cloudflareaccess.com. Trên TX3:
   sudo python3 -I nvt_cloud.py authorize
   sudo python3 -I nvt_cloud.py status
   Kiểm tra cả hai lớp đăng nhập từ 4G. Không nhập mật khẩu NVT nếu chưa có
   màn hình Cloudflare Access trong cửa sổ riêng tư mới. Dùng tài khoản Dashboard
   riêng với quyền tối thiểu. Không dùng khi điều khiển cổng mà không thấy cổng.
6. Admin > Tổng quan > Kết nối TX3 > Truy cập từ xa: tắt/bật Tunnel.
   Trạng thái Healthy chỉ phản ánh connector. Số yêu cầu qua TX3 theo UTC là
   ước tính, không tính yêu cầu bị chặn ở edge hoặc các Worker khác. Xem tổng
   thực trên trang Workers & Pages. Đóng tab khi không dùng, giữ iPad chạy LAN.
   Không bật Workers Paid hoặc dịch vụ tính phí. Kiểm tra lại khi VPC hết beta.
   Nếu 403: kiểm tra email, team, AUD, tên Worker, đồng hồ TX3 và Access policy.
   Nếu 502/503: kiểm tra Tunnel, binding NVT, chứng chỉ Dashboard và dịch vụ.
   Khi đổi chứng chỉ hoặc IP LAN, chạy lại lệnh refresh.
   sudo python3 -I nvt_cloud.py refresh
   sudo python3 -I nvt_cloud.py rollback
   Hoàn tác giữ gói APT, dữ liệu đếm và bản sao Admin. Xóa tài nguyên Cloudflare
   riêng sau khi gỡ. Không xóa Worker đang phục vụ các thiết bị cũ.

Tùy chọn khi Dashboard Cloudflare thiếu giao diện gắn VPC:
  Trên máy có Python 3, Node.js và Wrangler 4 hỗ trợ VPC, chạy trong bản clone:
  python nvt_cloud.py export
  cd nvt-worker
  npx wrangler@4 login
  npx wrangler@4 deploy
  Chỉ deploy tên Worker mới đã tạo. Kiểm tra lại Access sau deploy.
"""
def export():
    host=ask('Worker hostname: ').strip().lower()
    sid=ask('VPC Service UUID: ').strip()
    need(HOST.fullmatch(host) and re.fullmatch('[a-fA-F0-9-]{32,36}',sid),'Check host/UUID')
    path=Path('nvt-worker')
    path.mkdir()
    (path/'index.js').write_text(WORKER,encoding='utf8')
    (path/'wrangler.json').write_text(json.dumps(dict(name=host.split('.')[0],main='index.js',compatibility_date='2025-10-01',workers_dev=True,preview_urls=False,vpc_services=[dict(binding='NVT',service_id=sid)]),indent=2))
def main():
    op=sys.argv[1] if len(sys.argv)==2 else 'guide'
    if op=='guide':return print(GUIDE)
    if op=='worker':return print(WORKER)
    if op=='export':return export()
    if op=='serve':return serve()
    need(os.geteuid()==0,'Use sudo')
    import fcntl
    with open('/root/.nvt-cloud.lock','a') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        if op=='check':
            validate()
            print('NVT Cloud compatible')
        elif op=='install':install()
        elif op=='authorize':authorize()
        elif op=='status':status()
        elif op=='refresh':
            cfg=json.loads((BASE/'access').read_bytes())
            cfg['ip']=str(ipaddress.IPv4Address(json.loads((ROOT/'nvt.json').read_bytes())['ip']))
            cfg['cert']=hashlib.sha256(ssl.PEM_cert_to_DER_cert((ROOT/'dashboard.crt').read_text())).hexdigest()
            put(BASE/'access',json.dumps(cfg))
            if not (ROOT/'cloud31.off').exists():system('restart','nvt-cloud.service')
        elif op=='rollback':
            if ask('Rollback Cloudflare and restart Admin? YES: ').strip()=='YES':rollback()
        else:raise SystemExit('See guide')
if __name__=='__main__':main()
