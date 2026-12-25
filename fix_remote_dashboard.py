"""Dashboard via private Tailscale Serve, alongside NVT Ops Admin. Run over LAN SSH."""
import os,sys,json,re,ssl,time,http.client,subprocess as sp,stat,tempfile,fcntl
from pathlib import Path
LAN=Path('/opt/nvt/lan.py')
BASE=Path('/root/nvt-ops')
OLD=BASE/'before-remote-dashboard.py'
REMOTE=Path('/etc/nvt-ops-remote')
PORT=8446
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def patch(s):
    def swap(a,b):
        nonlocal s
        need(s.count(a)==1,'Unsupported Dashboard build: '+a[:46])
        s=s.replace(a,b)
    swap("        if host!=local and (not db['host'] or host!=db['host']):",r"""        if req.remote=='127.0.0.1':
            try:admin_name=Path('/etc/nvt-ops-remote').read_text().strip()
            except OSError:raise web.HTTPForbidden()
            if not re.fullmatch(r'[a-z0-9.-]+\.ts\.net:9443',admin_name):raise web.HTTPForbidden()
            ts_name=admin_name[:-4]+'8446'
            if host not in (ts_name,'127.0.0.1:8446','localhost:8446'):raise web.HTTPForbidden()
            if host!=ts_name:
                headers=req.headers.copy()
                headers['Host']=ts_name
                req=req.clone(headers=headers)
                host=ts_name
        elif host!=local and (not db['host'] or host!=db['host']):""")
    line='            await web.TCPSite(runner,ip,8446,ssl_context=ctx).start()'
    swap(line,line+"\n            await web.TCPSite(runner,'127.0.0.1',8446,ssl_context=ctx).start()")
    swap(r"$(\'navAdmin3\').onclick=function(){",r"$(\'navAdmin3\').onclick=function(){if(location.hostname.endsWith(\'.ts.net\')&&location.port===\'8446\'&&window.self===window.top){location.href=\'https://\'+location.hostname+\':9443/admin\';return}")
    s=s.replace("location.hostname+':8445/admin'","location.hostname+(location.hostname.endsWith('.ts.net')?':9443/admin':':8445/admin')")
    compile(s,'lan.py','exec')
    return s.encode()
def put(p,b,mode):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        try:
            f.write(b);f.flush();os.fchmod(f.fileno(),mode);os.fsync(f.fileno())
            os.replace(f.name,p)
        finally:Path(f.name).unlink(missing_ok=True)
def run(*args):sp.run(args,check=True,timeout=120)
def config():
    obj=json.loads(sp.check_output(['tailscale','serve','status','--json'],timeout=15) or b'{}') or {}
    need(not any((obj.get('AllowFunnel') or {}).values()),'Funnel active. Stop.')
    return obj
def check(addr,host):
    c=http.client.HTTPSConnection(addr,PORT,timeout=4,context=ssl._create_unverified_context())
    try:
        c.request('GET','/',headers={'Host':host})
        r=c.getresponse()
        return r.status==200 and b'password' in r.read().lower()
    finally:c.close()
def ready(ip,host):
    for _ in range(18):
        try:
            if check(ip,ip+':8446') and check('127.0.0.1',host):return
        except (OSError,http.client.HTTPException):pass
        time.sleep(1)
    raise RuntimeError('Dashboard login page unavailable')
def main(undo):
    mode=stat.S_IMODE(LAN.stat().st_mode)
    need(LAN.resolve()==LAN and LAN.stat().st_uid==0 and not mode&0o022,'Check lan.py owner')
    cur=LAN.read_bytes()
    cfg=config()
    exists='8446' in (cfg.get('TCP') or {})
    if undo:
        old=OLD.read_bytes()
        need(patch(old.decode())==cur,'Local Dashboard changed, refusing overwrite')
        if exists:
            need('https+insecure://127.0.0.1:8446' in json.dumps(cfg),'Mapping changed')
            run('tailscale','serve','--https=8446','off')
        put(LAN,old,mode)
        run('systemctl','restart','nvt.service')
        OLD.unlink()
        return
    admin=REMOTE.read_text().strip()
    need(re.fullmatch(r'[a-z0-9.-]+\.ts\.net:9443',admin),'Configure NVT Ops remote first')
    host=admin[:-4]+'8446'
    ip=json.loads((LAN.parent/'nvt.json').read_text())['ip']
    if OLD.exists() and exists and patch(OLD.read_text())==cur:
        ready(ip,host)
        print('https://'+host+'/')
        return
    need(not exists and not OLD.exists(),'Existing 8446 mapping or backup. No changes.')
    new=patch(cur.decode())
    need(len(new)<=131072,'lan.py too large')
    need(check(ip,ip+':8446'),'Check LAN login page first')
    need(input('Restart NVT and enable private Dashboard 8446? YES: ').strip()=='YES','Cancelled')
    put(OLD,cur,0o600)
    os.sync()
    try:
        put(LAN,new,mode)
        run('systemctl','restart','nvt.service')
        ready(ip,host)
        run('tailscale','serve','--bg','--https=8446','https+insecure://127.0.0.1:8446')
    except BaseException:
        put(LAN,cur,mode)
        run('systemctl','restart','nvt.service')
        OLD.unlink()
        raise
    print('NVT DASHBOARD OK\nhttps://'+host+'/')
if __name__=='__main__':
    need(os.geteuid()==0 and sys.argv[1:] in ([],['--rollback']),'sudo python3 -I fix_remote_dashboard.py [--rollback]')
    with (BASE/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        main(bool(sys.argv[1:]))
