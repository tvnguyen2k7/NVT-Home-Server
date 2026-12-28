"""Responsive round switch panels for UI3."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
release=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard43.py')))
previous=release['previous']
ensure,root,put,digest,bridge,sub=[release[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard44')
mark='nvtRelease44'
JS=r"""
;(function(){
 function size44(w,h,n){
  var c=n<=3?n:n===4?2:3,r=Math.ceil(n/c),x=(w-10)/c,y=(h-8)/r;
  var f=Math.max(9,Math.min(16,Math.floor(x/5),Math.floor(y/5)));
  return [c,r,f,Math.max(12,Math.floor(Math.min(94,x-7,y-2*f-6)))]
 }
 var queued=false;
 function queue(){if(!queued){queued=true;requestAnimationFrame(refresh)}}
 function refresh(){
  queued=false;
  if(!document.querySelector('#board article[data-i] button.sw35'))return;
  var list=devices();
  Array.prototype.forEach.call(document.querySelectorAll('#board article[data-i]'),function(a){
   var bs=a.querySelectorAll('button.sw35'),n=bs.length,row=n&&bs[0].parentNode,d=list[+a.getAttribute('data-i')];
   var ok=!!(d&&row&&row.parentNode===a&&row!==a.firstElementChild&&row.children.length===n&&Array.prototype.every.call(bs,function(b){return b.parentNode===row}));
   a.classList.toggle('panel44',ok);
   if(a.parentNode.classList.contains('extra21'))a.parentNode.classList.toggle('wrap44',ok);
   if(!ok)return;
   var offline=!ready(d);
   a.classList.toggle('off44',offline);
   a.classList.toggle('active44',!offline&&!!row.querySelector('.lit35'));
   Array.prototype.forEach.call(a.children,function(el){el.classList.toggle('keys44',el===row)});
   var dims=size44(row.clientWidth,row.clientHeight,n);
   ['--c44','--r44','--f44','--d44'].forEach(function(k,i){
    var v=String(dims[i])+(i>1?'px':'');if(row.style.getPropertyValue(k)!==v)row.style.setProperty(k,v)
   });
   Array.prototype.forEach.call(bs,function(b,i){
    var badge=b.querySelector('.badge44');
    if(!badge){badge=document.createElement('span');badge.className='badge44';badge.setAttribute('aria-hidden','true');b.appendChild(badge)}
    badge.setAttribute('data-number',String(i+1));
    var label=b.textContent.replace(/[⏻⏼]/g,'').trim();
    b.setAttribute('data-label',label);b.setAttribute('aria-label',label);
    if(offline)b.removeAttribute('aria-pressed');else b.setAttribute('aria-pressed',String(b.classList.contains('lit35')))
   })
  })
 }
 function start(){
  var board=$('board');if(!board)return;
  new MutationObserver(queue).observe(board,{childList:true,subtree:true});
  window.addEventListener('resize',queue);window.addEventListener('pageshow',queue);
  document.addEventListener('touchend',queue);document.addEventListener('mouseup',queue);
  if(window.ResizeObserver)new ResizeObserver(queue).observe(board);
  setInterval(function(){if(!document.hidden&&work21)queue()},300);
  queue()
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else setTimeout(start,0)
})();
"""
CSS=r"""
#board#board .wrap44{padding:0!important}
#board#board .extra21>article.panel44{height:100%!important;min-height:0!important;width:100%!important;flex:none!important}
#board#board article.panel44:not(.omit43){display:flex!important;flex-direction:column!important;align-items:stretch!important;justify-content:flex-start!important;box-sizing:border-box!important;padding:4px!important;overflow:hidden!important;border:1px solid #507594!important;box-shadow:inset 0 0 0 500px rgba(7,28,52,.74)!important}
#board#board article.panel44.active44{border-color:#52eac9!important;box-shadow:inset 0 0 0 500px rgba(0,78,77,.62)!important}
#board#board article.panel44.off44{background:#242d39!important;border-color:#657082!important;filter:grayscale(1)}
#board#board article.panel44>:not(:first-child):not(.keys44){display:none!important}
#board#board article.panel44>:first-child{display:flex!important;align-items:center!important;flex:0 0 21px!important;height:21px!important;margin:0!important;padding:0 3px!important;white-space:nowrap!important;overflow:hidden!important;font-size:14px!important}
#board#board article.panel44>:first-child>*{white-space:nowrap!important;overflow:hidden!important;text-overflow:ellipsis!important;min-width:0!important;font-size:14px!important}
#board#board article.panel44.off44>:first-child:after{content:'';margin-left:auto;flex:none;width:18px;height:18px;background:center/contain no-repeat url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='white' stroke-width='2'%3E%3Cpath d='M2 7Q12 -1 22 7M5 11Q12 5 19 11M8 15Q12 12 15 15M11 19h2M2 2L22 22'/%3E%3C/svg%3E")}
#board#board article.panel44>.keys44{display:grid!important;grid-template-columns:repeat(var(--c44,3),minmax(0,1fr))!important;grid-template-rows:repeat(var(--r44,1),minmax(0,1fr))!important;grid-gap:0!important;flex:1 1 0%!important;width:100%!important;min-height:0!important;height:auto!important;margin:0!important;padding:0!important;overflow:visible!important}
#board#board article.panel44 .keys44>button.sw35{display:flex!important;position:relative!important;flex-direction:column!important;align-items:center!important;justify-content:center!important;margin:0!important;padding:0!important;min-height:0!important;min-width:0!important;max-height:none!important;width:100%!important;height:100%!important;font-size:0!important;line-height:0!important;background:none!important;border:none!important;box-shadow:none!important;overflow:visible!important;color:#fff!important}
#board#board article.panel44 button.sw35>*{display:none!important}
#board#board article.panel44 button.sw35:before{content:''!important;position:static!important;flex:none!important;width:var(--d44)!important;height:var(--d44)!important;border-radius:50%!important;background:#315778 url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpath d='M16 3V15M9 7a12 12 0 1 0 14 0' fill='none' stroke='white' stroke-width='3' stroke-linecap='round'/%3E%3C/svg%3E") center/54% no-repeat!important;box-shadow:inset 0 0 0 1px #7394ac!important}
#board#board article.panel44.active44 button.lit35:before{background-color:#51f3cb!important;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Cpath d='M16 3V15M9 7a12 12 0 1 0 14 0' fill='none' stroke='%23052a33' stroke-width='3' stroke-linecap='round'/%3E%3C/svg%3E")!important;box-shadow:0 0 10px #48ffcb77!important}
#board#board article.panel44 button.sw35:after{content:attr(data-label)!important;display:block!important;position:static!important;height:calc(var(--f44)*2 + 2px);line-height:calc(var(--f44) + 1px)!important;font-size:var(--f44)!important;margin-top:3px;width:100%;text-align:center;white-space:normal;overflow-wrap:anywhere;overflow:hidden}
html.numbers35 #board#board article.panel44 button.multi35>.badge44{display:block!important;position:absolute;pointer-events:none;top:calc(50% - var(--d44)/2 - var(--f44) - 3px);left:calc(50% - var(--d44)/2 - 2px);background:white;color:#10283d;border-radius:50%;width:14px;height:14px;text-align:center;font-size:10px!important;line-height:14px!important}
#board#board #cards:not(.fit37) article.panel44>.keys44{min-height:calc(var(--r44,1)*68px)!important}
.badge44:after{content:attr(data-number)}
"""
def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease43' not in raw:raw=release['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        anchor="    script=ui_script.replace('DATA22',"
        s=sub(s,anchor,"    if modern:\n        html=html.replace('</style>',%r+'</style>',1)\n        ui_script+=%r\n"%(CSS,JS)+anchor)
    s+='\n# nvtRelease44\n'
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 44 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard44 before proceeding')
        if op=='check':return print('NVT 44 compatible')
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
    print('Restored' if undo else 'NVT 44 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
