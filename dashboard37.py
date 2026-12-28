"""NVT Home 37 — landscape iPad Mini UI3, installed through Update Center."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
previous=runpy.run_path(str(Path(__file__).with_name('dashboard36.py').resolve()))
ensure=previous['ensure']
CSS=r"""
@media (width:1024px) and (orientation:landscape) and (min-height:640px){
 html.mini35 body #board#board{height:calc(var(--frame37,680px) - 126px)!important;top:68px!important;box-sizing:border-box}
 html.mini35.wall35 body #board#board{height:calc(var(--frame37,680px) - 82px)!important;top:24px!important}
 html.mini35 body #nav20#nav20,html.mini35 body.edit21 #tools21#tools21{top:calc(var(--frame37,680px) - 55px)!important;bottom:auto!important;height:53px!important;padding:2px 0!important;box-sizing:border-box}
 html.mini35 body #nav20#nav20 button{min-height:44px;padding:8px 18px}
 html.mini35 #board #cards.fit37{grid-template-rows:repeat(2,minmax(0,1fr))!important;grid-auto-rows:minmax(0,1fr)!important;grid-row-gap:6px!important;grid-column-gap:6px!important;align-content:stretch!important;padding:0!important}
 html.mini35 #board #cards.fit37>article{height:100%!important;max-height:100%!important;min-height:0!important;align-self:stretch!important}
 html.mini35 #board article.tight37{box-sizing:border-box!important;display:flex!important;flex-direction:column!important;justify-content:flex-start!important;align-items:stretch!important;padding:5px 6px!important;margin:0!important;min-width:0!important;overflow:auto!important;border-radius:13px!important;font-size:13px!important;line-height:16px!important;grid-gap:0!important}
 html.mini35 #board article.tight37>.info37{position:static!important;flex:0 0 auto!important;min-height:0!important;height:auto!important;max-width:100%;margin:0!important;padding:0!important;line-height:16px!important;font-size:11px!important;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 html.mini35 #board article.tight37>.title37,html.mini35 #board article.tight37>.title37 :not(button){font-size:14px!important;font-weight:700!important;line-height:19px!important;min-width:0!important;white-space:nowrap!important;overflow:hidden;text-overflow:ellipsis;margin:0!important}
 html.mini35 #board article.tight37>.title37 button{min-height:18px!important;height:19px!important;padding:0 5px!important}
 html.mini35 #board article.tight37>.keys37{position:static!important;flex:1 0 46px!important;min-height:46px!important;height:auto!important;margin:3px 0 0!important;padding:0!important;align-items:stretch!important;grid-gap:4px!important}
 html.mini35 #board article.tight37>.grid35.keys37{grid-template-columns:repeat(var(--slots37,3),minmax(0,1fr))!important}
 html.mini35 #board article.tight37 .keys37 button{box-sizing:border-box!important;min-width:0!important;min-height:44px!important;max-height:72px!important;height:100%!important;padding:2px!important;font-size:12px!important;line-height:14px!important;white-space:normal!important;overflow-wrap:break-word!important}
 html.mini35 #board article.tight37 .keys37 button>*{margin:0!important;line-height:14px!important;font-size:12px!important}
 html.mini35 #board article.tight37 .keys37 button.sw35>*:first-child{font-size:17px!important;line-height:20px!important}
 html.mini35 #board article.tight37 .keys37 button svg{height:18px!important;width:18px!important}
 html.mini35.numbers35 #board article.tight37 .multi35:before{top:2px;left:2px;min-width:13px;line-height:13px;font-size:10px}
 html.mini35 #board #summary36:after{width:72%;background-size:115% auto;background-position:40% center}
 html.mini35 #board #summary36 .caption36{padding:9px 10px;border-radius:12px;background:#061524a8}
 html.mini35 #board #summary36 strong{font-size:27px}
 html.mini35 #board #summary36 small{font-size:13px}
 html.mini35 #board #weather{background-color:#0b233b;background-blend-mode:normal,multiply;text-shadow:0 1px 3px #000}
}
@media (width:1024px) and (orientation:landscape) and (min-height:640px) and (max-height:679px){
 html.mini35 body #board#board,html.mini35 body #nav20#nav20,html.mini35 body.edit21 #tools21#tools21{position:fixed!important;left:8px!important;width:1008px!important;margin:0!important}
 html.mini35.wall35 body>header{display:none!important}
}
"""
JS=r"""
;(function(){
 var doc=document,root=doc.documentElement;
 if(!root.classList.contains('mini35'))return;
 var pending=false,last=0;
 function viewport(){
  var h=Math.min(704,innerHeight);
  if(h!==last){last=h;root.style.setProperty('--frame37',h+'px')}
 }
 function all(a,f){Array.prototype.forEach.call(a,f)}
 function format(a){
  var row=null;
  all(a.children,function(n){
   if(n.querySelector('button[data-a],button.sw35')||n.classList.contains('grid35'))row=n
  });
  if(!row){
   var end=a.lastElementChild;
   if(end&&end.querySelector('button')&&end!==a.firstElementChild)row=end
  }
  a.classList.toggle('tight37',!!row);
  if(!row)return;
  var first=true;
  all(a.children,function(n){
   var info=n!==row&&n.tagName!=='BUTTON';
   n.classList.toggle('keys37',n===row);
   n.classList.toggle('info37',info);
   n.classList.toggle('title37',info&&first);
   if(info)first=false
  });
  var count=row.querySelectorAll('button.sw35').length;
  var cols=Math.max(1,Math.min(count,Number(cols35)||4));
  row.style.setProperty('--slots37',String(cols))
 }
 function fit(){
  pending=false;
  var box=doc.getElementById('cards');
  if(!box||innerWidth!==1024||innerHeight>=innerWidth)return;
  var list=[];
  all(box.children,function(n){if(n.tagName==='ARTICLE'&&n.offsetWidth)list.push(n)});
  var two=list.length===4&&list.every(function(a){return a.offsetWidth<=box.clientWidth*.51});
  box.classList.toggle('fit37',two&&box.clientHeight>=222&&box.clientHeight<=375);
  all(list,format);
  all(doc.querySelectorAll('#board .extra21 article'),format)
 }
 function queue(){if(!pending){pending=true;requestAnimationFrame(fit)}}
 function start(){
  var board=doc.getElementById('board');if(!board)return;
  new MutationObserver(function(events){
   for(var i=0;i<events.length;i++){
    var n=events[i].target;
    if(n===board||n.closest&&n.closest('#cards,.extra21')){queue();break}
   }
  }).observe(board,{childList:true,subtree:true});
  queue()
 }
 function again(){
  viewport();queue();
  setTimeout(function(){viewport();if(!work21&&!editing&&!pop&&typeof layout==='function')layout();queue()},350)
 }
 viewport();
 window.addEventListener('resize',again);window.addEventListener('pageshow',again);
 window.addEventListener('orientationchange',again);
 doc.addEventListener('visibilitychange',function(){if(!doc.hidden)again()});
 doc.addEventListener('click',function(e){if(e.target.id==='save35'||e.target.closest&&e.target.closest('#nav20'))queue()});
 if(doc.readyState==='loading')doc.addEventListener('DOMContentLoaded',start);else start()
})();
"""
def build(name,old):
    if b'nvtRelease36' not in old:old=previous['build'](name,old)
    ensure(b'nvtRelease37' not in old,'Already installed')
    if name=='admin.py':
        ensure(b'#hero36' in old,'Requires NVT Admin 36')
        return old+b'\n# nvtRelease37\n'
    s=old.decode()
    anchor="    script=ui_script.replace('DATA22',"
    ensure(s.count(anchor)==1 and 'nvtCanvas35' in s and 'summary36' in s,'Unsupported Dashboard')
    patch="""    if modern:
        # nvtRelease37
        html=html.replace('</style>',%r+'</style>',1)
        ui_script+=%r
"""%(CSS,JS)
    out=s.replace(anchor,patch+anchor)
    compile(out,name,'exec')
    return out.encode()

root=previous['root']
names=previous['names']
put=previous['put']
digest=previous['digest']
backup=Path('/root/nvt-dashboard37')
mark='nvtRelease37'
def restart(ip,installed):
    previous['restart'](ip,b'#hero36' in (root/'admin.py').read_bytes())
    for n in names:
        ensure((mark.encode() in (root/n).read_bytes())==installed,'Incomplete dashboard update')
def main(op):
    ensure(op in ['check','install','rollback'],'check | install | rollback')
    ensure(os.geteuid()==0,'Use sudo')
    lock=open('/root/.nvt-cloud.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    ip=json.loads((root/'nvt.json').read_bytes())['ip']
    old={};mode={}
    for n in names:
        p=root/n
        ensure(p.resolve()==p and p.is_file() and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+n)
        old[n]=p.read_bytes();mode[n]=stat.S_IMODE(p.stat().st_mode)
    undo=op=='rollback'
    if undo:
        hashes=json.loads((backup/'manifest.json').read_bytes())
        new={n:(backup/n).read_bytes() for n in names}
        for n in names:
            ensure([digest(new[n]),digest(old[n])] == hashes[n],'Files changed since install: '+n)
    else:
        if all(mark.encode() in v for v in old.values()):return print('NVT 37 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard36 before proceeding')
        if op=='check':return print('NVT 37 compatible')
        backup.mkdir(mode=0o700)
        for n in names:put(backup/n,old[n])
        put(backup/'manifest.json',json.dumps({n:[digest(old[n]),digest(new[n])] for n in names}).encode())
    try:
        for n in names:put(root/n,new[n],mode[n])
        restart(ip,not undo)
    except BaseException:
        for n in names:put(root/n,old[n],mode[n])
        restart(ip,undo)
        if not undo:backup.rename(backup.with_name(backup.name+'-failed-'+str(time.time_ns())))
        raise
    if undo:backup.rename(backup.with_name(backup.name+'-old-'+str(time.time_ns())))
    print('Restored' if undo else 'NVT 37 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
