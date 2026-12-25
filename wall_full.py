import os,sys,time,json,hashlib,stat,subprocess,tempfile,ssl,http.client,fcntl,ast
from pathlib import Path
ROOT=Path('/opt/nvt')
BACK=Path('/root/nvt-wall-full')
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
def build(name,b):
    s=b.decode()
    ensure('def wallpage(result):' in s,'Requires iPad Studio')
    s+="""
_wall_full27=wallpage
def wallpage(result):
    css='body>header{display:none!important}body #board{top:4px!important;height:auto!important}body #nav20{bottom:1px!important}'
    return _wall_full27(result).replace('</style>',css+'</style>',1)
"""
    compile(s,name,'exec')
    return s.encode()
def restart(ip,on):
    subprocess.run(['systemctl','restart','nvt.service'],check=True,timeout=100)
    for _ in range(20):
        time.sleep(1)
        try:
            status,h=probe(ip,8446,'/wall-editor')
            if status==200 and b'wall-view' in h and probe(ip,8446,'/me')[0]==401:return
        except Exception:pass
    raise RuntimeError('Dashboard health check failed')
def deploy(mode):
    paths=[MODULE]
    for p in paths:ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+str(p))
    old={p:p.read_bytes() for p in paths}
    perm={p:stat.S_IMODE(p.stat().st_mode) for p in paths}
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    undo=mode=='--rollback'
    if undo:
        new={p:(BACK/p.name).read_bytes() for p in paths}
        ensure(all(build(p.name,new[p])==old[p] for p in paths),'Files changed')
    else:
        if all(b'_wall_full27' in x for x in old.values()):return print('Already installed')
        ensure(not BACK.exists() and not any(b'_wall_full27' in x for x in old.values()),'Check existing backup')
        new={p:build(p.name,v) for p,v in old.items()}
    if mode=='--check':return print('Wall fullscreen patch compatible')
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
