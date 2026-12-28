"""UI3: compact disclosure controls, roller and gate panels."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
release=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard44.py')))
previous=release['previous']
ensure,root,put,digest,bridge,sub=[release[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard45')
mark='nvtRelease45'
from urllib.parse import quote
JS=r"""
;(function(){
 var pending=false;
 function queue(){if(!pending){pending=true;requestAnimationFrame(draw)}}
 function each(l,f){Array.prototype.forEach.call(l,f)}
 function kind(b){
  var s=b.textContent.trim().toLowerCase();
  if(b.classList.contains('gate45')||/^mở cổng$/.test(s))return 'gate';
  if(/dừng$/.test(s)||/stop$/.test(s))return 'stop';
  if(/đóng$|close$/.test(s))return 'down';
  if(/mở$|open$/.test(s))return 'up';
  return ''
 }
 function draw(){
  pending=false;
  var list=devices();
  each(document.querySelectorAll('#board article[data-i]'),function(a){
   var d=list[+a.getAttribute('data-i')];if(!d)return;
   var head=a.firstElementChild;if(!head)return;
   each(head.querySelectorAll('button'),function(b){
    var t=b.textContent.trim();
    if(!/^[+−–—－＋-]$/.test(t))return;
    var open=t!=='+'&&t!=='＋';
    b.classList.add('fold45');b.setAttribute('aria-expanded',String(open));b.setAttribute('aria-label',open?'Thu gọn':'Mở rộng')
   });
   var bs=a.querySelectorAll('button:not(.fold45):not(.sw35)'),n=bs.length;
   var kinds=Array.prototype.map.call(bs,kind);
   var gateOnly=n===1&&kinds[0]==='gate';
   var roller=n===3&&['up','stop','down'].every(function(k){return kinds.indexOf(k)>=0});
   var row=n&&bs[0].parentNode;
   var ok=!!((gateOnly||roller)&&row!==head&&!row.hidden&&row.style.display!=="none"&&row.parentNode===a&&row.children.length===n&&Array.prototype.every.call(bs,function(b){return b.parentNode===row}));
   a.classList.toggle('motor45',ok);
   if(a.parentNode.classList.contains('extra21'))a.parentNode.classList.toggle('shell45',ok);
   if(!ok)return;
   a.classList.toggle('entry45',gateOnly);a.classList.toggle('lost45',!ready(d));
   each(a.children,function(k){k.classList.toggle('row45',k===row)});
   var w=row.clientWidth,h=row.clientHeight;
   var f=Math.max(10,Math.min(16,Math.floor(h/5),Math.floor(w/n/4)));
   var size=Math.max(15,Math.floor(Math.min(w/n-7,h-f-8,gateOnly?78:68)));
   row.style.setProperty('--diam45',size+'px');row.style.setProperty('--font45',f+'px');
   each(bs,function(b,i){
    var label={gate:'Mở cổng',stop:'Dừng',up:'Mở',down:'Đóng'}[kinds[i]];
    b.setAttribute('data-icon45',kinds[i]);b.setAttribute('aria-label',label);
    b.setAttribute('data-caption45',label)
   })
  })
 }
 function start(){
  var board=$('board');if(!board)return;
  new MutationObserver(queue).observe(board,{childList:true,subtree:true});
  ['resize','pageshow','mouseup','touchend'].forEach(function(k){window.addEventListener(k,queue)});
  setInterval(function(){if(!document.hidden&&work21)queue()},300);
  queue()
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else setTimeout(start,0)
})();
"""
CSS=r"""
html body #board#board article>:first-child button.fold45{display:flex!important;align-items:center!important;justify-content:center!important;flex:0 0 32px!important;width:32px!important;min-width:32px!important;height:24px!important;min-height:24px!important;padding:0!important;margin:0 0 0 auto!important;border:none!important;border-radius:0!important;background:none!important;font-size:0!important;box-shadow:none!important}
#board#board button.fold45:before{content:'';width:20px;height:20px;border-radius:50%;background:#ebf6ff20 center/60% no-repeat;box-shadow:inset 0 0 0 1px #bcdef744}
#board#board button.fold45[aria-expanded=false]:before{transform:rotate(180deg)}
#board#board .shell45{padding:0!important}
#board#board .extra21>article.motor45{width:100%!important;height:100%!important;min-height:0!important;flex:none!important}
#board#board article.motor45:not(.omit43){display:flex!important;box-sizing:border-box!important;flex-direction:column!important;align-items:stretch!important;padding:4px!important;overflow:hidden!important;background:linear-gradient(130deg,#102a42,#071629)!important;border:1px solid #426079!important}
#board#board article.motor45>:not(:first-child):not(.row45){display:none!important}
#board#board article.motor45>:first-child{display:flex!important;justify-content:flex-start!important;align-items:center!important;height:21px!important;flex:0 0 21px!important;min-height:0!important;overflow:hidden!important;margin:0!important;padding:0 4px!important;white-space:nowrap!important;font-size:14px!important}
#board#board article.motor45>:first-child:after{content:'';width:18px;height:18px;background:center/contain no-repeat;margin-left:auto}
#board#board article.motor45.lost45{filter:grayscale(1)}
#board#board article.motor45>.row45{display:flex!important;position:static!important;flex:1 1 auto!important;justify-content:center!important;align-items:center!important;min-height:0!important;padding:0!important;margin:0!important;gap:0!important;width:100%!important;height:auto!important}
#board#board #cards:not(.fit37) article.motor45>.row45{min-height:64px!important}
#board#board article.motor45 .row45>button{box-sizing:border-box!important;display:flex!important;flex-direction:column!important;align-items:center!important;justify-content:center!important;flex:1 1 0!important;width:auto!important;min-width:0!important;max-height:none!important;height:100%!important;min-height:0!important;margin:0!important;padding:0!important;font-size:0!important;line-height:0!important;border:none!important;background:none!important;box-shadow:none!important;color:white!important}
#board#board article.motor45 .row45>button>*{display:none!important}
#board#board article.motor45 .row45>button:before{content:''!important;display:block;position:static!important;flex:none;width:var(--diam45);height:var(--diam45);border-radius:50%;box-sizing:border-box;background:center/55% no-repeat;border:1.5px solid}
#board#board article.motor45 .row45>button:after{content:attr(data-caption45)!important;font-size:var(--font45)!important;line-height:calc(var(--font45) + 2px)!important;margin-top:3px;white-space:nowrap}
#board#board article.motor45 .row45>button:active:before{transform:scale(.92);filter:brightness(1.4)}
#board#board article.motor45.lost45 .row45>button{opacity:.48!important}
#board#board article.entry45>.row45{width:60%!important;align-self:flex-start}
"""
def svg(body,box='0 0 32 32'):
    return 'url("data:image/svg+xml,'+quote('<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+box+'">'+body+'</svg>')+'")'
def icon(path,color):
    return svg('<path fill="none" stroke="'+color+'" stroke-linecap="round" stroke-linejoin="round" stroke-width="2.7" d="'+path+'"/>')
for k,path,col,bg in [('up','M6 21L16 11 26 21','#63efc8','#073c3e'),('stop','M9 9H23V23H9Z','#ff807c','#412336'),('down','M6 11L16 21 26 11','#6cc9ff','#123550'),('gate','M2 5V28M30 5V28M3 7L14 11V24L3 27M29 7L18 11V24L29 27M8 10V24M24 10V24','#64efc7','#073c3e')]:
    img=icon(path,col) if k!='stop' else svg('<rect x="8" y="8" width="16" height="16" rx="2" fill="#ff807c"/>')
    CSS+='#board#board article.motor45 .row45>button[data-icon45="'+k+'"]:before{border-color:'+col+';background-color:'+bg+';background-image:'+img+'}'
CSS+='#board#board button.fold45:before{background-image:'+icon('M5 21L16 10 27 21','white')+'}'
CSS+='#board#board article.motor45:not(.entry45)>:first-child:after{background-image:'+icon('M3 28V4H29V28M4 10H28M4 16H28M4 22H28','#91adc2')+'}'
CSS+='#board#board article.motor45.lost45>:first-child:after{background-image:'+icon('M3 10Q16 0 29 10M7 15Q16 8 25 15M11 20Q16 16 21 20M15 25H17M3 3L29 29','white')+'}'
scene='<defs><radialGradient id="light"><stop stop-color="#ffc674" stop-opacity=".7"/><stop offset="1" stop-color="#ffc674" stop-opacity="0"/></radialGradient></defs><path fill="#102a38" d="M90 84L200 70V110H45Z"/><path fill="#091423" d="M104 85V39L194 21V73Z"/>'
for x in range(109,192,5):
    scene+='<path stroke="#344352" d="M%d %dv43"/>'%(x,62-x//5)
for x,y in [(103,37),(187,21)]:
    scene+='<g transform="translate(%d %d)"><rect width="13" height="52" fill="#384353"/><ellipse cx="6" cy="16" rx="24" ry="34" fill="url(#light)"/><rect x="3" y="7" width="7" height="10" rx="1" fill="#ffe3a9"/><ellipse cx="0" cy="55" rx="30" ry="5" fill="url(#light)"/></g>'%(x,y)
CSS+='#board#board article.motor45.entry45:not(.omit43){background:linear-gradient(90deg,#091c30 15%,transparent 85%),'+svg(scene,'0 0 200 110')+' right center/cover no-repeat,#0e2438!important}'
def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease44' not in raw:raw=release['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        anchor="    script=ui_script.replace('DATA22',"
        patch="""    if modern:
        html=html.replace('</style>',%r+'</style>',1)
        html=html.replace('function btn(v,label,cl,disabled){',"function btn(v,label,cl,disabled){if(gate(d,c))cl=(cl||'')+' gate45';",1)
        ui_script+=%r
"""%(CSS,JS)
        s=sub(s,anchor,patch+anchor)
    s+='\n# nvtRelease45\n'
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 45 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard45 before proceeding')
        if op=='check':return print('NVT 45 compatible')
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
    print('Restored' if undo else 'NVT 45 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
