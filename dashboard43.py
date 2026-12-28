"""UI3: remove legacy tiles and retain intentionally empty dashboards."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
release=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard42.py')))
previous=release['previous']
ensure,root,put,digest,bridge,sub=[release[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard43')
mark='nvtRelease43'
JS=r"""
function label43(t){
 if(t.kind==='channel42'){var m=channels42()[t.ref];return t.text||(m&&m.title)||'Công tắc riêng'}
 if(t.kind==='device'){
  var d=devices().filter(function(x){return key(x)===t.ref})[0];
  return cfg.names[t.ref]||(d&&d.name)||'Thiết bị'
 }
 return t.text||names21[t.kind]||t.kind
}
function omit43(t){
 if(!t||!t.ref||t.ref.slice(0,3)!=='43:')return [];
 try{var a=JSON.parse(t.ref.slice(3));return Array.isArray(a)?a.filter(function(k){return typeof k==='string'}):[]}catch(e){return []}
}
function filter43(list,g){
 var group=g&&g.filter(function(t){return t.kind==='cards'})[0],skip=omit43(group);
 Array.prototype.forEach.call($('cards').querySelectorAll('article[data-i]'),function(a){
  var d=list[Number(a.getAttribute('data-i'))];
  a.classList.toggle('omit43',!!d&&skip.indexOf(key(d))!==-1)
 })
}
function remove43(i){
 if(!work21||!work21[i]||preview21)return;
 var next=copy21(work21);next.splice(i,1);
 change21(next,Math.max(0,Math.min(i,next.length-1)))
}
function manage43(){
 if(!work21||preview21)return;
 modal('manage43','<div class="row"><h2>Widget trên trang</h2><button id="close43">Quay lại</button></div><p>Chỉ thay đổi trang này. Nhấn Lưu trên thanh chỉnh sửa để hoàn tất.</p><div id="tiles43"></div>');
 $('close43').onclick=closeBox;
 var list=$('tiles43');
 if(!work21.length)make21(list,'p','','Trang trống. Quay lại và chọn ＋ Widget.');
 work21.forEach(function(t,i){
  var row=make21(list,'div','row43','');
  make21(row,'strong','',label43(t));
  make21(row,'button','del43','Xóa ô').onclick=function(){closeBox();remove43(i)};
  if(t.kind!=='cards')return;
  var skip=omit43(t);
  devices().forEach(function(d){
   var k=key(d);if(cfg.hidden[k])return;
   var line=make21(list,'div','row43 sub43','');
   make21(line,'span','',cfg.names[k]||d.name||k);
   var btn=make21(line,'button','','');
   function refresh(){btn.textContent=skip.indexOf(k)<0?'Ẩn khỏi nhóm':'Hiện lại'}
   refresh();
   btn.onclick=function(){
    var a=copy21(work21),v=skip.slice(),j=v.indexOf(k);
    if(j<0)v.push(k);else v.splice(j,1);
    a[i].ref=v.length?'43:'+JSON.stringify(v):'';
    if(a[i].ref.length>8192)return msg('Danh sách quá dài.');
    if(change21(a,i)){skip=v;refresh()}
   }
  })
 })
}
function toolbar43(){
 if(!$('tools21')||!person22.edit)return;
 var p=$('tools21'),b=make21(p,'button','','Danh sách ô');
 b.id='listButton43';b.type='button';b.onclick=manage43;
 p.insertBefore(b,$('add21'));
 p.insertBefore($('remove21'),$('add21'));
 $('remove21').textContent='Xóa ô';
 $('remove21').onclick=function(){remove43(selection21)}
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',toolbar43);else setTimeout(toolbar43,0);
"""
CSS=r"""
html.nvtCanvas35 body #board#board>.gone43,html.nvtCanvas35 body #board #cards>article.omit43{display:none!important}
#tiles43 .row43{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #37506a;padding:7px 0;white-space:normal;overflow-wrap:anywhere}
#tiles43 .sub43{padding-left:18px;color:#bdd8ec}
#tiles43 button,#close43{flex-shrink:0;min-height:44px;padding:8px 12px;border-radius:12px;margin-left:8px}
#tiles43 .del43,#tools21 #remove21{color:#ffacac;background:#482639}
#tools21 button:disabled{opacity:.45}
"""
def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease42' not in raw:raw=release['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        s=sub(s,"not 1<=len(grid)<=18","not (0 if modern else 1)<=len(grid)<=18")
        s=sub(s,"and len(t['ref'])>256","and len(t['ref'])>(8192 if modern and t['kind']=='cards' else 256)")
        anchor="    script=ui_script.replace('DATA22',"
        patch=r'''    if modern:
        html=html.replace('</style>',%r+'</style>',1)
        html=html.replace('g.length>0&&g.length<=18','g.length<=18',1)
        html=html.replace('validQuick23(t.ref):t.ref.length<=256', "validQuick23(t.ref):t.ref.length<=(t.kind==='cards'?8192:256)",1)
        html=html.replace("return gridValid21(list)?list:", "return list.length&&gridValid21(list)?list:",1)
        html=html.replace("function clear21(){","function clear21(){native21.forEach(function(id){$(id).classList.remove('gone43')});",1)
        html=html.replace("function draw21(g){","function draw21(g){native21.forEach(function(id){$(id).classList.toggle('gone43',!g.some(function(t){return t.kind===id}))});",1)
        html=html.replace("function singles21(list){","function singles21(list){filter43(list,activeGrid21());",1)
        html=html.replace("var clone=src.cloneNode(true);","var clone=src.cloneNode(true);clone.classList.remove('omit43');",1)
        html=html.replace(" $('copy21').disabled=", " var empty43=!work21.length;['props21','remove21','copy21','listButton43'].forEach(function(k){if($(k))$(k).disabled=empty43||preview21});if(empty43){$('preview21').disabled=true;return}$('preview21').disabled=false; $('copy21').disabled=preview21||",1)
        html=html.replace("$('remove21').disabled=work21.length===1;", "$('remove21').disabled=preview21;",1)
        ui_script+=%r
'''%(CSS,JS)
        s=sub(s,anchor,patch+anchor)
    s+='\n# nvtRelease43\n'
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 43 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard43 before proceeding')
        if op=='check':return print('NVT 43 compatible')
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
    print('Restored' if undo else 'NVT 43 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
