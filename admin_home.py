import os,sys,runpy,fcntl
from pathlib import Path
lib=runpy.run_path(str(Path(__file__).with_name('dashboard_views.py')))
ensure=lib['ensure']
route="""                if action=='adminHome29':
                    token=secrets.token_urlsafe(32)
                    record=dict(name='@admin',host=expected.rsplit(':',1)[0]+':8446',epoch=secrets.token_hex(16),id=secrets.token_hex(16),label='Admin Dashboard',expires=int(time.time())+1800)
                    path=STATE/('login-'+hashlib.sha256(token.encode()).hexdigest()+'.json')
                    write(path,json.dumps(record).encode())
                    response=reply(ok=True)
                    response.set_cookie('__Host-nvt22',token,secure=True,httponly=True,samesite='Strict',path='/',max_age=1800)
                    return response
"""
member="""        if record['name']=='@admin' and record['host']==host and record['expires']>time.time():
            paths,meta=ezload()
            return ezrights(dict(name='@admin',uid='0'*32,scope='all',edit=True,camera=True,allowed=[],camKeys={k:ezkey(v) for k,v in paths.items()},epoch=record['epoch']))
"""
def build(name,b):
    s=b.decode()
    def sub(a,z):
        nonlocal s
        ensure(s.count(a)==1,'Unexpected version: '+a)
        s=s.replace(a,z)
    if name=='admin.py':
        sub("path.name.startswith('studio-')","path.name.startswith(('studio-','login-'))")
        sub("                if action=='studio':",route+"                if action=='studio':")
        sub("if user and entry['epoch']==user['epoch'] and","if (entry['name']=='@admin' or user and entry['epoch']==user['epoch']) and")
        sub("function leave(){if(busy)return;logout();location.replace(home)}","function leave(){if(password&&!busy)run('adminHome29',{})}")
        sub("if(action==='studio'){","if(action==='adminHome29'&&d.ok){logout();location.replace('https://'+location.hostname+':8446/');return}if(action==='studio'){")
    else:
        k="        u=db['users'][record['name']]"
        sub(k,member+k)
        k="    return result\n\ndef application(nvt"
        sub(k,"""    if u['name']=='nvthiem':
        result=result.replace('&&person22.wall){var ez=', '&&false){var ez=').replace('nav.hidden=(!pages20.length&&!(typeof person22!=="undefined"&&person22.wall))||editing;', 'nav.hidden=!pages20.length||editing;')
"""+k)
        ensure('def ezload()' in s and 'def ezkey(' in s and '&&person22.wall){var ez=' in s,'Requires camera update')
    compile(s,name,'exec')
    ensure(len(s.encode())<131072,'File too large')
    return s.encode()
ROOT=lib["ROOT"]
BACK=Path("/root/nvt-admin-home29")
put=lib["put"]
import stat,json,time
def restart(ip,on):lib["restart"](ip,b"screen26" in (ROOT/"admin.py").read_bytes())
def deploy(mode):
    paths=[ROOT/'lan.py',ROOT/'admin.py']
    for p in paths:ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+str(p))
    old={p:p.read_bytes() for p in paths}
    perm={p:stat.S_IMODE(p.stat().st_mode) for p in paths}
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    undo=mode=='--rollback'
    if undo:
        new={p:(BACK/p.name).read_bytes() for p in paths}
        ensure(all(build(p.name,new[p])==old[p] for p in paths),'Files changed')
    else:
        if all(b'@admin' in x for x in old.values()):return print('Already installed')
        ensure(not BACK.exists() and not any(b'@admin' in x for x in old.values()),'Check existing backup')
        new={p:build(p.name,v) for p,v in old.items()}
    if mode=='--check':return print('Admin Home patch compatible')
    if input(('Rollback' if undo else 'Install')+' and restart nvt and nvt-admin? Type YES: ')!='YES':return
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
