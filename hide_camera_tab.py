import os,sys,stat,json,fcntl,runpy
from pathlib import Path
lib=runpy.run_path(str(Path(__file__).with_name('wall_full.py')))
ensure=lib['ensure']
p=lib['ROOT']/'lan.py'
backup=Path('/root/nvt-tab30.bak')
def build(b):
    s=b.decode()
    a='nav.hidden=(!pages20.length&&!(typeof person22!=="undefined"&&person22.wall))||editing;'
    z="if(typeof person22!=='undefined'&&person22.wall){var ez=document.createElement('button');"
    ensure(s.count(z)==1 and a in s,'Check camera version')
    s=s.replace(a,'nav.hidden=!pages20.length||editing;',1).replace(z,'if(false)/*tab30*/'+z,1)
    compile(s,str(p),'exec')
    return s.encode()
def main(mode):
    ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check lan.py')
    old=p.read_bytes()
    undo=mode=='--rollback'
    if undo:
        new=backup.read_bytes()
        ensure(build(new)==old,'Files changed')
    else:
        if b'/*tab30*/' in old:return print('Already installed')
        ensure(not backup.exists(),'Check backup')
        new=build(old)
    if mode=='--check':return print('Camera tab patch compatible')
    ip=json.loads((p.parent/'nvt.json').read_bytes())['ip']
    perm=stat.S_IMODE(p.stat().st_mode)
    if input(('Rollback' if undo else 'Install')+' and restart nvt? Type YES: ')!='YES':return
    if not undo:lib['put'](backup,old)
    try:
        lib['put'](p,new,perm)
        lib['restart'](ip,not undo)
    except BaseException:
        lib['put'](p,old,perm)
        lib['restart'](ip,undo)
        if not undo:backup.unlink()
        raise
    if undo:backup.unlink()
    print('OK')
if __name__=='__main__':
    ensure(os.geteuid()==0 and sys.argv[1:] in ([],['--check'],['--rollback']),'Use sudo')
    with open('/root/.nvt-cloud.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        main(next(iter(sys.argv[1:]),''))
