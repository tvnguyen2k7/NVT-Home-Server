import os,sys,stat,subprocess,time,tempfile,fcntl
from pathlib import Path
TARGET=Path('/opt/nvt/admin.py')
BACK=Path('/root/nvt-store-v21')
CHECK=r"""
def installed_store_packages(packages):
    versions={}
    try:
        with open('/var/lib/dpkg/status',encoding='utf8',errors='replace') as stream:
            fields={}
            seen=False
            def finish():
                name=fields.get('Package')
                if name not in packages:return
                status=fields.get('Status','').split()
                if len(status)!=3 or status[1]!='ok':
                    versions[name]=None
                elif status[2]=='installed':
                    versions[name]=fields.get('Version') or None
                elif status[2] not in ('not-installed','config-files'):
                    versions[name]=None
            for line in stream:
                if not line.strip():
                    finish()
                    fields={}
                    continue
                key,_,value=line.partition(':')
                if key in ('Package','Status','Version'):
                    fields[key]=value.strip()
                    if key=='Status':seen=True
            finish()
            if seen:return versions
    except OSError:pass
    return None

def store_versions():
    global _store_cache
    packages=(*PACKAGES,*MAP.values())
    versions=installed_store_packages(packages)
"""
def patch(source):
    if 'def base_rows()' not in source or 'def installed_store_packages' in source:
        sys.exit('Requires NVT Addons V2. Check installed version.')
    start=source.index('def store_versions():')
    end=source.index('    now=time.monotonic()',start)
    source=source[:start]+CHECK+source[end:]
    def change(a,b):
        nonlocal source
        if source.count(a)!=1:raise ValueError(a)
        source=source.replace(a,b)
    change('if versions is None:', 'if versions is None or (k in versions and versions[k] is None):')
    change('Không đọc được gói','Kiểm tra trạng thái dpkg')
    change('Chưa có gói APT','Chưa cài · chưa thấy phiên bản trong APT')
    change('600 if candidates else 60','90 if candidates else 30')
    compile(source,'admin.py','exec')
    return source

def write(path,data,mode):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        p=Path(tmp.name)
        try:
            tmp.write(data)
            os.fchmod(tmp.fileno(),mode)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(p,path)
        finally:
            if p.exists():p.unlink()

def ctl(*args):
    subprocess.run(['systemctl',*args],check=True,timeout=90)

def restart():
    ctl('daemon-reload')
    ctl('restart','nvt-admin.service')
    time.sleep(4)
    ctl('is-active','--quiet','nvt-admin.service')

def run(mode):
    if TARGET.resolve()!=TARGET or TARGET.stat().st_uid or TARGET.stat().st_mode&0o022:
        sys.exit('Unsafe or missing Admin file')
    old=TARGET.read_bytes()
    perms=stat.S_IMODE(TARGET.stat().st_mode)
    undo=mode=='--rollback'
    backup=BACK/'admin.py.orig'
    if undo:
        new=backup.read_bytes()
        if patch(new.decode()).encode()!=old:sys.exit('Admin changed. Refusing to overwrite.')
    else:
        if b'n3menu' not in old or b'ADMIN 2.3.0' not in old:sys.exit('Requires UI3 / NVT 2.3.0')
        new=patch(old.decode()).encode()
        if len(new)>131072:sys.exit('Admin too large')
    ctl('is-active','--quiet','nvt-admin.service')
    if mode=='--check':
        print('NVT STORE CHECK OK')
        return
    if input('Restart nvt-admin only. Type YES: ').strip()!='YES':return
    if TARGET.read_bytes()!=old:sys.exit('Admin changed')
    if not undo:
        write(backup,old,0o600)
        if backup.read_bytes()!=old:sys.exit('Backup error')
        os.sync()
    try:
        write(TARGET,new,perms)
        restart()
    except BaseException:
        write(TARGET,old,perms)
        restart()
        raise
    print('NVT STORE ROLLBACK OK' if undo else 'NVT STORE OK')

if __name__=='__main__':
    if os.geteuid() or sys.argv[1:] not in ([],['--check'],['--rollback']):
        sys.exit('sudo python3 -I fix_store_v21.py [--check|--rollback]')
    os.umask(0o077)
    BACK.mkdir(mode=0o700,exist_ok=True)
    with (BACK/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(sys.argv[1] if len(sys.argv)>1 else '')
