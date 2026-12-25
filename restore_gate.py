import os,sys,time,json,hashlib,stat,subprocess,tempfile,ssl,http.client,fcntl,ast
from pathlib import Path
ROOT=Path('/opt/nvt')
BACK=Path('/root/nvt-gate-restore')
MODULE=ROOT/'ipad_studio.py'
SERVICES=['nvt.service','nvt-admin.service']
def ensure(cond,msg):
    if not cond:raise RuntimeError(msg)
def put(p,data,mode=0o600):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        try:
            f.write(data);f.flush();os.fchmod(f.fileno(),mode);os.fsync(f.fileno())
            os.replace(f.name,p)
        finally:Path(f.name).unlink(missing_ok=True)
def probe(ip,port,path):
    c=http.client.HTTPSConnection(ip,port,timeout=3,context=ssl._create_unverified_context())
    try:
        c.connect()
        ensure(c.sock.getpeercert(binary_form=True)==ssl.PEM_cert_to_DER_cert((ROOT/'dashboard.crt').read_text()),'Unexpected certificate')
        c.request('GET',path)
        r=c.getresponse()
        return r.status,r.read(240000)
    finally:c.close()
LIB=r'''
async def gate_state(base,h):
    import aiohttp
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10),cookie_jar=aiohttp.DummyCookieJar()) as client:
        async with client.get(base+'/state',headers=h,allow_redirects=False) as r:
            if r.status!=200:raise ValueError
            return await r.json(content_type=None)

def merge_gate(prev,cloud,state,user,allowed,key):
    cfg=cloud.get('settings') or {}
    gate=cfg.get('gate')
    if not isinstance(gate,str) or not gate or gate==cfg.get('roller'):
        return 'Cloudflare chưa có kênh cổng riêng. Kiểm tra cấu hình trên Dashboard cũ.'
    matches=[(d,c) for d in state['devices'] for c in d.get('caps',[])
             if d['platform']+':'+d['id']+'/'+str(c['id'])==gate and c.get('type')=='bool']
    if len(matches)!=1:return 'Không xác định được duy nhất một kênh cổng từ Gateway.'
    d,c=matches[0]
    if not allowed(user,d['platform'],d['id'],c['id']):
        return 'Tài khoản chưa được cấp quyền điều khiển kênh cổng.'
    prefs=prev.get('settings') or {}
    if not prefs:return 'Hãy lưu trang iPad trước khi nhập cổng.'
    if prefs.get('roller')==gate:return 'Kênh đang dùng cho cửa cuốn. Kiểm tra lại.'
    if prefs.get('gate')==gate:return 'Đã đúng kênh cổng. Kiểm tra kênh bị ẩn và quyền camera.'
    if re.search('[<>"\\\\]|[\\x00-\\x1f]',gate) or len(gate)>300:raise ValueError
    data=dict(prev,settings=dict(prefs,gate=gate))
    msg='Cổng · '+str(d.get('name') or d['id'])+' · '+str(c.get('name') or c['id'])+' ('+str(c['id'])+'). Chỉ đổi kênh cổng, không gửi lệnh.'
    raw=json.dumps([key,'gate',prev,data,msg],sort_keys=True).encode()
    return data,msg,hashlib.sha256(raw).hexdigest()

def add_gate(s):
    def change(old,new):
        nonlocal s
        if s.count(old)!=1:raise ValueError(old)
        s=s.replace(old,new)
    change('<button id="cloud">','<button id="gateOnly">Nhập cổng Cloudflare</button><button id="cloud">')
    change("'undo','import','cloud'","'undo','import','cloud','gateOnly'")
    change('async function readCloud(apply){',"var gateImport=false; async function readCloud(apply,gate){if(!apply)gateImport=!!gate;")
    change("fetch('/wall-cloud',","fetch(gateImport?'/wall-gate':'/wall-cloud',")
    change(" el('cloud').onclick="," el('gateOnly').onclick=function(){readCloud(false,true)}; el('cloud').onclick=")
    return s
SHELL=add_gate(SHELL)
'''
def build(name,b):
    s=b.decode()
    ensure('/wall-cloud' in s,'Install restore_cloud.py first')
    if name=='lan.py':
        def change(old,new):
            nonlocal s
            ensure(s.count(old)==1,'Unexpected version: '+old)
            s=s.replace(old,new)
        change("if post and path=='/wall-cloud':","if post and path in ('/wall-cloud','/wall-gate'):")
        change("try:cloud=await WST['cloud_read'](CLOUD,globals()['headers'](cookie))","""try:
                    hcloud=globals()['headers'](cookie)
                    cloud=await WST['cloud_read'](CLOUD,hcloud)
                    if path=='/wall-gate':gstate=await WST['gate_state'](CLOUD,hcloud)""")
        change("try:data,msg,digest=WST['merge_cloud'](prev,cloud,nvt3_seed,check_tabs,studio)","""try:
                    if path=='/wall-gate':
                        merged=WST['merge_gate'](prev,cloud,gstate,database22()['users'][u['name']],can22,studio)
                        if isinstance(merged,str):return result(error=merged)
                        data,msg,digest=merged
                    else:data,msg,digest=WST['merge_cloud'](prev,cloud,nvt3_seed,check_tabs,studio)""")
        ensure(len(s.encode())<131072,'lan.py size')
    else:
        tree=ast.parse(s)
        shell=next(ast.literal_eval(x.value) for x in tree.body if isinstance(x,ast.Assign) and getattr(x.targets[0],'id',None)=='SHELL')
        env={'SHELL':shell}
        for x in tree.body:
            if isinstance(x,ast.Assign) and getattr(x.targets[0],'id',None)=='SHELL' and isinstance(x.value,ast.Call):
                ensure(all(isinstance(y,(ast.Call,ast.Attribute,ast.Name,ast.Load,ast.Constant)) and (not isinstance(y,ast.Attribute) or y.attr=='replace') and (not isinstance(y,ast.Name) or y.id=='SHELL') for y in ast.walk(x.value)),'Unknown Studio')
                exec(compile(ast.Module([x],type_ignores=[]),'shell','exec'),env)
        exec(LIB,env)
        s+=LIB
    compile(s,name,'exec')
    return s.encode()
def restart(ip,on):
    subprocess.run(['systemctl','restart','nvt.service'],check=True,timeout=100)
    for _ in range(20):
        time.sleep(1)
        try:
            status,h=probe(ip,8446,'/wall-editor')
            if status==200 and b'wall-view' in h and (b'/wall-gate' in h)==on and probe(ip,8446,'/me')[0]==401:return
        except Exception:pass
    raise RuntimeError('Dashboard health check failed')
def deploy(mode):
    paths=[MODULE,ROOT/'lan.py']
    for p in paths:ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+str(p))
    old={p:p.read_bytes() for p in paths}
    perm={p:stat.S_IMODE(p.stat().st_mode) for p in paths}
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    undo=mode=='--rollback'
    if undo:
        new={p:(BACK/p.name).read_bytes() for p in paths}
        ensure(all(build(p.name,new[p])==old[p] for p in paths),'Files changed')
    else:
        if all(b'/wall-gate' in x for x in old.values()):return print('Already installed')
        ensure(not BACK.exists() and not any(b'/wall-gate' in x for x in old.values()),'Check existing backup')
        new={p:build(p.name,v) for p,v in old.items()}
    if mode=='--check':return print('Gate restore patch compatible')
    if input(('Rollback' if undo else 'Install')+' and restart nvt? Type YES: ')!='YES':return
    if not undo:
        BACK.mkdir(mode=0o700)
        for p,v in old.items():put(BACK/p.name,v)
    try:
        for p,v in new.items():put(p,v,perm[p])
        restart(ip,not undo)
    except BaseException:
        for p,v in old.items():put(p,v,perm[p])
        restart(ip,undo)
        if not undo:BACK.rename(str(BACK)+'-failed-'+str(time.time_ns()))
        raise
    if undo:BACK.rename(str(BACK)+'-old-'+str(time.time_ns()))
    print('OK')
if __name__=='__main__':
    ensure(sys.argv[1:] in ([],['--check'],['--rollback']) and os.geteuid()==0,'Use sudo, --check or --rollback')
    with open('/root/.nvt-cloud.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        deploy(next(iter(sys.argv[1:]),''))
