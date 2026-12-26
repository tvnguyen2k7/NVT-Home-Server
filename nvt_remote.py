"""Opt-in personal remote mode for an existing NVT Cloud installation."""
import asyncio,base64,collections,hashlib,hmac,ipaddress,json,os,re,runpy,secrets,stat,sys,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
original=HERE/('nvt-cloud.py' if __name__=='__main__' and sys.argv[1:]==['serve'] else 'nvt_cloud.py')
from types import SimpleNamespace
n=SimpleNamespace(**runpy.run_path(str(original)))
from aiohttp import web,ClientSession,ClientTimeout,DummyCookieJar,Fingerprint
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from cryptography.hazmat.primitives.hashes import SHA1
SOCK=Path('/run/nvt-cloud/control.sock')
CODE=Path('/usr/local/lib/nvt-personal.py')
COOKIE='__Host-nvt32'
READ={'/','/me','/profile','/lan/state','/lan/solar','/api/bms','/api/health','/api/history','/mq-day.png','/mq-night.png'}
WRITE={'/login','/logout','/lan/command'}
LOGIN="""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NVT · Đăng nhập</title>
<style>*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at top left,#154451,#091625 65%);color:#f5ffff;font:16px system-ui;display:grid;min-height:100vh;place-items:center}form{width:min(92vw,400px);background:#102436;padding:28px;border:1px solid #285060;border-radius:22px}small{color:#5de4c4;letter-spacing:2px}input,button{width:100%;border:1px solid #37566c;border-radius:10px;background:#091929;color:white;padding:13px;margin:6px 0 17px;font:inherit}button{background:#56debf;color:#072c30;font-weight:bold}p{color:#ffc79e;margin:0}label{display:block;color:#c0d6de}</style>
<form method="post" action="/login"><small>NVT HOME · TX3</small><h1>Đăng nhập từ xa</h1>
<label>Tài khoản Dashboard<input name="user" autocomplete="username" required maxlength="32" autocapitalize="none"></label>
<label>Mật khẩu<input type="password" name="pass" autocomplete="current-password" required maxlength="128"></label>
<label>Mã Authenticator<input name="otp" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" maxlength="6" placeholder="6 chữ số" required></label>
<button>Vào Dashboard</button><p role="alert"></p></form><script>
document.querySelector('form').onsubmit=async function(e){
 e.preventDefault();const f=this,b=f.querySelector('button'),p=f.querySelector('p');b.disabled=true;p.textContent='Đang xác thực…';
 try{const r=await fetch('/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:f.user.value,password:f.pass.value,otp:f.otp.value})});
 if(r.ok){location.replace('/');return}
 p.textContent=r.status===429?'Thử lại sau 60 giây.':r.status>=500?'TX3 chưa sẵn sàng.':'Kiểm tra tài khoản, mật khẩu và dùng mã mới.'}
 catch{p.textContent='Mất kết nối.'}finally{f.otp.value='';b.disabled=false}
}</script></html>"""
def otp(seed,code,last):
    if not isinstance(code,str) or not re.fullmatch('[0-9]{6}',code):return None
    clock=int(time.time())//30
    generator=TOTP(base64.b32decode(seed),6,SHA1(),30)
    for step in (clock,clock-1,clock+1):
        if step>last and hmac.compare_digest(generator.generate(step*30),code.encode()):return step
    return None

class Manager:
    def __init__(self,path):
        self.path=path
        self.db=json.loads(path.read_bytes()) if path.exists() else dict(users={},events=[])
        self.pending={}
        self.sessions={}
        self.fail=collections.deque(maxlen=40)
        self.busy=False
    def save(self):
        n.put(self.path,json.dumps(self.db))
    def log(self,name,event,source='Admin'):
        self.db['events']=[dict(name=name,event=event,source=source,t=int(time.time()))]+self.db['events'][:79]
        self.save()
    def prune(self):
        now=time.time()
        self.sessions={k:v for k,v in self.sessions.items() if v['expires']>now}
        self.pending={k:v for k,v in self.pending.items() if v[1]>now}
    def manage(self,d):
        self.prune()
        name,uid,op=d['name'],d['uid'],d['op']
        users=self.db['users']
        u=users.get(name)
        if u and u['uid']!=uid:
            users.pop(name)
            self.pending.pop(name,None)
            self.drop(name)
            self.save()
            u=None
        seed=None
        if op=='begin':
            seed=base64.b32encode(secrets.token_bytes(20)).decode()
            self.pending[name]=(seed,time.time()+300,uid)
        elif op=='confirm':
            key,_,owner=self.pending[name]
            step=otp(key,d.get('otp'),-1)
            if step is None or uid!=owner:raise ValueError
            self.pending.pop(name)
            self.drop(name)
            u=users[name]=dict(uid=uid,seed=key,last=step,allowed=[],known=[])
            self.log(name,'Đã bật 2FA · chỉ xem')
        elif op=='disable':
            self.pending.pop(name,None)
            users.pop(name,None)
            self.drop(name)
            u=None
            self.log(name,'Đã khóa từ xa')
        elif op=='channels' and u:
            u['allowed']=d['allowed']
            self.log(name,'Đã cập nhật quyền điều khiển')
        elif op=='kick':
            self.drop(name,d['sid'])
            self.log(name,'Đã thu hồi phiên')
        elif op not in ('view','options'):raise ValueError
        return dict(enabled=bool(u),seed=seed,allowed=u['allowed'] if u else [],
            sessions=[{k:s[k] for k in ('sid','label','source','expires')} for s in self.sessions.values() if s['name']==name],
            events=[e for e in self.db['events'] if e['name']==name][:12])
    def drop(self,name,sid=None):
        self.sessions={k:s for k,s in self.sessions.items() if s['name']!=name or (sid is not None and sid!=s['sid'])}
    async def control(self,reader,writer):
        try:
            try:
                d=json.loads(await asyncio.wait_for(reader.readline(),3))
                result={'ok':True} if d.get('op')=='ping' else self.manage(d)
            except Exception:result={'error':True}
            writer.write(json.dumps(result).encode()+b'\n')
            await writer.drain()
        finally:writer.close()
    def attempt(self,name,source):
        now=time.monotonic()
        while self.fail and now-self.fail[0][0]>=60:self.fail.popleft()
        if self.busy or len(self.fail)>=40 or sum(ip==source or user==name for _,user,ip in self.fail)>=5:
            raise web.HTTPTooManyRequests()
        self.fail.append((now,name,source))

def channel(d):
    if not isinstance(d,dict):raise web.HTTPForbidden()
    parts=[d.get(k) for k in ('platform','deviceId','capability')]
    if not all(isinstance(x,str) and x for x in parts):raise web.HTTPForbidden()
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()
def bridge(cfg,m,stats):
    app=web.Application(client_max_size=8192)
    base='https://'+cfg['ip']+':8446'
    pin=Fingerprint(bytes.fromhex(cfg['cert']))
    async def client(app):
        async with ClientSession(cookie_jar=DummyCookieJar(),timeout=ClientTimeout(total=24)) as c:
            app['http']=c
            yield
    app.cleanup_ctx.append(client)
    async def handle(req):
        h=req.headers
        if not hmac.compare_digest(h.get('X-NVT-Edge','').encode(),cfg['edge'].encode()) or h.get('X-NVT-Site')!=cfg['host']:raise web.HTTPForbidden()
        path=req.path
        post=req.method=='POST'
        if path not in (WRITE if post else READ if req.method=='GET' else ()) or len(req.query_string)>512:raise web.HTTPNotFound()
        if post and (h.get('X-NVT-Origin')!='https://'+cfg['host'] or req.query_string):raise web.HTTPForbidden()
        if any(k in req.query for k in ('ticket','studio','admin','classic')):raise web.HTTPForbidden()
        try:source=str(ipaddress.ip_address(h.get('X-NVT-IP','')))
        except ValueError:raise web.HTTPForbidden()
        if stats.get('day')!=n.day():stats.update(day=n.day(),count=0)
        stats.update(last=int(time.time()),count=stats.get('count',0)+1)
        m.prune()
        sid=req.cookies.get(COOKIE,'')
        session=m.sessions.get(sid)
        users=m.db['users']
        async def upstream(path,token='',data=None):
            headers={'User-Agent':'NVT Remote'}
            if token:headers['Cookie']='__Host-nvt22='+token
            if data is not None:headers['Origin']=base
            for k in ('X-Account','X-MQ'):
                if k in h:headers[k]=h[k]
            try:
                async with app['http'].request('POST' if data is not None else 'GET',base+path,
                    params=list(req.query.items()) if not post else None,headers=headers,json=data,ssl=pin,allow_redirects=False) as r:
                    body=await r.read()
                    if 300<=r.status<400:raise web.HTTPBadGateway()
                    return r,body
            except web.HTTPException:raise
            except Exception:raise web.HTTPBadGateway()
        def clear(out):
            m.sessions.pop(sid,None)
            out.set_cookie(COOKIE,'',max_age=0,path='/',secure=True,httponly=True,samesite='Strict')
            return out
        if path=='/logout':
            if session:m.log(session['name'],'Đăng xuất',source)
            return clear(web.json_response({'ok':True}))
        if path=='/login':
            if req.content_type!='application/json':raise web.HTTPBadRequest()
            try:
                d=await req.json()
                name=d['name'].strip().lower()
                pw=d['password']
                if not re.fullmatch('[a-z0-9][a-z0-9_.-]{2,31}',name) or not isinstance(pw,str) or not 8<=len(pw)<=128:raise ValueError
            except (ValueError,KeyError,TypeError,AttributeError,RecursionError):raise web.HTTPBadRequest()
            m.attempt(name,source)
            u=users.get(name)
            step=otp(u['seed'],d.get('otp'),u['last']) if u else None
            if step is None:
                if u:m.log(name,'Đăng nhập thất bại',source)
                raise web.HTTPUnauthorized()
            m.busy=True
            try:
                u['last']=step
                m.save()
                r,_=await upstream('/login',data=dict(name=name,password=pw,remember=False))
                if r.status==429:raise web.HTTPTooManyRequests()
                if r.status!=200 or '__Host-nvt22' not in r.cookies:
                    m.log(name,'Đăng nhập thất bại',source)
                    raise web.HTTPUnauthorized()
                token=r.cookies['__Host-nvt22'].value
                r,body=await upstream('/me',token)
                if r.status!=200 or json.loads(body).get('uid')!=u['uid'] or users.get(name) is not u:raise web.HTTPUnauthorized()
                ua=h.get('User-Agent','')[:512]
                label=next((x for x in ('Android','iPhone','iPad','Windows','Macintosh','Linux') if x in ua),'Web')
                tag=hashlib.sha256((source+'|'+ua).encode()).hexdigest()
                fresh=tag not in u['known']
                u['known']=([tag]+u['known'])[:16] if fresh else u['known']
                m.log(name,('⚠ IP hoặc trình duyệt mới · ' if fresh else 'Đăng nhập · ')+label,source)
                m.sessions.pop(sid,None)
                live=[k for k,v in m.sessions.items() if v['name']==name]
                for expired in live[:-9]:m.sessions.pop(expired,None)
                key=secrets.token_urlsafe(32)
                m.sessions[key]=dict(name=name,token=token,expires=int(time.time())+28800,label=label,source=source,sid=secrets.token_hex(12))
                out=web.json_response({'ok':True})
                out.set_cookie(COOKIE,key,secure=True,httponly=True,samesite='Strict',path='/',max_age=28800)
                m.fail.pop()
                return out
            finally:m.busy=False
        if not session or session['name'] not in users:
            if path=='/':return web.Response(text=LOGIN,content_type='text/html')
            raise web.HTTPUnauthorized()
        u=users[session['name']]
        data=None
        if post:
            if req.content_type!='application/json':raise web.HTTPBadRequest()
            try:data=await req.json()
            except (ValueError,RecursionError):raise web.HTTPBadRequest()
            if m.sessions.get(sid) is not session or channel(data) not in u['allowed'] or h.get('X-Account')!=u['uid']:raise web.HTTPForbidden()
        r,body=await upstream(path,session['token'],data)
        if m.sessions.get(sid) is not session:raise web.HTTPUnauthorized()
        if r.status==401 or (path=='/' and b'id="login"' in body):
            return clear(web.Response(text=LOGIN,content_type='text/html') if path=='/' else web.Response(status=401))
        if r.status==200 and path=='/lan/state':
            state=json.loads(body)
            state.pop('ring',None)
            body=json.dumps(state).encode()
        if r.status==200 and path=='/':
            body=n.local_html(body.decode()).replace('"edit": true','"edit": false').replace('"camera": true','"camera": false').replace('"wall": true','"wall": false').encode()
        if post:m.log(session['name'],'Lệnh thiết bị · HTTP '+str(r.status),source)
        return web.Response(status=r.status,body=body,headers={'Content-Type':r.headers.get('Content-Type','application/octet-stream'),'Cache-Control':'no-store'})
    app.router.add_route('*','/{tail:.*}',handle)
    return app

def serve():
    cred=Path(os.environ['CREDENTIALS_DIRECTORY'])
    cfg=json.loads((cred/'access').read_bytes())
    cfg['edge']=(cred/'edge').read_text().strip()
    n.need(re.fullmatch('[0-9a-f]{64}',cfg['edge']),'Invalid edge secret')
    private=n.DATA/'personal'
    private.mkdir(mode=0o700,exist_ok=True)
    manager=Manager(private/'store.json')
    path=n.DATA/'status.json'
    stats=json.loads(path.read_bytes()) if path.exists() else {}
    app=bridge(cfg,manager,stats)
    async def tick():
        while True:
            try:
                async with app['http'].get('http://127.0.0.1:18747/ready',timeout=2) as r:ready=r.status==200
            except Exception:ready=False
            stats.update(ready=ready,time=int(time.time()),host=cfg['host'],mode='personal')
            n.put(path,json.dumps(stats),0o644)
            await asyncio.sleep(30)
    async def monitor(app):
        SOCK.unlink(missing_ok=True)
        async with await asyncio.start_unix_server(manager.control,path=str(SOCK)) as server:
            SOCK.chmod(0o600)
            task=asyncio.create_task(tick())
            try:yield
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    app.cleanup_ctx.append(monitor)
    web.run_app(app,host='127.0.0.1',port=18746,access_log=None,print=None)

ACTION="""
                if action=='remote32':
                    name=d['name']
                    user=members()['users'].get(name)
                    if not user:return reply(400,error='Chọn tài khoản Dashboard hiện có.')
                    op=d['op']
                    data=dict(name=name,uid=user['uid'],op=op,otp=d.get('otp'),sid=d.get('sid'))
                    if op in ('channels','options'):
                        options=await account_channels() if user['scope']!='view' else {}
                        if user['scope']=='select':options={k:v for k,v in options.items() if k in user['allowed']}
                        if op=='channels':
                            selected=d.get('allowed')
                            if not isinstance(selected,list) or not set(selected)<=options.keys():return reply(400,error='Kênh không hợp lệ.')
                            data['allowed']=sorted(set(selected))
                    try:
                        reader,writer=await asyncio.wait_for(asyncio.open_unix_connection('/run/nvt-cloud/control.sock'),3)
                        try:
                            writer.write(json.dumps(data).encode()+bytes([10]))
                            await writer.drain()
                            remote=json.loads(await asyncio.wait_for(reader.readline(),4))
                        finally:writer.close()
                    except (OSError,ValueError,asyncio.TimeoutError):
                        return reply(503,error='Bật kết nối Cloudflare trong Tổng quan rồi thử lại.')
                    if remote.get('error'):return reply(400,error='Kiểm tra mã 6 số và đồng hồ. Khóa thiết lập chỉ dùng trong 5 phút.')
                    if op=='options':remote['options']=options
                    return reply(remote32=remote)
"""
VIEW="""
function showRemote32(name,data){
 var box=el('remote32');box.textContent='';box.className='card115';
 function add(tag,text){return add115(box,tag,text)}
 function send(op,x){run('remote32',Object.assign({name:name,op:op},x||{}))}
 function btn(label,fn){return add115(box,'button',label,fn)}
 add('h3','Truy cập Internet · '+name);
 add('p',data.enabled?'Đã bật · '+data.allowed.length+' kênh được điều khiển':'Đang khóa · chỉ dùng trong mạng riêng');
 btn('Đóng',function(){box.textContent='';box.className=''});
 if(data.seed){
  add('p','Trong Google Authenticator, chọn + → Nhập khóa thiết lập → Theo thời gian. Đặt tên NVT '+name+'. Giữ kín khóa này.');
  var key=add('code',data.seed);key.style.wordBreak='break-all';
  var pin=add('input','');pin.inputMode='numeric';pin.autocomplete='off';pin.placeholder='Mã 6 số';pin.maxLength=6;
  btn('Xác minh và bật',function(){send('confirm',{otp:pin.value});pin.value=''});
  setTimeout(function(){if(box.contains(key))box.textContent='Khóa đã hết hạn. Mở lại để tạo khóa mới.'},300000)
 }else{
  btn(data.enabled?'Đổi khóa 2FA':'Thiết lập 2FA',function(){if(!data.enabled||confirm('Sau khi xác minh khóa mới, mọi phiên từ xa sẽ đóng và quyền trở về chỉ xem.'))send('begin')});
 }
 if(data.enabled){
  btn('Khóa từ xa',function(){if(confirm('Ngắt mọi phiên từ xa của '+name+' và xóa khóa 2FA?'))send('disable')});
  if(!data.options)btn('Chọn kênh điều khiển',function(){send('options')});
  else{
   add('p','Chỉ tích những kênh được phép điều khiển từ Internet. Để trống để chỉ xem. Cẩn trọng với cổng và cửa cuốn.');
   var checks={};Object.keys(data.options).forEach(function(k){
    var row=add('label','');row.style.display='block';var c=add115(row,'input','');c.type='checkbox';c.style.width='auto';c.checked=data.allowed.indexOf(k)>=0;checks[k]=c;add115(row,'span',data.options[k])
   });
   btn('Lưu quyền',function(){if(confirm('Áp dụng các kênh đã chọn cho truy cập Internet?'))send('channels',{allowed:Object.keys(checks).filter(function(k){return checks[k].checked})})})
  }
  add('h4','Phiên từ xa · '+data.sessions.length);
  data.sessions.forEach(function(s){add('p',s.label+' · '+s.source+' · đến '+new Date(s.expires*1000).toLocaleString());btn('Ngắt phiên',function(){send('kick',{sid:s.sid})})})
 }
 add('h4','Nhật ký gần đây');data.events.forEach(function(e){add('p',new Date(e.t*1000).toLocaleString()+' · '+e.event+' · '+e.source)});
 box.scrollIntoView()
}
"""
def patch(old):
    s=old.decode()
    def sub(a,b):
        nonlocal s
        n.need(s.count(a)==1,'Admin incompatible: '+a)
        s=s.replace(a,b)
    a="                if action=='cloud31':"
    sub(a,ACTION+a)
    sub('<div id="users22">','<div id="remote32"></div><div id="users22">')
    sub('function accounts22(data){',VIEW+'function accounts22(data){')
    a="add115(row,'button','Đăng xuất mọi máy'"
    sub(a,"add115(row,'button','Truy cập từ xa',function(){run('remote32',{name:u.name,op:'view'})});"+a)
    a="if(action==='account'){if(d.caps)"
    sub(a,"if(action==='remote32'){showRemote32(extra.name,d.remote32);el('note').textContent='Đã tải quyền truy cập từ xa';return}"+a)
    sub("el('studioLink').textContent='';accountForm22(null)","el('remote32').textContent='';el('studioLink').textContent='';accountForm22(null)")
    compile(s,'admin.py','exec')
    return s.encode()

UNIT=n.UNIT/'nvt-cloud.service'
BACK=n.BASE/'personal32'
def plan():
    old=n.ADMIN.read_bytes()
    unit=UNIT.read_bytes()
    n.need(n.CODE.is_file() and (n.BASE/'access').is_file() and not BACK.exists() and not CODE.exists(),'Install base NVT Cloud first, or use status if installed.')
    n.need(not (n.ROOT/'cloud31.off').exists(),'Enable Cloudflare in Admin first')
    n.need(not json.loads((n.BASE/'access').read_bytes()).get('emails'),'Existing Access configuration detected. No changes.')
    a=b'ExecStart=/usr/bin/python3 -I /usr/local/lib/nvt-cloud.py serve'
    n.need(unit.count(a)==1,'Unsupported service')
    new=unit.replace(a,b'''RuntimeDirectory=nvt-cloud
RuntimeDirectoryMode=0700
LoadCredential=edge:/etc/nvt-cloud/personal32/edge
ExecStart=/usr/bin/python3 -I /usr/local/lib/nvt-personal.py serve''')
    return old,patch(old),unit,new
def probe():
    import socket,http.client
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(3)
        client.connect(str(SOCK))
        client.sendall(b'{"op":"ping"}'+bytes([10]))
        with client.makefile('rb') as stream:
            n.need(json.loads(stream.readline(1024))=={'ok':True},'Control socket error')
    c=http.client.HTTPConnection('127.0.0.1',18746,timeout=3)
    try:
        c.request('GET','/')
        n.need(c.getresponse().status==403,'Bridge not locked')
    finally:c.close()

def restart():
    n.system('daemon-reload')
    n.system('restart','nvt-cloud.service')
    n.system('restart','nvt-admin.service')
    n.check_admin()
def rollback():
    old=(BACK/'admin').read_bytes()
    for path,label in [(n.ADMIN,'admin'),(UNIT,'unit')]:
        n.need(path.read_bytes() in [(BACK/label).read_bytes(),(BACK/(label+'.new')).read_bytes()],'File changed: '+str(path))
    n.put(n.ADMIN,old,stat.S_IMODE(n.ADMIN.stat().st_mode))
    n.put(UNIT,(BACK/'unit').read_bytes(),0o644)
    restart()
    CODE.unlink(missing_ok=True)
    (BACK/'edge').unlink(missing_ok=True)
    BACK.rename(n.BASE/('archive-'+str(time.time_ns())))
    print('Restored NVT Cloud. Remove NVT_EDGE_KEY and restore the old Worker. Private enrollments retained.')
def main():
    if sys.argv[1:]==['serve']:return serve()
    n.need(os.geteuid()==0,'Use sudo')
    import fcntl
    lock=open('/root/.nvt-cloud.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    op=sys.argv[1] if len(sys.argv)==2 else 'help'
    if op=='check':
        plan()
        print('NVT Personal compatible')
    elif op=='install':
        old,new,unit,replacement=plan()
        n.need(n.ask('Install NVT Personal and restart Admin + bridge? YES: ').strip()=='YES','Cancelled')
        import tempfile
        with tempfile.TemporaryDirectory(dir=n.BASE) as folder:
            temp=Path(folder)
            for k,v in [('admin',old),('admin.new',new),('unit',unit),('unit.new',replacement),('edge',secrets.token_hex(32))]:n.put(temp/k,v)
            temp.rename(BACK)
        try:
            n.put(CODE,Path(__file__).read_bytes(),0o644)
            n.put(UNIT,replacement,0o644)
            n.put(n.ADMIN,new,stat.S_IMODE(n.ADMIN.stat().st_mode))
            restart()
            for _ in range(12):
                if SOCK.is_socket():break
                time.sleep(1)
            n.need(SOCK.is_socket(),'Remote socket missing')
            n.system('is-active','nvt-cloud.service')
            probe()
        except BaseException:
            rollback()
            raise
        print('NVT Personal installed. All new accounts start disabled. Configure NVT_EDGE_KEY and 2FA.')
    elif op=='secret':
        n.need(sys.stdout.isatty(),'Use private interactive terminal')
        print((BACK/'edge').read_text())
    elif op=='status':
        n.need(BACK.is_dir(),'Personal mode not installed')
        n.system('is-active','nvt-cloud.service')
        n.system('is-active','nvt-link.service')
        probe()
        print('Personal mode: control OK, edge protection OK')
        print((n.DATA/'status.json').read_text())
    elif op=='rollback':
        if n.ask('Restore previous Admin and Cloud mode? YES: ').strip()=='YES':rollback()
    else:print('check | install | secret | status | rollback')
if __name__=='__main__':main()
