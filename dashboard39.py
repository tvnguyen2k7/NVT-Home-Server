"""NVT 39: shared wall display editing, independent permission, optional PIN."""
import runpy,sys,subprocess,os,stat,fcntl,json,time
from pathlib import Path
base=runpy.run_path(str(Path(__file__).resolve().with_name('dashboard38.py')))
previous=base['previous']
ensure,root,put,digest,bridge,sub=[base[k] for k in ('ensure','root','put','digest','bridge','sub')]
backup=Path('/root/nvt-dashboard39')
mark='nvtRelease39'
ADMIN="""
            pin=d.get('wallPin39','')
            if d.get('clearPin39') is True:
                if pin:raise ValueError('Chọn đặt hoặc xóa PIN.')
                u.pop('wallHash39',None)
            if pin:
                if not isinstance(pin,str) or not re.fullmatch('[0-9]{6}',pin):raise ValueError('PIN cần đúng 6 chữ số.')
                salt=os.urandom(16)
                u['wallHash39']=(salt+key('wall39:'+pin,salt)).hex()
"""
AUTH="""
                if u.get('kiosk') and not studio:
                    if req.query.get('view')!='wall' or req.query.get('ui')!='3':raise web.HTTPForbidden()
                    if u.get('wallHash39'):
                        if isinstance(data,dict) and set(data)=={'unlock39'}:
                            now=time.monotonic()
                            identity=(u['uid'],u['epoch'])
                            attempts39[:]=[(k,t) for k,t in attempts39 if now-t<300]
                            if pinlock39.locked() or sum(k==identity for k,t in attempts39)>=5:raise web.HTTPTooManyRequests()
                            pin=data['unlock39']
                            if not isinstance(pin,str) or not re.fullmatch('[0-9]{6}',pin):raise web.HTTPBadRequest()
                            async with pinlock39:
                                auth=bytes.fromhex(u['wallHash39'])
                                computed=await asyncio.to_thread(hashlib.pbkdf2_hmac,'sha256',('wall39:'+pin).encode(),auth[:16],600000,32)
                                if not hmac.compare_digest(computed,auth[16:]):
                                    attempts39.append((identity,now))
                                    raise web.HTTPForbidden()
                                if not member22(token,database22(),host):raise web.HTTPUnauthorized()
                                for k in list(grants39):
                                    if grants39[k][1]<=now:del grants39[k]
                                grant=secrets.token_urlsafe(32)
                                grants39[token]=(grant,now+900)
                                return result(grant39=grant)
                        supplied=data.pop('grant39','') if isinstance(data,dict) else ''
                        expected,until=grants39.get(token,('',0))
                        if time.monotonic()>=until or not isinstance(supplied,str) or not hmac.compare_digest(supplied.encode(),expected.encode()):raise web.HTTPForbidden()
"""
CSS=r"""
html.shared39 body>header{display:none!important}
html.shared39 #hold39{position:fixed;bottom:4px;right:3px;z-index:5;width:40px;height:44px;border:0;border-radius:15px;color:#9ce7d8;background:#13293d;font-size:19px;touch-action:none;-webkit-user-select:none;-webkit-touch-callout:none}
html.shared39 #hold39.wait39{background:#50edc8;color:#082827}
html.shared39 body.edit21 #hold39{display:none}
html.shared39 #nav20#nav20{padding-right:44px!important;box-sizing:border-box}
html.shared39 #tools21{white-space:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch}
html.shared39 #menu39 button,html.shared39 #menu39 input{display:block;width:100%;box-sizing:border-box;margin:9px 0;padding:12px;border-radius:12px;font-size:16px;min-height:45px}
html.shared39 #menu39{width:100%;max-width:380px;margin:auto}
@media (orientation:landscape) and (width:1024px) and (min-height:640px){
 html.shared39 body #hold39{top:calc(var(--frame37,680px) - 51px);right:8px;bottom:auto}
}
html.shared39.flex39 body #board#board{position:fixed!important;top:8px!important;left:8px!important;width:calc(100% - 16px)!important;height:calc(var(--vh39,100vh) - 70px)!important;bottom:auto!important;margin:0!important}
html.shared39.flex39 body #nav20#nav20,html.shared39.flex39 body.edit21 #tools21#tools21{position:fixed!important;top:auto!important;bottom:2px!important;left:8px!important;right:8px!important;height:54px!important;box-sizing:border-box}
@media(max-width:820px){html.shared39.flex39 #board #cards{grid-template-columns:repeat(var(--columns39,1),minmax(0,1fr))!important}
html.shared39.flex39 #board #cards article{grid-column:auto!important}}
"""
JS=r"""
var grant39='';
;(function(){
 var doc=document,root=doc.documentElement;
 root.classList.add('shared39');
 function size(){
  root.classList.toggle('flex39',innerWidth!==1024||innerHeight>innerWidth||innerHeight<640);
  root.style.setProperty('--vh39',innerHeight+'px');
  var cards=doc.getElementById('cards');
  if(cards&&cards.clientWidth){
   var n=typeof cols20==="number"?cols20:1;
   root.style.setProperty('--columns39',String(Math.max(1,Math.min(n,Math.floor(cards.clientWidth/190)))))
  }
 }
 size();
 function again(){size();setTimeout(size,380)}
 window.addEventListener('resize',again);window.addEventListener('pageshow',again);
 function actions(){
  modal('sharedActions39','<div id="menu39"><h2>Màn hình gia đình</h2><button id="move39">Chỉnh bố cục trang này</button><button id="tabs39">Chỉnh tab</button><button id="switches39">Ô công tắc</button><button id="quit39">Đóng</button></div>');
  $('move39').onclick=function(){closeBox();start21()};
  $('tabs39').onclick=function(){closeBox();editor20()};
  $('switches39').onclick=function(){closeBox();window.options35()};
  $('quit39').onclick=closeBox
 }
 function ask(retry){
  if(!person22.pin39)return actions();
  modal('sharedPin39','<div id="menu39"><h2>PIN chỉnh sửa</h2><input id="pin39" type="password" inputmode="numeric" maxlength="6" autocomplete="off" placeholder="6 chữ số"><p id="err39" role="alert"></p><button id="unlock39">Mở khóa</button><button id="quit39">Hủy</button></div>');
  var input=$('pin39'),button=$('unlock39'),err=$('err39');
  $('quit39').onclick=closeBox;
  input.onkeydown=function(e){if(e.key==='Enter')button.click()};
  button.onclick=function(){
   if(!/^[0-9]{6}$/.test(input.value)){err.textContent='Nhập đủ 6 chữ số';return}
   button.disabled=true;
   var data=JSON.stringify({unlock39:input.value});input.value='';
   fetch('/profile?ui=3&view=wall',{method:'POST',headers:{'Content-Type':'application/json','X-Account':person22.uid},body:data}).then(function(r){
    if(!r.ok)throw Error(r.status===429?'Thử lại sau 5 phút':r.status===403?'PIN không đúng hoặc quyền đã thay đổi':'Không mở được phiên chỉnh sửa');
    return r.json()
   }).then(function(x){
    if(!x.grant39||$('unlock39')!==button)return;
    grant39=x.grant39;closeBox();if(retry)sync22();else actions()
   }).catch(function(e){button.disabled=false;err.textContent=e.message})
  };
  input.focus()
 }
 window.retry39=function(){ask(true)};
 function mount(){
  again();
  var cards=$('cards');
  if(cards)new MutationObserver(size).observe(cards,{attributes:true,attributeFilter:['style']});
  if(!person22.edit)return;
  var hold=doc.createElement('button');hold.id='hold39';hold.type='button';hold.textContent='⋯';hold.setAttribute('aria-label','Giữ 3 giây để chỉnh bố cục');
  doc.body.appendChild(hold);
  var timer=0,x,y,ignore=0;
  function cancel(){clearTimeout(timer);timer=0;hold.classList.remove('wait39')}
  function begin(e){
   cancel();
   if(work21||pop||editing||e.button>0||doc.hidden)return;
   if(e.touches){ignore=Date.now()+900;if(e.touches.length!==1)return}
   else if(Date.now()<ignore)return;
   var t=e.target;
   if(t!==hold&&t!==$('board')&&t!==$('nav20')&&t!==doc.body&&t!==root)return;
   var p=e.touches?e.touches[0]:e;x=p.clientX;y=p.clientY;
   hold.classList.add('wait39');
   timer=setTimeout(function(){cancel();if(!doc.hidden&&!work21&&!editing&&!pop)ask(dirty22&&person22.pin39)},3000)
  }
  function move(e){var p=e.touches?e.touches[0]:e;if(!p||Math.abs(p.clientX-x)>12||Math.abs(p.clientY-y)>12)cancel()}
  hold.oncontextmenu=function(e){e.preventDefault()};
  hold.onclick=function(){if(!pop&&!work21)msg('Giữ nút ⋯ trong 3 giây để chỉnh sửa')};
  ['touchstart','mousedown'].forEach(function(k){doc.addEventListener(k,begin,true)});
  ['touchmove','mousemove'].forEach(function(k){doc.addEventListener(k,move,true)});
  ['touchend','touchcancel','mouseup','visibilitychange'].forEach(function(k){doc.addEventListener(k,cancel,true)});
  window.addEventListener('blur',cancel)
 }
 if(doc.readyState==='loading')doc.addEventListener('DOMContentLoaded',mount);else mount()
})();
"""
def build(name,raw):
    ensure(mark.encode() not in raw,'Already installed')
    if b'nvtRelease38' not in raw:raw=base['build'](name,raw)
    s=raw.decode()
    if name=='admin.py':
        s=sub(s,"            if u['kiosk']:u['edit']=False",ADMIN)
        s=sub(s,'rows.append(dict(name=username,kiosk=',"rows.append(dict(name=username,pin39=bool(user.get('wallHash39')),kiosk=")
        s=sub(s,'iPad gia đình · khóa chỉnh sửa, ẩn menu, cho phép ghi nhớ 365 ngày','Màn hình gia đình · iPad / Android · ẩn menu, ghi nhớ tối đa 365 ngày')
        s=s.replace(' · iPad gia đình',' · Màn hình gia đình')
        s=sub(s,'Sửa và lưu giao diện riêng</label>',"""Cho phép chỉnh sửa và lưu bố cục</label><div id="wallOptions39"><label>PIN chỉnh sửa màn hình gia đình (tùy chọn)<input id="newPin39" type="password" inputmode="numeric" autocomplete="new-password" maxlength="6" placeholder="6 chữ số"></label><label><input id="clearPin39" type="checkbox" style="width:auto"> Xóa PIN đã lưu</label></div>""")
        s=sub(s,"el('ed22').disabled=el('ipadFamily').checked;","el('newPin39').value='';el('clearPin39').checked=false;el('newPin39').placeholder=u&&u.pin39?'Đã đặt PIN · bỏ trống để giữ':'6 chữ số';el('wallOptions39').hidden=!el('ipadFamily').checked;")
        s=sub(s,"el('ed22').disabled=this.checked;if(this.checked)el('ed22').checked=false","el('wallOptions39').hidden=!this.checked")
        s=sub(s,"kiosk:el('ipadFamily').checked,edit:","wallPin39:el('ipadFamily').checked?el('newPin39').value:'',clearPin39:el('clearPin39').checked,kiosk:el('ipadFamily').checked,edit:")
    elif name=='lan.py':
        s=sub(s,"    login_lock=asyncio.Lock()","    login_lock=asyncio.Lock()\n    grants39={};attempts39=[];pinlock39=asyncio.Lock()")
        line="                if not isinstance(data,dict) or set(data)!={'rev','layout','settings','idle'}:"
        s=sub(s,line,AUTH+line)
        s=sub(s,"if modern and u.get('edit') is True and (not u.get('kiosk') or u.get('studio')):","if modern and u.get('edit') is True:")
        anchor="    script=ui_script.replace('DATA22',"
        patch="""    if modern and u.get('kiosk') and not u.get('studio'):
        info['pin39']=bool(u.get('wallHash39'))
        html=html.replace('</style>',%r+'</style>',1)
        ui_script=ui_script.replace('saving22=true;dirty22=false;', 'if(person22.pin39)payload.grant39=grant39;saving22=true;dirty22=false;',1)
        ui_script=ui_script.replace('if(r.status===409){conflict22=true;', 'if(r.status===403&&person22.pin39){saving22=false;dirty22=true;window.retry39();return}if(r.status===409){conflict22=true;',1)
        ui_script+=%r
"""%(CSS,JS)
        s=sub(s,anchor,patch+anchor)
    else:
        s=sub(s,"set(data)!={'settings','layout','idle','rev'}","set(data) not in ({'settings','layout','idle','rev'},{'settings','layout','idle','rev','grant39'},{'unlock39'})")
    s+='\n# nvtRelease39\n'
    compile(s,name,'exec')
    return s.encode()
def restart(ip,installed,paths,active):
    base['restart'](ip,b'nvtRelease38' in (root/'lan.py').read_bytes(),paths,active)
    for p in paths.values():
        ensure((mark.encode() in p.read_bytes())==installed,'Incomplete update')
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
        if all(mark.encode() in v for v in old.values()):return print('NVT 39 already installed')
        new={n:build(n,old[n]) for n in names}
        ensure(not backup.exists(),'Backup exists. Check /root/nvt-dashboard38 before proceeding')
        if op=='check':return print('NVT 39 compatible')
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
    print('Restored' if undo else 'NVT 39 OK')
if __name__=='__main__':
    try:main(sys.argv[1] if len(sys.argv)==2 else 'check')
    except (RuntimeError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
