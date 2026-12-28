"""NVT 41: use visible iPad height and offer a shared Safari reference height."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
base=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard40.py')))
previous=base['previous']
ensure,root,put,digest,bridge=[base[k] for k in ('ensure','root','put','digest','bridge')]
sub=base['release']['sub']
backup=Path('/root/nvt-dashboard41')
mark='nvtRelease41'
FRAME=r"""
 var wall41=person22.view==='wall';
 function viewport(){
  var actual=innerHeight;
  var ref=wall41&&innerWidth===1024&&actual>=640?pref35.frame41:0;
  var h=ref?Math.min(actual,ref):actual;
  root.style.setProperty('--shift41',(actual-h)+'px');
  if(h!==last){last=h;root.style.setProperty('--frame37',h+'px')}
 }
 window.apply41=function(n){
  pref35.frame41=n;viewport();queue();
  if(typeof layout==='function')layout();
  changed22()
 };
"""
MENU=r"""
  if(innerWidth===1024&&innerHeight>=640&&innerHeight<innerWidth){
   var b=document.createElement('button');
   b.type='button';
   b.textContent=pref35.frame41?'Dùng hết chiều cao':'Giữ kích thước Safari';
   b.onclick=function(){
    var ref=pref35.frame41?0:Math.min(704,innerHeight);
    closeBox();window.apply41(ref)
   };
   $('menu39').insertBefore(b,$('quit39'))
  }
"""
CSS=r"""
@media (width:1024px) and (orientation:landscape) and (min-height:640px){
 html.mini35.wall35 body #board#board{top:calc(24px + var(--shift41,0px))!important}
 html.mini35.wall35 body #nav20#nav20,html.mini35.wall35 body.edit21 #tools21#tools21,html.mini35.wall35 body #hold39{
  top:calc(var(--frame37,680px) + var(--shift41,0px) - 55px)!important;bottom:auto!important
 }
 html.mini35.wall35 body #hold39{margin-top:4px}
 html.mini35.wall35 #board article.tight37 .keys37 button.sw35{
  display:flex!important;flex-direction:column;justify-content:center;align-items:center;
  position:relative;padding:3px 2px!important;line-height:14px!important
 }
 html.mini35.wall35.numbers35 #board article.tight37 .keys37 button.multi35:before{
  left:1px;top:1px;line-height:12px;min-width:12px;font-size:9px
 }
}
"""
def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease40' not in raw:raw=base['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        s=sub(s,"numbers35 cols35'.split()", "numbers35 cols35 frame41'.split()")
        key="or type(prefs.get('numbers35',True))"
        s=sub(s,key,"or type(prefs.get('frame41',0)) is not int or (prefs.get('frame41',0)!=0 and not 640<=prefs['frame41']<=704)\n                    "+key)
        s=sub(s,'numbers35:numbers35,cols35:cols35}', 'numbers35:numbers35,cols35:cols35,frame41:pref35.frame41||0}')
        start=s.index(' function viewport(){\\n  var h=Math.min(704,innerHeight);')
        end=s.index(' function all(a,f)',start)
        s=s[:start]+FRAME.replace('\n',r'\n')+s[end:]
        anchor="    script=ui_script.replace('DATA22',"
        s=sub(s,anchor,"""    if modern and view=='wall':
        html=html.replace('</style>',%r+'</style>',1)
        if u.get('kiosk') and not u.get('studio'):
            ui_script=ui_script.replace("  $('move39').onclick=",%r+"  $('move39').onclick=",1)
"""%(CSS,MENU)+anchor)
    s+='\n# nvtRelease41\n'
    compile(s,name,'exec')
    return s.encode()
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 41 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard41 before proceeding')
        if op=='check':return print('NVT 41 compatible')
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
    print('Restored' if undo else 'NVT 41 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
