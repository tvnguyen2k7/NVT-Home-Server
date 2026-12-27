"""NVT UI3 Dashboard 35. Install on TX3 with sudo python3 -I dashboard35.py install."""
import fcntl,json,os,runpy,stat,subprocess,sys,time
from pathlib import Path
lib=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard_views.py')))
put,probe,ensure,root=[lib[k] for k in ('put','probe','ensure','ROOT')]
target=root/'lan.py'
backup=Path('/root/nvt-dashboard35.bak')
MARK='nvtCanvas35'
CSS=r"""
html.nvtCanvas35 body{background:radial-gradient(ellipse at 15% 0,#12364a,#081421 70%);color:#f0f7ff}
html.nvtCanvas35 #board>section:not(.style21),html.nvtCanvas35 #board article,html.nvtCanvas35 #modal .box:not(.cameraBox){
 background-color:#11253a;border:1px solid #2c485f;border-radius:16px;box-shadow:0 4px 14px #02091533}
html.nvtCanvas35 #nav20 button{border-radius:15px;border:1px solid #395268}
html.nvtCanvas35 #nav20 button[aria-pressed=true],#switch35 .good{background:#61ebcc;color:#052a27}
#board article{counter-reset:sw35}
#board article .sw35{counter-increment:sw35;position:relative;min-width:0;box-sizing:border-box;border-radius:12px;overflow-wrap:anywhere}
#board article .lit35{background:linear-gradient(145deg,#865716,#513719);border-color:#ffbc47;color:#fff6da}
#board article .grid35{display:grid!important;grid-template-columns:repeat(var(--cols35),minmax(0,1fr))!important;grid-auto-flow:row;grid-auto-rows:1fr;grid-gap:5px}
#board article .grid35>.sw35{width:100%!important;margin:0!important;grid-column:auto!important;grid-row:auto!important;order:0!important}
html.numbers35 #board article .multi35{padding-top:21px!important}
html.numbers35 #board article .multi35:before{content:counter(sw35);position:absolute;top:2px;left:3px;line-height:17px;min-width:17px;font-size:11px;font-weight:bold;background:#c2d7e7;color:#102438;border-radius:10px;pointer-events:none}
html.numbers35 #board article .lit35.multi35:before{background:#ffcd62}
#switch35{max-width:430px;margin:auto}
#switch35 label{display:flex;align-items:center;justify-content:space-between;background:#193149;padding:14px;margin:10px 0;border-radius:13px}
#switch35 input{width:24px;height:24px}
#switch35 button,#switch35 select{padding:12px;border-radius:12px;font-size:16px}
@media (width:1024px) and (min-height:680px) and (orientation:landscape){
 html.mini35 body{-webkit-text-size-adjust:100%}
 html.mini35 body #board#board{position:fixed!important;left:8px!important;width:1008px!important;top:68px!important;height:548px!important;bottom:auto!important;margin:0!important}
 html.mini35.wall35 body #board#board{top:24px!important;height:592px!important}
 html.mini35.wall35 body>header{display:none!important}
 html.mini35 body>header{position:fixed!important;left:0;right:0;top:20px!important;height:46px!important}
 html.mini35 body #nav20#nav20,html.mini35 body.edit21 #tools21#tools21{position:fixed!important;top:620px!important;bottom:auto!important;height:56px!important;left:8px!important;right:8px!important;margin:0!important}
}
"""
JS=r"""
var pref35=person22.saved.settings||{},numbers35=pref35.numbers35!==false,cols35=Number(pref35.cols35)||4;
(function(){
 var root=document.documentElement,view=person22.view;
 root.classList.add('nvtCanvas35');
 root.classList.toggle('mini35',view==='tablet'||view==='wall');
 root.classList.toggle('wall35',view==='wall');
 function decorate(a){
  var buttons=a.querySelectorAll('button.sw35');
  if(!buttons.length)Array.prototype.forEach.call(a.querySelectorAll('.grid35'),function(n){n.classList.remove('grid35')});
  Array.prototype.forEach.call(buttons,function(b){
   b.classList.toggle('multi35',buttons.length>1);
   var row=b.parentNode;
   if(row!==a){
    row.classList.toggle('grid35',buttons.length>1&&row.children.length===buttons.length&&Array.prototype.every.call(row.children,function(n){return n.classList.contains('sw35')}))
   }
  })
 }
 function refresh(){
  root.classList.toggle('numbers35',numbers35);
  root.style.setProperty('--cols35',String(cols35));
  Array.prototype.forEach.call(document.querySelectorAll('#board article'),decorate)
 }
 function mount(){
  var board=$('board');if(!board)return;
  refresh();
  new MutationObserver(function(list){
   var seen=[];
   function visit(a){if(a&&seen.indexOf(a)<0){seen.push(a);decorate(a)}}
   list.forEach(function(m){
    if(m.target.closest)visit(m.target.closest('article'));
    Array.prototype.forEach.call(m.addedNodes,function(n){
     if(n.nodeType!==1)return;
     if(n.tagName==='ARTICLE')visit(n);
     Array.prototype.forEach.call(n.querySelectorAll('article'),visit)
    })
   })
  }).observe(board,{childList:true,subtree:true});
  if(person22.edit&&$('tools21')&&$('add21')){
   var b=document.createElement('button');b.textContent='Ô công tắc';b.onclick=options35;
   $('tools21').insertBefore(b,$('add21'))
  }
 }
 window.options35=function(){
  if(!person22.edit)return;
  modal('switchOptions35','<div id="switch35"><h2>Ô công tắc</h2><label>Hiện số thứ tự<input type="checkbox" id="num35"></label><label>Số cột<select id="col35"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option><option>6</option></select></label><p>Áp dụng cho các tab của màn hình này.</p><button id="cancel35">Hủy</button> <button class="good" id="save35">Lưu cài đặt</button></div>');
  $('num35').checked=numbers35;$('col35').value=String(cols35);
  $('cancel35').onclick=closeBox;
  $('save35').onclick=function(){
   numbers35=$('num35').checked;cols35=Number($('col35').value);
   closeBox();refresh();changed22()
  }
 };
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount);else mount();
})();
"""
PATCH="""
    if modern:
        html=html.replace('</style>',__CSS__+'</style>',1)
        html=html.replace('function btn(v,label,cl,disabled){',"function btn(v,label,cl,disabled){if(c.type==='bool'&&!gate(d,c)&&cfg.roller!==chan(d,c))cl=(cl||'')+' sw35'+(v===false?' lit35':'');")
        html=html.replace('<button id=design21>', '<button id=optSwitch35 type=button>Ô công tắc</button><button id=design21>').replace("$('design21').onclick=start21;", "$('optSwitch35').onclick=window.options35;$('design21').onclick=start21;")
        ui_script=ui_script.replace('settings:prefsData7(cfg)', 'settings:Object.assign({},prefsData7(cfg),{numbers35:numbers35,cols35:cols35})')+__JS__
""".replace('__CSS__',repr(CSS)).replace('__JS__',repr(JS))
def build(raw):
    s=raw.decode()
    anchor="    script=ui_script.replace('DATA22',"
    sizing="w,h,t=WST['dimensions26'](screen26,dims)"
    fields="or not isinstance(prefs.get('title'),str)"
    for key in (anchor,sizing,fields,'settings:prefsData7(cfg)',"mq gate roller'.split()", 'def personal22(', 'function singles21(', 'function btn(v,label,cl,disabled){if(!c.can22'):
        ensure(s.count(key)==1,'Incompatible UI3: '+key)
    ensure(MARK not in s,'Already installed')
    s=s.replace(anchor,PATCH+anchor).replace(sizing,sizing+"\n                if screen26 in ('wall','tablet'):w,h=1024,704")
    s=s.replace("mq gate roller'.split()", "mq gate roller numbers35 cols35'.split()")
    s=s.replace(fields,"or type(prefs.get('numbers35',True)) is not bool or type(prefs.get('cols35',4)) is not int or not 1<=prefs.get('cols35',4)<=6\n                    "+fields)
    compile(s,'lan.py','exec')
    return s.encode()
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
        if MARK.encode() in old:return print('Dashboard 35 already installed')
        new=build(old)
        ensure(not backup.exists(),'Backup exists. Check installation.')
        if op==['check']:return print('Dashboard 35 compatible')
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
    print('Restored' if undo else 'Dashboard 35 OK')
if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
