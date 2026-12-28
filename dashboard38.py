"""NVT 38. Respect UI3 edit permissions on LAN and Personal."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
previous=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard37.py')))
ensure,root,put,digest=[previous[k] for k in ('ensure','root','put','digest')]
backup=Path('/root/nvt-dashboard38')
mark='nvtRelease38'
bridge=Path('/usr/local/lib/nvt-personal.py')
def sub(s,old,new):
    ensure(s.count(old)==1,'Unsupported build: '+old[:55])
    return s.replace(old,new,1)

def personal(s):
    s=sub(s,"WRITE={'/login','/logout','/lan/command'}","WRITE={'/login','/logout','/lan/command','/profile'}")
    s=sub(s,'client_max_size=8192','client_max_size=2**20')
    s=sub(s,"or req.query_string):raise web.HTTPForbidden()", """or (path!='/profile' and req.query_string)):raise web.HTTPForbidden()
        profile=post and path=='/profile'
        if profile:
            if (len(req.query)!=2 or req.query.get('ui')!='3' or
                req.query.get('view') not in ('desktop','phone','tablet','wall')):raise web.HTTPForbidden()
        elif post:
            if req.content_length is not None and req.content_length>=8192:raise web.HTTPBadRequest()
            if req.content_length is None and len(await req.read())>=8192:raise web.HTTPBadRequest()""")
    s=sub(s,"params=list(req.query.items()) if not post else None","params=list(req.query.items()) if not post or profile else None")
    s=sub(s,"channel(data) not in u['allowed']", "(not profile and channel(data) not in u['allowed'])")
    s=sub(s,"            except (ValueError,RecursionError):raise web.HTTPBadRequest()", """            except (ValueError,RecursionError):raise web.HTTPBadRequest()
            if profile and (not isinstance(data,dict) or set(data)!={'settings','layout','idle','rev'}):raise web.HTTPBadRequest()""")
    s=sub(s,""" .replace('"edit": true','"edit": false')""".strip(),'')
    s=sub(s,"if post:m.log(session['name'],'Lệnh thiết bị · HTTP '+str(r.status),source)","if post:m.log(session['name'],('Bố cục' if profile else 'Lệnh thiết bị')+' · HTTP '+str(r.status),source)")
    s=sub(s,"if path=='/':return web.Response(text=LOGIN,content_type='text/html')","if path=='/':return web.Response(status=401,text=LOGIN,content_type='text/html',headers={'Cache-Control':'no-store'})")
    return s+'\n# nvtRelease38\n'

def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if name==bridge.name:s=personal(raw.decode())
    else:
        if b'nvtRelease37' not in raw:raw=previous['build'](name,raw)
        s=raw.decode()
        if name=='lan.py':
            condition="if modern and u.get('name')=='@admin' and u.get('uid')=='0'*32 and u.get('edit') is True and not u.get('studio'):"
            ensure(condition+"\n        html=html.replace('</style>','body.edit21 #board .mask21" in s,'Expected UI3 drag handlers')
            s=sub(s,condition,"if modern and u.get('edit') is True and (not u.get('kiosk') or u.get('studio')):")
            anchor="    script=ui_script.replace('DATA22',"
            s=sub(s,anchor,"""    if modern and info['edit'] and not u.get('kiosk') and not u.get('studio'):
        ui_script=ui_script.replace('<button id="navProfile3">','<button id="layout38">Chỉnh bố cục trang này</button><button id="tabs38">Chỉnh tab</button><button id="navProfile3">',1)
        ui_script=ui_script.replace(" $('navClose3').onclick=closeBox;", " $('layout38').onclick=function(){if(person22.edit&&!work21&&!editing){closeBox();start21()}};$('tabs38').onclick=function(){if(person22.edit&&!work21&&!editing){closeBox();editor20()}}; $('navClose3').onclick=closeBox;",1)
"""+anchor)
        s+='\n# nvtRelease38\n'
    compile(s,name,'exec')
    return s.encode()

def restart(ip,installed,paths,active):
    previous['restart'](ip,True if installed else b'nvtRelease37' in (root/'lan.py').read_bytes())
    if active:
        subprocess.run(['systemctl','restart','nvt-cloud.service'],check=True,timeout=90)
        time.sleep(2)
        subprocess.run(['systemctl','is-active','--quiet','nvt-cloud.service'],check=True)
    for p in paths.values():
        ensure((mark.encode() in p.read_bytes())==installed,'Incomplete update')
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 38 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard38 before proceeding')
        if op=='check':return print('NVT 38 compatible')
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
    print('Restored' if undo else 'NVT 38 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
