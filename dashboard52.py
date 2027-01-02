"""NVT Home V52 – EVN CSKH service, admin configuration, dashboard widget."""
import runpy, sys, subprocess, os, stat, fcntl, json, time
from pathlib import Path

HERE=Path(__file__).resolve().parent
release=runpy.run_path(str(HERE/'dashboard51.py'))
previous=release['previous']
ensure,root,put,digest,bridge,sub=[release[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard52')
data_dir=Path('/var/lib/nvt-evn')
unit=Path('/etc/systemd/system/nvt-evn.service')
mark='nvtRelease52'
EVN_ASSETS=('nvt_evn52.py','nvt-evn.service','EVN-LICENSE.txt','evn_dashboard.js','evn_dashboard.css','evn_admin.html','evn_admin.js')

def asset(n):return (HERE/n).read_text(encoding='utf-8')

def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease51' not in raw:raw=release['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        s=sub(s,"'device','note','channel42')","'device','note','channel42','evn52')")
        anchor="        req['member22']=u\n        response=await handler(req)"
        s=sub(s,anchor,"""        if path=='/lan/solar' and not post and req.query.get('evn52')=='1':
            if not (WST['ticket'](database22(),SESSION.parent,studio) if studio else member22(token,database22(),host)):
                raise web.HTTPUnauthorized()
            import nvt_evn52
            return result(**nvt_evn52.viewer(u['name']))
"""+anchor)
        # Add after all UI3 transformations, retaining the old layout.
        anchor="    return result\n"
        s=sub(s,anchor,"""    if modern:
        result=result.replace('</style>',%r+'</style>',1)
        result=result.replace("var names21={","var names21={evn52:'Điện EVN',",1)
        result=result.replace("function update21(){","function update21(){if(window.updateEVN52)window.updateEVN52();",1)
        result=result.replace("</body>",%r+"</body>",1) if "</body>" in result else result+%r
"""%(asset('evn_dashboard.css'),'<script>'+asset('evn_dashboard.js')+'</script>','<script>'+asset('evn_dashboard.js')+'</script>')+anchor)
    elif name=='admin.py':
        anchor="                if action=='account':"
        s=sub(s,anchor,"""                if action=='evn52':
                    import nvt_evn52
                    try:
                        return reply(evn52=await asyncio.to_thread(nvt_evn52.admin,d))
                    except ValueError as err:
                        return reply(400,error=str(err))
"""+anchor)
        # Existing admin Gateway & Solar page, no extra top-level section or menu reordering.
        anchor='<button id="savecfg">Kiểm tra và lưu</button>'
        import json as _json
        # HTML is a triple-quoted Python literal; escape literal backslashes, not quotes.
        html=asset('evn_admin.html').replace('\\','\\\\')
        s=sub(s,anchor,anchor+html)
        anchor=" if(action==='account'){"
        s=sub(s,anchor," if(action==='evn52'){evn52show(d.evn52,extra.op);el('note').textContent='Điện EVN · '+el('evn52note').textContent;return}\n"+anchor)
        anchor="el('enter').onclick"
        js=asset('evn_admin.js').replace('\\','\\\\')
        s=sub(s,anchor,js+'\n'+anchor)
        # Password field must be cleared, even after failed request or logout.
        s=sub(s,"finally{busy=false;if(action==='account')","finally{busy=false;if(action==='evn52')el('evn52pw').value='';if(action==='account')")
        # original logout function only; HTML3 uses the same function.
        s=sub(s,"function logout(){el('studioLink')","function logout(){el('evn52pw').value='';el('evn52user').value='';el('evn52cust').value='';el('evn52share').value='';el('evn52summary').textContent='';el('evn52customers').textContent='';el('evn52note').textContent='Bấm Trạng thái để kiểm tra.';el('studioLink')")
    s+='\n# '+mark+'\n'
    compile(s,name,'exec')
    return s.encode()

def ctl(*args):
    subprocess.run(['systemctl',*args],check=True,timeout=45)
def assets():
    return {root/'nvt_evn52.py':(HERE/'nvt_evn52.py').read_bytes(),unit:(HERE/'nvt-evn.service').read_bytes(),root/'EVN-LICENSE.txt':(HERE/'EVN-LICENSE.txt').read_bytes()}

def owned(p):
    return p.resolve()==p and p.is_file() and p.stat().st_uid==0 and not p.stat().st_mode&0o022

def install_extra(extra):
    data_dir.mkdir(mode=0o700,parents=True,exist_ok=True)
    ensure(data_dir.resolve()==data_dir and data_dir.stat().st_uid==0 and stat.S_IMODE(data_dir.stat().st_mode)==0o700,'Check private /var/lib/nvt-evn')
    for p,b in extra.items():put(p,b,0o644)
    ctl('daemon-reload')
    ctl('enable','--now','nvt-evn.service')
    ctl('is-active','--quiet','nvt-evn.service')

def remove_extra(extra):
    # Stop before removing the module; leave DB and private credentials on TX3 for re-install.
    if unit.exists():
        ctl('disable','--now','nvt-evn.service')
    for p in extra:p.unlink(missing_ok=True)
    ctl('daemon-reload')

def restart(ip,installed,paths,active):
    previous['previous']['restart'](ip,b'#hero36' in (root/'admin.py').read_bytes())
    if active:
        ctl('restart','nvt-cloud.service')
        ctl('is-active','--quiet','nvt-cloud.service')
    for p in paths.values():
        ensure((mark.encode() in p.read_bytes())==installed,'Incomplete update: '+p.name)

def main(op):
    ensure(op in ('check','install','rollback'),'check | install | rollback')
    ensure(os.geteuid()==0,'Use sudo')
    lock=open('/root/.nvt-cloud.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    ip=json.loads((root/'nvt.json').read_bytes())['ip']
    paths={n:root/n for n in previous['names']}
    if bridge.exists():paths[bridge.name]=bridge
    names=list(paths)
    active=bridge.name in paths and subprocess.run(['systemctl','is-active','--quiet','nvt-cloud.service'],timeout=10).returncode==0
    old={};mode={}
    for n,p in paths.items():
        ensure(owned(p),'Check '+str(p));old[n]=p.read_bytes();mode[n]=stat.S_IMODE(p.stat().st_mode)
    extra=assets()
    for n in EVN_ASSETS:ensure((HERE/n).is_file(),'Missing '+n)
    compile(extra[root/'nvt_evn52.py'],'nvt_evn52.py','exec')
    undo=op=='rollback'
    if undo:
        manifest=json.loads((backup/'manifest.json').read_bytes())
        hashes=manifest['source']
        ensure(set(hashes)==set(names),'Components changed since installation')
        new={n:(backup/n).read_bytes() for n in names}
        for n in names:
            ensure([digest(new[n]),digest(old[n])]==hashes[n],'Files changed since install: '+n)
        for p,b in extra.items():ensure(owned(p) and digest(p.read_bytes())==manifest['extra'][str(p)],'EVN files changed since installation')
    else:
        if all(mark.encode() in v for v in old.values()):
            ensure(all(owned(p) and p.read_bytes()==b for p,b in extra.items()),'EVN installation is incomplete')
            ctl('is-active','--quiet','nvt-evn.service')
            return print('NVT 52 already installed')
        ensure(not any(mark.encode() in v for v in old.values()),'Mixed NVT 52 source')
        ensure(not any(p.exists() or p.is_symlink() for p in extra),'Existing EVN files: inspect before updating')
        if data_dir.exists():ensure(data_dir.resolve()==data_dir and data_dir.stat().st_uid==0 and stat.S_IMODE(data_dir.stat().st_mode)==0o700,'Check private EVN directory')
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard52 before proceeding')
        new={n:build(n,old[n]) for n in names}
        if op=='check':return print('NVT 52 compatible')
        backup.mkdir(mode=0o700)
        for n in names:put(backup/n,old[n])
        put(backup/'manifest.json',json.dumps(dict(source={n:[digest(old[n]),digest(new[n])] for n in names},extra={str(p):digest(b) for p,b in extra.items()})).encode())
    try:
        if not undo:install_extra(extra)
        for n in names:put(paths[n],new[n],mode[n])
        restart(ip,not undo,paths,active)
        if undo:remove_extra(extra)
    except BaseException:
        for n in names:put(paths[n],old[n],mode[n])
        if undo:install_extra(extra)
        else:remove_extra(extra)
        restart(ip,undo,paths,active)
        if not undo:backup.rename(backup.with_name(backup.name+'-failed-'+str(time.time_ns())))
        raise
    if undo:backup.rename(backup.with_name(backup.name+'-old-'+str(time.time_ns())))
    print('Restored (EVN history retained)' if undo else 'NVT 52 OK · EVN ready')

if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
