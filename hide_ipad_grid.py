import os,sys,time,json,hashlib,stat,subprocess,tempfile,ssl,http.client,fcntl,ast
from pathlib import Path
ROOT=Path('/opt/nvt')
BACK=Path('/root/nvt-hide-grid')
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
    marker="if(typeof person22!=='undefined'&&person22.wall){var ez=document.createElement('button');"
    ensure('def wallpage(result):' in s,'Requires iPad Studio')
    extra="""
# Kiosk only. Keep the door camera and account permissions unchanged.
_original_wallpage_grid=wallpage
def wallpage(result):
    return _original_wallpage_grid(result.replace(%r,%r,1).replace('nav.hidden=(!pages20.length&&!(typeof person22!=="undefined"&&person22.wall))||editing;','nav.hidden=!pages20.length||editing;',1))
"""%(marker,marker.replace("&&person22.wall","&&false"))
    out=s+extra
    compile(out,name,'exec')
    return out.encode()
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
    ensure("if(typeof person22!=='undefined'&&person22.wall){var ez=document.createElement('button');" in (ROOT/'lan.py').read_text(),'Camera grid not found')
    old={p:p.read_bytes() for p in paths}
    perm={p:stat.S_IMODE(p.stat().st_mode) for p in paths}
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    undo=mode=='--rollback'
    if undo:
        new={p:(BACK/p.name).read_bytes() for p in paths}
        ensure(all(build(p.name,new[p])==old[p] for p in paths),'Files changed')
    else:
        if all(b'_original_wallpage_grid' in x for x in old.values()):return print('Already installed')
        ensure(not BACK.exists() and not any(b'_original_wallpage_grid' in x for x in old.values()),'Check existing backup')
        new={p:build(p.name,v) for p,v in old.items()}
    if mode=='--check':return print('iPad camera grid patch compatible')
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
