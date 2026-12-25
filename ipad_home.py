import os,sys,time,json,stat,subprocess,tempfile,ssl,http.client,fcntl
from pathlib import Path
ROOT=Path('/opt/nvt')
BACK=Path('/root/nvt-ipad-home28')
MODULE=ROOT/'ipad_studio.py'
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
p=MODULE
backup=BACK
extra="""
_original_home28=wallpage
def wallpage(result):
    result=_original_home28(result)
    js=''';(function(){
 function fit(){
  var root=document.documentElement;
  var home=navigator.standalone===true&&/iPad/.test(navigator.userAgent)&&innerWidth===1024&&innerHeight>=740&&innerHeight<=768;
  root.classList.toggle('home28',home);
 }
 fit();function again(){fit();setTimeout(fit,350)}
 window.addEventListener('resize',again);
 window.addEventListener('pageshow',again);
 document.addEventListener('visibilitychange',again)
})();'''
    css='html.home28 body #board{position:fixed!important;top:24px!important;height:auto!important}html.home28 body #nav20{position:fixed!important;bottom:1px!important}'
    return result.replace("'use strict';","'use strict';"+js,1).replace('</style>',css+'</style>',1)
"""
def restart(ip,on):
    subprocess.run(['systemctl','restart','nvt.service'],check=True,timeout=100)
    for _ in range(20):
        time.sleep(1)
        try:
            status,h=probe(ip,8446,'/wall-editor')
            if status==200 and b'wall-view' in h and probe(ip,8446,'/me')[0]==401:return
        except Exception:pass
    raise RuntimeError('Dashboard health check failed')
def main(mode):
    ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check module')
    old=p.read_bytes()
    perm=stat.S_IMODE(p.stat().st_mode)
    undo=mode=='--rollback'
    if undo:
        new=backup.read_bytes()
        ensure(new+extra.encode()==old,'Module changed')
    else:
        if b'_original_home28' in old:return print('Already installed')
        ensure(not backup.exists() and b'_wall_full27' in old,'Check backup or install wall_full.py')
        new=old+extra.encode()
    compile(new,str(p),'exec')
    if mode=='--check':return print('iPad Home compatible')
    ip=json.loads((p.parent/'nvt.json').read_bytes())['ip']
    if input(('Rollback' if undo else 'Install')+' and restart nvt? Type YES: ')!='YES':return
    if not undo:put(backup,old)
    try:
        put(p,new,perm)
        restart(ip,not undo)
    except BaseException:
        put(p,old,perm)
        restart(ip,undo)
        if not undo:backup.unlink()
        raise
    if undo:backup.unlink()
    print('OK')
if __name__=='__main__':
    ensure(os.geteuid()==0 and sys.argv[1:] in ([],['--check'],['--rollback']),'Use sudo')
    with open('/root/.nvt-cloud.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        main(next(iter(sys.argv[1:]),''))
