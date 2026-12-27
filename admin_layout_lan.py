"""Repair UI3 drag and resize handling in a verified Admin Dashboard session."""
import ast,fcntl,json,os,runpy,stat,subprocess,sys,time
from pathlib import Path
lib=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard_views.py')))
put,probe,ensure,root=[lib[k] for k in ('put','probe','ensure','ROOT')]
target=root/'lan.py'
backup=Path('/root/nvt-admin-layout34.bak')
MARK='adminDrag34'
JS=r"""
;var adminDrag34=null;
(function(){
 var pointer=!!window.PointerEvent;
 function clamp34(n,min,max){return Math.min(max,Math.max(min,n))}
 function point(e,d){
  if(!e.changedTouches)return e.pointerId===d.id?e:null;
  for(var i=0;i<e.changedTouches.length;i++)if(e.changedTouches[i].identifier===d.id)return e.changedTouches[i];
  return null
 }
 function stop(e){if(e.cancelable)e.preventDefault();e.stopImmediatePropagation()}
 function down(e){
  if(adminDrag34||!work21||preview21||editing||e.isPrimary===false||e.button>0)return;
  var el=e.target,mask=el.closest&&el.closest('.mask21'),board=$('board');
  if(!mask||mask.parentNode!==board||!/^mask21_\d+$/.test(mask.id))return;
  var i=Number(mask.id.slice(7)),t=work21[i],p=e.changedTouches?e.changedTouches[0]:e;
  var box=board.getBoundingClientRect();
  if(!t||!p||!box.width||!box.height)return;
  stop(e);select21(i);drag21=null;
  adminDrag34={id:e.changedTouches?p.identifier:e.pointerId,index:i,resize:!!el.closest('b'),x:p.clientX,y:p.clientY,box:box,grid:work21,mask:mask};
  if(pointer&&mask.setPointerCapture){try{mask.setPointerCapture(e.pointerId)}catch(ignore){}}
 }
 function preview(d,p){
  var b=d.box,i=d.index,orig=d.grid[i],next=copy21(d.grid),t=next[i];
  var dx=Math.round((p.clientX-d.x)*48/b.width),dy=Math.round((p.clientY-d.y)*32/b.height);
  if(d.resize){
   t.w=clamp34(orig.w+dx,6,48-t.x);t.h=clamp34(orig.h+dy,4,32-t.y)
  }else{
   t.x=clamp34(orig.x+dx,0,48-t.w);t.y=clamp34(orig.y+dy,0,32-t.h);
   var x=(p.clientX-b.left)*48/b.width,y=(p.clientY-b.top)*32/b.height;
   if(dx||dy)next.some(function(q,j){
    if(i===j||x<q.x||y<q.y||x>=q.x+q.w||y>=q.y+q.h)return false;
    ['x','y','w','h'].forEach(function(k){t[k]=q[k];q[k]=orig[k]});return true
   })
  }
  d.next=gridValid21(next)?next:null;
  rect21(d.mask,t);d.mask.classList.toggle('bad21',!d.next);
  d.mask.firstChild.textContent=t.w+'×'+t.h+' · '+t.x+', '+t.y
 }
 function move(e){
  var d=adminDrag34;if(!d)return;
  var p=point(e,d);if(!p)return;
  stop(e);preview(d,p)
 }
 function finish(e,cancel){
  var d=adminDrag34;if(!d)return;
  var p=e&&point(e,d);if(e&&!p&&!cancel)return;
  adminDrag34=null;
  if(e)stop(e);
  if(!work21||work21!==d.grid)return;
  if(!cancel&&p)preview(d,p);
  if(!cancel&&d.next&&JSON.stringify(d.next)!==JSON.stringify(work21)){
   change21(d.next,d.index);return
  }
  redraw21();
  if(!cancel&&!d.next)msg('Ô chồng lên widget khác. Hãy thu nhỏ hoặc kéo vào giữa ô khác để đổi chỗ.')
 }
 function cancel(){finish(null,true)}
 function bind(name,fn){document.addEventListener(name,fn,{capture:true,passive:false})}
 if(pointer){
  bind('pointerdown',down);bind('pointermove',move);bind('pointerup',finish);bind('pointercancel',cancel);
  bind('lostpointercapture',function(e){if(adminDrag34&&adminDrag34.id===e.pointerId)cancel()})
 }else{
  bind('mousedown',down);bind('mousemove',move);bind('mouseup',finish);
  bind('touchstart',down);bind('touchmove',move);bind('touchend',finish);bind('touchcancel',cancel)
 }
 window.addEventListener('blur',cancel);
 document.addEventListener('visibilitychange',function(){if(document.hidden)cancel()});
 document.addEventListener('keydown',function(e){if(e.key==='Escape')cancel()})
})();
"""
CSS="""body.edit21 #board .mask21{pointer-events:auto!important;z-index:50!important;touch-action:none!important;user-select:none;-webkit-user-select:none}
body.edit21 #board .mask21.chosen21{z-index:51!important}
body.edit21 #board .mask21 b{pointer-events:auto!important;min-width:32px;min-height:32px;box-sizing:border-box;touch-action:none}
body.edit21:not(.preview21) #board{background-size:2.083333% 3.125%}
body.edit21 #tools21{z-index:52}"""
PATCH="""    if modern and u.get('name')=='@admin' and u.get('uid')=='0'*32 and u.get('edit') is True and not u.get('studio'):
        html=html.replace('</style>',__CSS34__+'</style>',1)
        html=html.replace('function layout(){clear21();','function layout(){if(adminDrag34&&work21)return;clear21();',1)
        ui_script+=__JS34__
""".replace('__JS34__',repr(JS)).replace('__CSS34__',repr(CSS))
def build(raw):
    s=raw.decode()
    anchor="    script=ui_script.replace('DATA22',"
    for key in [anchor,"record['name']=='@admin'","function start21(){","function select21(i){","function change21(next,index){","function layout(){clear21();","function rect21(e,t){","function gridValid21(g){","mask.id='mask21_'+i","function move21(ev){"]:
        ensure(s.count(key)==1,'Không tương thích UI3, thiếu hoặc trùng '+key)
    ensure('b.clientWidth/48,h=b.clientHeight/32' in s and "if modern:" in s,'Cần UI3 lưới 48 x 32')
    ensure(MARK not in s,'Đã có bản sửa')
    result=s.replace(anchor,PATCH+anchor)
    compile(result,'lan.py','exec')
    return result.encode()
def restart(ip):
    subprocess.run(['systemctl','restart','nvt.service'],check=True,timeout=100)
    for _ in range(20):
        time.sleep(1)
        try:
            if probe(ip,8446,'/me')[0]==401 and probe(ip,8446,'/wall-editor')[0]==200 and probe(ip,8446,'/profile?ui=3&view=desktop')[0]==401:return
        except OSError:pass
    raise RuntimeError('Dashboard health check failed')
def main():
    ensure(os.geteuid()==0,'Use sudo')
    op=sys.argv[1:] or ['check']
    ensure(op in (['install'],['check'],['rollback']),'check | install | rollback')
    lock=open('/root/.nvt-cloud.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    ensure(target.resolve()==target and target.stat().st_uid==0 and not target.stat().st_mode&0o022,'Check lan.py')
    old=target.read_bytes()
    mode=stat.S_IMODE(target.stat().st_mode)
    ip=json.loads((root/'nvt.json').read_bytes())['ip']
    undo=op==['rollback']
    if undo:
        new=backup.read_bytes()
        ensure(build(new)==old,'Dashboard đã thay đổi sau khi cài. Dừng để tránh ghi đè.')
    else:
        if MARK.encode() in old:return print('Admin Layout 34 already installed')
        new=build(old)
        ensure(not backup.exists(),'Backup exists. Check installation.')
        if op==['check']:return print('Admin Layout 34 compatible')
        put(backup,old)
    try:
        put(target,new,mode)
        restart(ip)
    except BaseException:
        put(target,old,mode)
        restart(ip)
        if not undo:backup.rename(backup.with_suffix('.failed-'+str(time.time_ns())))
        raise
    if undo:backup.rename(backup.with_suffix('.old-'+str(time.time_ns())))
    print('Restored' if undo else 'Admin Layout 34 OK')
if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
