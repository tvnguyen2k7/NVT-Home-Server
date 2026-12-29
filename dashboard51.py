"""NVT 51. Per-profile doorbell camera duration in Studio and Dashboard."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
release=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard50.py')))
previous=release['previous']
ensure,root,put,digest,bridge,sub=[release[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard51')
mark='nvtRelease51'
SHELL51=r"""<script>
(function(){
 var doc=document,frame=doc.getElementById('preview'),tabs=doc.getElementById('tabs');
 function tidy(){
  Array.prototype.forEach.call(doc.querySelectorAll('button'),function(b){
   var t=b.textContent.replace(/\s+/g,' ').trim();
   if(b.id==='import'||/^(Nhập cổng Cloudflare|Xem bản Cloudflare|Nhập tab từ 8080)$/i.test(t)){
    b.hidden=true;b.style.setProperty('display','none','important')
   }
  })
 }
 tidy();
 var header=doc.querySelector('header');
 if(header)new MutationObserver(tidy).observe(header,{childList:true,subtree:true,characterData:true});
 if(!frame||!tabs||doc.getElementById('bellStudio51'))return;
 var b=doc.createElement('button');b.type='button';b.id='bellStudio51';b.textContent='Camera chuông cửa';
 tabs.parentNode.insertBefore(b,tabs.nextSibling);
 b.onclick=function(){
  var note=doc.getElementById('note');
  try{
   var w=frame.contentWindow;
   if(w&&typeof w.openBell51==='function'){w.openBell51();return}
  }catch(ignore){}
  if(note)note.textContent='Chờ Dashboard tải xong rồi thử lại.'
 }
})();
</script>"""
CSS51="""
#bell51{max-width:400px;margin:0 auto;color:#eef8ff}
#bell51 h2{font-size:20px;margin:0 0 14px}
#bell51 label,#bell51 small{display:block;margin:10px 0}
#bell51 input{width:100%;font-size:20px;padding:10px;border:1px solid #52829d;border-radius:10px;background:#0c2133;color:white;box-sizing:border-box}
#bell51 button{min-height:44px;min-width:54px;padding:8px 12px;margin:4px 4px 4px 0;font-size:16px}
#bell51 #saveBell51{background:#72e7c6;color:#092b30;font-weight:bold}
#bell51 #errorBell51{color:#ffbf87}
#menu39{max-height:76vh;overflow:auto;-webkit-overflow-scrolling:touch}
"""
JS51=r"""
;(function(){
 function valid(v){return typeof v==='number'&&v>=5&&v<=600&&Math.floor(v)===v}
 function mayEdit(){return person22.edit&&(person22.camera||person22.studio51)}
 function initial(){
  var value=Number((person22.saved.settings||{}).timeout);
  if(valid(value))cfg.timeout=value
 }
 window.openBell51=function(){
  if(!mayEdit())return;
  if(person22.pin39&&(typeof grant39==='undefined'||!grant39)){
   if(window.solarUnlock46)window.solarUnlock46();return
  }
  if(work21||editing||pop){msg('Lưu hoặc đóng phần đang chỉnh trước.');return}
  modal('bell51','<div id="bell51"><h2>Camera chuông cửa</h2>'+
   '<label for="timeBell51">Thời gian hiện camera khi có chuông (giây)</label>'+
   '<input type="number" inputmode="numeric" min="5" max="600" step="1" id="timeBell51">'+
   '<div id="quickBell51"></div><small>Từ 5 đến 600 giây. Chỉ áp dụng khi có chuông, không tự đóng khi xem thủ công.</small>'+
   '<div role="alert" id="errorBell51"></div><button id="cancelBell51">Hủy</button><button id="saveBell51">Lưu</button></div>');
  var input=$('timeBell51'),err=$('errorBell51');
  input.value=valid(+cfg.timeout)?+cfg.timeout:30;
  [10,15,30,60,120].forEach(function(v){
   var b=document.createElement('button');b.type='button';b.textContent=v+' s';
   b.onclick=function(){input.value=v;err.textContent=''};$('quickBell51').appendChild(b)
  });
  $('cancelBell51').onclick=function(){closeBox();if(window.return42)window.return42()};
  $('saveBell51').onclick=function(){
   var v=Number(input.value);
   if(!/^\d+$/.test(input.value)||!valid(v)){err.textContent='Nhập số giây nguyên từ 5 đến 600.';input.focus();return}
   if(!mayEdit()||conflict22){err.textContent='Tải lại Dashboard trước khi lưu.';return}
   cfg.timeout=v;changed22();closeBox();sync22()
  };
  input.onkeydown=function(e){if(e.key==='Enter'){e.preventDefault();$('saveBell51').click()}}
 };
 function add(){
  if(!mayEdit()||person22.studio51)return;
  var anchor=$('move39')||$('layout38')||$('optSwitch35')||$('design21');
  if(!anchor||!anchor.parentNode||anchor.parentNode.querySelector('.bellMenu51'))return;
  var b=document.createElement('button');b.type='button';b.className='bellMenu51';b.textContent='Camera chuông cửa';
  b.onclick=function(){if(pop)closeBox();window.openBell51()};
  anchor.parentNode.insertBefore(b,anchor)
 }
 window.bellMenu51=add;
 function start(){
  initial();
  if(!mayEdit()||person22.studio51)return;
  var box=$('modal');
  if(box)new MutationObserver(add).observe(box,{subtree:true,childList:true});
  document.addEventListener('click',function(){setTimeout(add,0)},true);add()
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else setTimeout(start,0)
})();
"""
def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease50' not in raw:raw=release['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        # The Studio uses a same-origin preview with edit rights but no camera stream.
        anchor="    script=ui_script.replace('DATA22',"
        insert="""    if modern:
        info['studio51']=bool(u.get('studio'))
        html=html.replace('</style>',%r+'</style>',1)
        ui_script=ui_script.replace('settings:Object.assign({},prefsData7(cfg),{numbers35:', 'settings:Object.assign({},prefsData7(cfg),{timeout:cfg.timeout,numbers35:',1)
        ui_script=ui_script.replace("  $('move39').onclick=", "  if(window.bellMenu51)window.bellMenu51();  $('move39').onclick=",1)
        ui_script+=%r
"""%(CSS51,JS51)
        s=sub(s,anchor,insert+anchor)
        s=sub(s,"WST['SHELL']","(WST['SHELL'].replace('</html>',%r+'</html>',1))"%SHELL51)
    s+='\n# nvtRelease51\n'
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 51 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard51 before proceeding')
        if op=='check':return print('NVT 51 compatible')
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
    print('Restored' if undo else 'NVT 51 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
