"""NVT 47. Compact MQ Solar and touch editing on UI3."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
release=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard46.py')))
previous=release['previous']
ensure,root,put,digest,bridge,sub=[release[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard47')
mark='nvtRelease47'
CSS=release['CSS']+r"""
.stage46 .battery46 .level47{position:absolute;bottom:0;left:0;height:3px;background:currentColor;pointer-events:none}
#glass46.stage46 button{box-sizing:border-box;margin:0;min-width:0;min-height:0;height:12%;max-height:38px;font-size:11px;width:20%;max-width:124px;padding:0;line-height:1;border-radius:10px;overflow:hidden}
#glass46.stage46 .adjust46{left:auto;right:51%}
#glass46.stage46 .detail46{right:auto;left:51%}
#glass46.stage46 .detail46:only-of-type{left:40%;max-width:none}
.stage46.compact47 .tile46{border-radius:7px;padding:0 1px}
.stage46.compact47 .tile46 small{font-size:.76em}
.stage46.compact47 .tile46 b{font-size:1.17em}
.stage46.tiny47 .tile46 small,.stage46.tiny47 .tile46.ac46 span{display:none}
.stage46.tiny47 .battery46 small:first-of-type{display:block}
.stage46.tiny47 .tile46 span{font-size:.88em}
.editor46,.editor46 .side46{-webkit-overflow-scrolling:touch}
.editor46 .pane46{-webkit-user-select:none;user-select:none}
.editor46 .grip46{width:25px;height:25px}
.editor46 .bar46{position:-webkit-sticky;position:sticky;bottom:0;background:#142b3e;padding:6px 0}
.editor46 .bar46 button{min-height:40px;min-width:90px}
.editor46 .side46 [hidden]{display:none!important}
@media(max-width:650px),(orientation:portrait){
 .editor46 .side46{overflow:visible}
 .editor46 input,.editor46 select{font-size:16px}
}
"""
JS=release['JS']
def patch(old,new):
    global JS
    JS=sub(JS,old,new)

patch("bmsCache&&Date.now()", "bmsCache&&typeof bmsLast==='number'&&Date.now()")
patch("out.battery=", """out.level=v.soc&&num(soc)&&soc>=0&&soc<=100?soc:null;
  out.battery=""")
patch("if(edit){var grip", """if(k==='battery')stage.level=el(n,'i','level47');
   if(edit){var grip""")
patch("var out=read46(v),z=v.tiles.house,W=stage.clientWidth,H=stage.clientHeight;", """var W=stage.clientWidth,H=stage.clientHeight,z=v.tiles.house;
  if(!H)return;
  var out=drag&&stage===preview&&stage.sample47||read46(v);
  stage.sample47=out;
  stage.level.style.width=(out.level===null?0:out.level)+'%';
  var compact=W<460||H<280,tiny=W<320||H<185;
  stage.classList.toggle('compact47',compact);
  stage.classList.toggle('tiny47',tiny);
  if(stage===main){
   var short=W<460,icon=W<260||H<150;
   text(detail47,icon?'ⓘ':short?'Chi tiết':'Chi tiết ›');
   if(adjust47)text(adjust47,icon?'✎':short?'Chỉnh':'Chỉnh sơ đồ');
  }""")
patch("Math.max(7,f)", "Math.max(7,Math.min(t[4],tiny?7:compact?9:10),f)")
patch("var detail=btn(main", "var detail=detail47=btn(main")
patch("detail.className='detail46';","detail.className='detail46';detail.setAttribute('aria-label','Chi tiết MQ Solar');")
patch("var b=btn(main,'☷'", "var b=adjust47=btn(main,'☷'")
patch("function refresh(){if(!document.hidden){paint(main,live);if(editor)paint(preview,draft)}}", """var detail47,adjust47,frame47;
 function refresh(){
  if(document.hidden)return;
  if(editor){if(!drag)paint(preview,draft)}else paint(main,live)
 }
 function queue47(){
  if(!frame47)frame47=requestAnimationFrame(function(){frame47=0;refresh()})
 }""")
patch("t[i]=i<6?Math.round(x):x;choose(selected)", """t[i]=i<6?Math.round(x):x;
  if(!drag)choose(selected)""")
patch("function move(e){", """function finish47(){if(drag){drag=null;choose(selected)}}
  function move(e){""")
patch("update(i,drag.t[i]+100*(p.clientX-drag.x)/preview.clientWidth);update(i+1,drag.t[i+1]+100*(p.clientY-drag.y)/preview.clientHeight)", """var d=drag;
   d.dx=p.clientX-d.x;d.dy=p.clientY-d.y;
   function apply(){
    if(d!==drag)return;
    d.pending=false;
    update(i,d.t[i]+100*d.dx/preview.clientWidth);
    update(i+1,d.t[i+1]+100*d.dy/preview.clientHeight);
    choose(selected)
   }
   if(!d.pending){d.pending=true;d.flush=apply;requestAnimationFrame(apply)}""")
patch("if(drag){drag=null;choose(selected)}","if(drag){if(drag.pending)drag.flush();drag=null;queue47()}")
patch("editor.onmouseleave=function(){drag=null}", "editor.onmouseleave=finish47")
patch("preview.ontouchcancel=function(){drag=null}", "preview.ontouchcancel=finish47")
patch("window.addEventListener('resize',refresh)", """window.addEventListener('resize',queue47);
  document.addEventListener('visibilitychange',queue47);
  if(window.ResizeObserver)new window.ResizeObserver(queue47).observe(main)""")

def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease46' not in raw:raw=release['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        s=sub(s,repr(release['JS']),repr(JS))
        s=sub(s,repr(release['CSS']),repr(CSS))
    s+='\n# nvtRelease47\n'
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 47 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard47 before proceeding')
        if op=='check':return print('NVT 47 compatible')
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
    print('Restored' if undo else 'NVT 47 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
