"""NVT Home 40. Reconcile the optional UI3 drag layer before applying the shared display patch."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
here=Path(__file__).resolve().parent
release=runpy.run_path(str(here/'dashboard39.py'))
previous=release['previous']
ensure,root,put,digest,bridge=[release[k] for k in ('ensure','root','put','digest','bridge')]
backup=Path('/root/nvt-dashboard40')
mark='nvtRelease40'

def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed: '+name)
    try:
        if name=='lan.py' and b'adminDrag34' not in raw:
            # V35/V36 did not require the optional admin-only editor fix.
            # Install its event handlers in memory only, then let V38/V39
            # apply their normal permission checks to that block.
            drag=runpy.run_path(str(here/'admin_layout_lan.py'))
            anchor=b"    script=ui_script.replace('DATA22',"
            for token in (anchor,b'function start21(){',b'function select21(i){',
                          b'function change21(next,index){',b'function rect21(e,t){',
                          b'function gridValid21(g){',b"mask.id='mask21_'+i",b'function move21(ev){'):
                ensure(raw.count(token)==1,'Missing or duplicate UI3 editor hook: '+token.decode())
            ensure(b'b.clientWidth/48,h=b.clientHeight/32' in raw,'Requires 48x32 editor')
            ensure(b'nvtRelease38' not in raw,'Incomplete UI3 installation')
            raw=raw.replace(anchor,drag['PATCH'].encode()+anchor,1)
        if b'nvtRelease39' not in raw:
            raw=release['build'](name,raw)
        if name=='lan.py':
            for token in (b'adminDrag34',b'hold39',b'if modern and u.get(\'edit\') is True:',b'grant39'):
                ensure(token in raw,'Incomplete editor: '+token.decode())
        out=raw+b'\n# nvtRelease40\n'
        compile(out,name,'exec')
        return out
    except (RuntimeError,ValueError,SyntaxError) as e:
        raise RuntimeError('NVT 40 / '+name+': '+str(e)) from e

def restart(ip,installed,paths,active):
    # Rollback may restore a pre-38 or mixed source set. Verify actual version
    # of this transaction, without assuming all previous patches were present.
    previous['previous']['restart'](ip,b'#hero36' in (root/'admin.py').read_bytes())
    if active:
        subprocess.run(['systemctl','restart','nvt-cloud.service'],check=True,timeout=90)
        time.sleep(2)
        subprocess.run(['systemctl','is-active','--quiet','nvt-cloud.service'],check=True)
    for p in paths.values():
        ensure((mark.encode() in p.read_bytes())==installed,'Incomplete update: '+p.name)
def main(op):
    ensure(op in ['check','install','rollback'],'check | install | rollback')
    ensure(os.geteuid()==0,'Use sudo')
    lock=open('/root/.nvt-cloud.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    ip=json.loads((root/'nvt.json').read_bytes())['ip']
    paths={n:root/n for n in previous['names']}
    if bridge.exists():paths[bridge.name]=bridge
    names=list(paths)
    active=bridge.name in paths and subprocess.run(['systemctl','is-active','--quiet','nvt-cloud.service'],timeout=10).returncode==0
    old={};mode={}
    for n in names:
        p=paths[n]
        ensure(p.resolve()==p and p.is_file() and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+n)
        old[n]=p.read_bytes();mode[n]=stat.S_IMODE(p.stat().st_mode)
    undo=op=='rollback'
    if undo:
        hashes=json.loads((backup/'manifest.json').read_bytes())
        ensure(set(hashes)==set(names),'Components changed since installation')
        new={n:(backup/n).read_bytes() for n in names}
        for n in names:
            ensure([digest(new[n]),digest(old[n])] == hashes[n],'Files changed since install: '+n)
    else:
        if all(mark.encode() in v for v in old.values()):return print('NVT 40 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard40 before proceeding')
        if op=='check':return print('NVT 40 compatible')
        backup.mkdir(mode=0o700)
        for n in names:put(backup/n,old[n])
        put(backup/'manifest.json',json.dumps({n:[digest(old[n]),digest(new[n])] for n in names}).encode())
    try:
        for n in names:put(paths[n],new[n],mode[n])
        restart(ip,not undo,paths,active)
    except BaseException:
        for n in names:put(paths[n],old[n],mode[n])
        restart(ip,undo,paths,active)
        if not undo:backup.rename(backup.with_name(backup.name+'-failed-'+str(time.time_ns())))
        raise
    if undo:backup.rename(backup.with_name(backup.name+'-old-'+str(time.time_ns())))
    print('Restored' if undo else 'NVT 40 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
