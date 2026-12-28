"""Individual switch widgets and parent-menu navigation for UI3."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
release=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard41.py')))
previous=release['previous']
ensure,root,put,digest,bridge,sub=[release[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard42')
mark='nvtRelease42'
JS=r"""
function channels42(){
 var map=Object.create(null);
 devices().forEach(function(d){
  if(cfg.hidden[key(d)])return;
  d.caps.forEach(function(c,i){
   var ref=chan(d,c);
   if(c.type!=='bool'||gate(d,c)||cfg.roller===ref||cfg.extras8.omit[ref]||!ref||ref.length>256)return;
   var a=cfg.names[key(d)]||d.name,b=cfg.names[ref]||c.name||c.id;
   map[ref]={d:d,c:c,title:a+' · '+b,name:b,number:i+1}
  })
 });
 return map
}
function offers42(offer){
 var map=channels42(),list=$('devices21');
 make21(list,'h3','','Công tắc riêng');
 var keys=Object.keys(map);
 if(!keys.length)make21(list,'p','','Chưa có kênh công tắc. Kiểm tra kết nối thiết bị.');
 keys.forEach(function(k){offer('channel42',map[k].title,k)})
}
function usable42(m){
 return !!(m&&m.c.can22===true&&typeof m.c.value==='boolean'&&ready(m.d)&&state.lanControl&&window.self===window.top&&!work21&&!editing&&!pop&&!(typeof pending5!=='undefined'&&pending5[chan(m.d,m.c)]))
}
function paint42(e,t,map){
 var m=map[t.ref],b=e._key42;
 if(!b||b.parentNode!==e){
  e.textContent='';b=e._key42=make21(e,'button','single42','');b.type='button';
  b.badge=make21(b,'span','badge42','');b.icon=make21(b,'span','power42','⏻');
  b.label42=make21(b,'strong','','');b.status42=make21(b,'small','','');
  b.onclick=function(ev){
   ev.stopPropagation();
   var current=channels42()[t.ref];
   if(!usable42(current)||b.disabled||!document.body.contains(b)||b.last42!==current.c.value)return;
   send(current.d,current.c,!current.c.value)
  }
 }
 var known=m&&ready(m.d)&&typeof m.c.value==='boolean',on=known&&m.c.value;
 var text=t.text||(m&&m.name)||'Công tắc';
 var status=!m?'Không khả dụng':!known?'Ngoại tuyến':(on?'Đang bật':'Đang tắt')+(m.c.can22?'':' · Chỉ xem');
 var signature=JSON.stringify([text,status,m&&m.number,m&&m.title]);
 b.disabled=!usable42(m);b.last42=known?m.c.value:null;
 if(b.sig42===signature)return;
 b.sig42=signature;b.label42.textContent=text;b.status42.textContent=status;
 b.badge.textContent=m?m.number:'';b.classList.toggle('on42',!!on);
 b.setAttribute('aria-pressed',on?'true':'false');b.title=m?m.title:text
}
;(function(){
 var back=null,expires=0;
 window.menuParent42=function(fn){if(back!==fn)expires=Date.now()+900000;back=fn};
 window.forget42=function(){back=null;expires=0;if(typeof grant39!=='undefined'&&!dirty22&&!saving22)grant39=''};
 window.return42=function(){
  var fn=back;
  if(!fn)return;if(Date.now()>=expires){window.forget42();return}
  setTimeout(function(){if(fn===back&&!work21&&!editing&&!pop&&!document.hidden)fn()},50)
 };
 document.addEventListener('click',function(ev){
  var b=ev.target.closest&&ev.target.closest('button');if(!b)return;
  if(b.id==='layout38'||b.id==='tabs38')window.menuParent42(openNavUI3);
  if(b.id==='design21'||b.id==='edit20'||b.id==='optSwitch35')window.menuParent42(settings);
  if(b.id==='navClose3'||b.id==='quit39')window.forget42();
  if(b.id==='done20'||b.id==='undo20'||b.id==='save35'||b.id==='cancel35'||b.id==='save21'||b.id==='cancel21'||b.id==='reset21'||(pop==='tabs20'&&b.textContent.trim()==='Hủy'))window.return42()
 },true)
})();
"""
CSS=r"""
#board button.single42{width:100%;height:100%;border:1px solid #456582;border-radius:inherit;color:#ecf7ff;background:linear-gradient(135deg,#244664,#102437);display:flex;flex-direction:column;align-items:center;justify-content:center;position:relative;padding:4px;overflow:hidden;font-size:var(--font21);line-height:1.1;white-space:normal;touch-action:manipulation}
#board button.single42.on42{background:linear-gradient(145deg,#885c17,#45321e);border-color:#ffc857;color:#fff4d0}
#board .single42 .power42{font-size:1.4em;margin-bottom:3px;color:#90dafa}
#board .single42.on42 .power42{color:#ffda75}
#board .single42 small{font-size:11px;margin-top:3px}
#board .single42 strong{max-width:100%;overflow:hidden;overflow-wrap:break-word}
#board .single42 .badge42{display:none;position:absolute;left:4px;top:4px;padding:2px 5px;background:#ffffff26;border-radius:12px;font-size:12px}
html.numbers35 #board .single42 .badge42{display:block}
#board .single42:disabled{opacity:.8}
"""
def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease41' not in raw:raw=release['build'](name,raw)
    s=raw.decode()
    if name=='lan.py':
        s=sub(s,"'chart','device','note')","'chart','device','note','channel42')\n            or (t['kind']=='channel42' and (not modern or not t['ref']))")
        s=sub(s,"t['kind']=='device' and t['ref']==q['ref']","t['kind'] in ('device','channel42') and t['ref']==q['ref']")
        anchor="    script=ui_script.replace('DATA22',"
        patch=r'''    if modern:
        html=html.replace('</style>',%r+'</style>',1)
        html=html.replace("var names21={","var names21={channel42:'Công tắc riêng',",1)
        html=html.replace("k!=='device'&&k!=='photo'","k!=='device'&&k!=='photo'&&k!=='channel42'",1)
        html=html.replace("t.kind==='device'&&t.ref===q.ref","(t.kind==='device'||t.kind==='channel42')&&t.ref===q.ref",1)
        html=html.replace("||work21[i].kind==='device';","||work21[i].kind==='device'||work21[i].kind==='channel42';",1)
        html=html.replace("var fields=t.kind==='note'?", "var fields=(t.kind==='note'||t.kind==='channel42')?",1)
        html=html.replace("Thiết bị đang hiển thị trong nhóm","Thiết bị và công tắc",1)
        html=html.replace("devices().forEach(function(d,i){if($('cards').querySelector", "offers42(offer);make21($('devices21'),'h3','','Cả thiết bị');devices().forEach(function(d,i){if($('cards').querySelector",1)
        html=html.replace("function update21(){","function update21(){var map42;",1)
        html=html.replace("if(k==='notices')notices23", "if(k==='channel42')paint42(e,t,map42||(map42=channels42()));if(k==='notices')notices23",1)
        html=html.replace("function singles21(list){","function singles21(list){var map42;",1).replace("if(t.kind!=='device')return;", "if(t.kind==='channel42'){var node42=widget21(t,i);if(node42)paint42(node42,t,map42||(map42=channels42()));return}if(t.kind!=='device')return;",1)
        ui_script+=%r
        if u.get('kiosk') and not u.get('studio'):
            ui_script=ui_script.replace('function actions(){','function actions(){window.menuParent42(actions);',1)
            ui_script=ui_script.replace('closeBox();window.apply41(ref)','closeBox();window.apply41(ref);window.return42()',1)
'''%(CSS,JS)
        s=sub(s,anchor,patch+anchor)
    s+='\n# nvtRelease42\n'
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 42 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard42 before proceeding')
        if op=='check':return print('NVT 42 compatible')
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
    print('Restored' if undo else 'NVT 42 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
