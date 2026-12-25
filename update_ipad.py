"""NVT UI3 wall studio, iPad landscape. Requires UI3 account dashboard."""
import os,sys,time,json,hashlib,stat,subprocess,tempfile,ssl,http.client,fcntl,ast
from pathlib import Path
ROOT=Path('/opt/nvt')
BACK=Path('/root/nvt-ipad-studio')
MODULE=ROOT/'ipad_studio.py'
SERVICES=['nvt.service','nvt-admin.service']
def ensure(cond,msg):
    if not cond:raise RuntimeError(msg)
SHELL="""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>NVT · iPad Mini 2</title>
<style>
body{margin:0;color:#e5eff6;background:#081322;font:15px system-ui}header{background:#102234;display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:14px}button,select{background:#234258;color:white;border:0;border-radius:9px;font:inherit;padding:10px;cursor:pointer}b{color:#65e4c6}main{position:relative;margin:12px auto}iframe{border:0;position:absolute;transform-origin:top left;background:#0f1d28;box-shadow:0 0 0 4px #355064;border-radius:8px}p{margin:10px 14px;color:#accadd}#note{color:#ffe3a0}
</style><header><b id="name">NVT · iPad Mini 2</b><span id="size"></span><select id="zoom"><option value="0">Vừa cửa sổ</option><option value="1">100%</option><option value=".85">85%</option><option value=".7">70%</option></select><button id="adjust">Chỉnh trang</button><button id="tabs">Tab</button><button id="import">Nhập tab từ 8080</button><button id="copy" hidden>Áp dụng bản sao</button><button id="undo">Khôi phục bản trước</button><button id="end">Kết thúc</button></header>
<p>Dùng nút cài đặt trong khung để chỉnh trang hoặc tab. Lưu trên TX3 và đợi thông báo đã lưu. Phiên chỉnh sửa 20 phút, không điều khiển thiết bị.</p><p id="note"></p><main id="wrap"><iframe id="preview" title="iPad"></iframe></main>
<script>
(function(){
 var key=location.hash.slice(1);history.replaceState(null,'','/wall-editor');
 var el=function(k){return document.getElementById(k)}, frame=el('preview'), w=1024,h=768;
 function scale(){var z=Number(el('zoom').value)||Math.max(.25,Math.min(1,(innerWidth-32)/w,(innerHeight-el('wrap').offsetTop-24)/h));
 frame.width=w;frame.height=h;frame.style.transform='scale('+z+')';el('wrap').style.width=w*z+'px';el('wrap').style.height=h*z+'px'}
 function problem(e){el('note').textContent=e.message}
 function call(url,post){return fetch(url,{method:post?'POST':'GET',headers:{'X-Wall-Edit':key},cache:'no-store'}).then(function(r){if(!r.ok)throw Error(r.status===404?'Chưa có bản lưu. Với 8080, chọn Tab Dashboard → Chia sẻ bản đã lưu trên iPad.':r.status===409?'Bố cục vừa thay đổi. Hãy mở lại trình chỉnh sửa.':'Phiên hết hạn hoặc dữ liệu không hợp lệ. Mở lại từ Admin.');return r})}
 function load(){call('/wall-view').then(r=>r.json()).then(function(d){el('copy').hidden=!d.copy;w=d.width;h=d.height;el('name').textContent='iPad · '+d.name;el('size').textContent=w+' × '+h+(d.stamp?' · đo '+new Date(d.stamp*1000).toLocaleString():' · mặc định');frame.srcdoc=d.html;scale()}).catch(problem)}
 function busy(){try{var x=frame.contentWindow;return x.saving22||x.dirty22||x.work21||x.editing}catch(e){return false}}
 function action(a,msg){if(busy()){problem(Error('Lưu hoặc hủy thay đổi đang chỉnh trước.'));return}
 if(!confirm(msg))return;call('/wall-'+a,true).then(function(){if(a==='end'){key='';frame.remove();document.body.textContent='Đã kết thúc phiên chỉnh sửa.';window.close()}else{el('note').textContent='Đã cập nhật bố cục.';load()}}).catch(problem)}
 function tool(id){var b=frame.contentDocument.getElementById(id);if(b)b.click();else el('note').textContent='Mở cài đặt trong khung để chỉnh bố cục.'}
 el('adjust').onclick=function(){tool('design21')};el('tabs').onclick=function(){tool('edit20')};
 el('import').onclick=function(){action('import','Thay bố cục iPad bằng bản tab dùng chung gần nhất trên TX3? Không thay quyền, thiết bị hoặc trang 8080.')};
 el('copy').onclick=function(){action('copy','Thay bố cục hiện tại bằng bản đã chọn trong Admin?')};
 el('undo').onclick=function(){action('undo','Đổi sang bản bố cục liền trước?')};
 el('end').onclick=function(){action('end','Kết thúc phiên này?')};
 el('zoom').onchange=scale;window.addEventListener('resize',scale);
 setTimeout(function(){el('note').textContent='Phiên chỉnh sửa đã hết hạn. Mở lại từ Admin.'},1200000);
 if(/^[a-f0-9]{64}$/.test(key))load();else problem(Error('Mở trình chỉnh sửa từ Admin → Tài khoản.'))
})()
</script></html>"""
INJECT=r"""
(function(){
 var ticket='WALLKEY',f=window.fetch,send=XMLHttpRequest.prototype.send,open=XMLHttpRequest.prototype.open;
 function safe(u){return typeof u==='string'&&u.charAt(0)==='/'&&new URL(u,document.baseURI).origin===new URL(document.baseURI).origin}
 window.fetch=function(u,o){if(safe(u)){o=o||{};o.headers=new Headers(o.headers||{});o.headers.set('X-Wall-Edit',ticket);o.redirect='error'}return f.call(window,u,o)};
 XMLHttpRequest.prototype.open=function(m,u){this.wallOK=safe(u);return open.apply(this,arguments)};
 XMLHttpRequest.prototype.send=function(){if(this.wallOK)this.setRequestHeader('X-Wall-Edit',ticket);return send.apply(this,arguments)};
})()
"""
KIOSK=r"""
(function(){
 var last='',lastOk=Date.now(),lost=false;
 function report(){
 if(document.hidden||window.top!==window.self)return;
 var w=innerWidth,h=innerHeight,k=w+'x'+h;
 if(w<h||k===last)return;
 fetch('/wall-size',{method:'POST',headers:{'X-Account':person22.uid,'Content-Type':'application/json'},body:JSON.stringify([w,h])}).then(function(r){if(r.ok)last=k}).catch(function(){})
 }
 function beat(){
 if(document.hidden)return;report();
 if(Date.now()-lastOk>60000)lost=true;
 fetch('/me',{cache:'no-store'}).then(function(r){if(r.ok){lastOk=Date.now();if(lost)location.reload()}else if(r.status===401)location.replace('/?view=wall')}).catch(function(){lost=true})
 }
 window.addEventListener('resize',function(){setTimeout(report,800)});
 window.addEventListener('online',beat);document.addEventListener('visibilitychange',beat);setInterval(beat,30000);setTimeout(report,1000)
})()
"""
LIB=r"""
import json,hashlib,time,re,secrets
def ticket(db,base,key):
    if not re.fullmatch('[a-f0-9]{64}',key):return None
    p=base/('studio-'+hashlib.sha256(key.encode()).hexdigest()+'.json')
    try:
        rec=json.loads(p.read_text())
        u=db['users'][rec['name']]
        if u['epoch']==rec['epoch'] and u['uid']==rec['uid'] and rec['until']>time.time():
            return dict(u,name=rec['name'],scope='view',edit=True,camera=False,camlist={},studio=True,copyUid=rec.get('copyUid',''))
    except (KeyError,ValueError,OSError,TypeError):pass
    return None
def render(html,key):
    return html.replace("'use strict';","'use strict';"+INJECT.replace('WALLKEY',key)+'\n',1).replace('</style>','#openNav3,#member22,#cam,#camera5,#build11{display:none!important}</style>',1)
def wallpage(result):
    meta='<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="NVT Home">'
    return result.replace('<meta ',meta+'<meta ',1).replace('</style>','#openNav3,#member22,#gear,#navAdmin3,#exit22,#logout,#admin3{display:none!important}*{animation-duration:0.01s!important;transition:none!important}</style>',1).replace("'use strict';","'use strict';"+KIOSK+'\n',1)
"""
ADMIN="""
                if action=='studio':
                    name=d.get('name','')
                    user=members()['users'].get(name)
                    if not user:raise ValueError
                    for p in STATE.glob('studio-*.json'):
                        if time.time()-p.stat().st_mtime>1300:p.unlink(missing_ok=True)
                    other=members()['users'].get(d.get('copyFrom',''),{})
                    ticket=secrets.token_hex(32)
                    path=STATE/('studio-'+hashlib.sha256(ticket.encode()).hexdigest()+'.json')
                    write(path,json.dumps(dict(name=name,epoch=user['epoch'],uid=user['uid'],copyUid=other.get('uid',''),until=time.time()+1200)).encode())
                    return reply(studio=ticket)
"""
ROUTE=r"""
        if path=='/wall-editor' and not post:
            return page22(WST['SHELL'])
        studio=req.headers.get('X-Wall-Edit','')
        if studio:
            u=WST['ticket'](db,SESSION.parent,studio)
            if not u:raise web.HTTPUnauthorized()
            if post and path=='/wall-end':
                (SESSION.parent/('studio-'+hashlib.sha256(studio.encode()).hexdigest()+'.json')).unlink(missing_ok=True)
                return result(ok=True)
            record=profile22(u,'wall')
            target=nvt3_record(record)
            backup=target.with_name('prev-'+target.name)
            if path=='/wall-view' and not post:
                data=json.loads(target.read_text()) if target.exists() else nvt3_seed(json.loads(record.read_text())) if record.exists() else {}
                dims=SESSION.parent/('size-'+u['uid']+'.json')
                w,h,t=json.loads(dims.read_text()) if dims.exists() else (1024,768,0)
                page=WST['render'](personal22(nvt3_html(html),u,'wall',data,True),studio)
                return result(copy=bool(u.get('copyUid')),width=w,height=h,stamp=t,name=u['name'],html=page)
            if post and path in ('/wall-import','/wall-undo','/wall-copy'):
                origin=SESSION.parent/'dashboard-tabs.json' if path=='/wall-import' else backup
                if path=='/wall-copy':
                    if not u.get('copyUid') or not any(a.get('uid')==u['copyUid'] for a in db['users'].values()):raise web.HTTPForbidden()
                    origin=nvt3_record(profile22(dict(uid=u['copyUid']),'wall'))
                if not origin.exists():raise web.HTTPNotFound()
                prev=json.loads(target.read_text()) if target.exists() else nvt3_seed(json.loads(record.read_text())) if record.exists() else {}
                if path=='/wall-import':
                    data=dict(prev,**nvt3_seed(dict(layout=json.loads(origin.read_text()))))
                elif path=='/wall-copy':
                    layout=json.loads(origin.read_text()).get('layout')
                    if layout is None:raise web.HTTPNotFound()
                    data=dict(prev,layout=layout)
                else:data=json.loads(origin.read_text())
                if data.get('layout'):check_tabs(data['layout'],True)
                data['rev']=secrets.token_hex(12)
                write_profile22(backup,prev)
                write_profile22(target,data)
                return result(ok=True)
            if path=='/profile':
                if req.query.get('view')!='wall' or req.query.get('ui')!='3':raise web.HTTPForbidden()
            elif post or path not in ('/me','/lan/state','/lan/solar','/api/health','/api/history') and path not in mq_house.IMAGES:
                raise web.HTTPForbidden()
"""
SIZE=r"""
        if path=='/wall-size' and post:
            if not u.get('kiosk') or req.headers.get('X-Account')!=u['uid'] or (req.content_length or 0)>100:raise web.HTTPForbidden()
            w,h=await req.json()
            if type(w)!=int or type(h)!=int or not 320<=h<=w<=4096:raise web.HTTPBadRequest()
            p=SESSION.parent/('size-'+u['uid']+'.json')
            if not p.exists() or json.loads(p.read_text())[:2]!=[w,h] or time.time()-p.stat().st_mtime>86400:
                write_profile22(p,[w,h,int(time.time())])
            return result(ok=True)
"""
def build(name,b):
    s=b.decode()
    def change(a,z):
        nonlocal s
        ensure(s.count(a)==1,'Không khớp '+name+': '+a[:58])
        s=s.replace(a,z)
    if name=='admin.py':
        change("if path in (SESSION,STATE/'members.json'):","if path in (SESSION,STATE/'members.json') or path.name.startswith('studio-'):")
        change("                if action=='account':",ADMIN+"                if action=='account':")
        change('rows.append(dict(name=username,','rows.append(dict(name=username,kiosk=user.get("kiosk",False),')
        change('            users[name]=u',"""            u['kiosk']=d.get('kiosk',u.get('kiosk',False)) is True
            if u['kiosk']:u['edit']=False
            users[name]=u""")
        change("function accountForm22(u){","""function accountForm22(u){
 el('ipadFamily').checked=!!(u&&u.kiosk);el('ed22').disabled=el('ipadFamily').checked;""")
        line='<label><input type="checkbox" id="ed22"'
        change(line,'<label><input type="checkbox" id="ipadFamily" style="width:auto"> iPad gia đình · khóa chỉnh sửa, ẩn menu, cho phép ghi nhớ 365 ngày</label>'+line)
        change("el('save22').onclick=function(){","""el('ipadFamily').onchange=function(){el('ed22').disabled=this.checked;if(this.checked)el('ed22').checked=false};
el('save22').onclick=function(){""")
        change("edit:el('ed22').checked,","kiosk:el('ipadFamily').checked,edit:el('ed22').checked,")
        change("add115(row,'b',u.name);","""add115(row,'b',u.name+(u.kiosk?' · iPad gia đình':''));
  add115(row,'button','Chỉnh màn hình iPad',function(){run('studio',{name:u.name})});
  if(data.users.length>1){
   var sel=add115(row,'select','');sel.add(new Option('Sao chép bố cục từ…',''));
   data.users.forEach(function(v){if(v.name!==u.name)sel.add(new Option(v.name,v.name))});
   add115(row,'button','Sao chép',function(){if(sel.value&&confirm('Chép bố cục màn hình treo tường của '+sel.value+' sang '+u.name+'? Giữ nguyên quyền và thiết bị.'))run('studio',{name:u.name,copyFrom:sel.value})})
  }""")
        change('<div id="users22">','<p id="studioLink"></p><div id="users22">')
        change("if(action==='account'){if(d.caps)","""if(action==='studio'){
 var box=el('studioLink');box.textContent='';var link=add115(box,'a',(extra.copyFrom?'Mở để sao chép vào ':'Mở trình chỉnh sửa · ')+extra.name+' ↗');
 link.target='_blank';link.rel='noreferrer noopener';link.href='https://'+location.hostname+':8446/wall-editor#'+d.studio;
 box.scrollIntoView();el('note').textContent='Liên kết riêng có hiệu lực 20 phút. Không chia sẻ.';
 setTimeout(function(){link.remove()},1200000);return}
 if(action==='account'){if(d.caps)""")
        change("accountForm22(null);el('users22')","el('studioLink').textContent='';accountForm22(null);el('users22')")
    else:
        ensure('nvt3_record' in s and 'openNavUI3' in s,'Cần UI3 Menu')
        change('def account_app22(ip,html,handler):',"import runpy\nWST=runpy.run_path('/opt/nvt/ipad_studio.py')\ndef account_app22(ip,html,handler):")
        change("        if path=='/login' and post:",ROUTE+"        if path=='/login' and post:")
        change("        if path=='/me' and not post:",SIZE+"        if path=='/me' and not post:")
        change('ttl=30*86400 if persist else 8*3600',"ttl=(365 if info.get('kiosk') else 30)*86400 if persist else 8*3600")
        change('<title>Đăng nhập · NVT Home</title>','<meta name="apple-mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="NVT Home"><title>Đăng nhập · NVT Home</title>')
        change('Ghi nhớ 30 ngày trên máy riêng','Ghi nhớ trên máy riêng · 30 ngày, iPad gia đình tối đa 365 ngày')
        change("if(r.ok){location.replace('/');return}","if(r.ok){location.replace(location.search==='?view=wall'?'/?view=wall':'/');return}")
        change("            view=req.query.get('view','')","""            view='wall' if u.get('kiosk') else req.query.get('view','')""")
        change("            if req.query.get('classic')=='1':","            if not u.get('kiosk') and req.query.get('classic')=='1':")
        change("            return page22(personal22(nvt3_html(html),u,view,data,True))","""            rendered=personal22(nvt3_html(html),u,view,data,True)
            return page22(WST['wallpage'](rendered) if u.get('kiosk') else rendered)""")
        change("            if not member22(token,database22(),host):","            if not (WST['ticket'](database22(),SESSION.parent,studio) if studio else member22(token,database22(),host)):")
        change("        if not member22(token,database22(),host):","        if not (WST['ticket'](database22(),SESSION.parent,studio) if studio else member22(token,database22(),host)):")
        change("            write_profile22(target,data)\n            return result(rev=data['rev'])","""            if req.query.get('view')=='wall' and req.query.get('ui')=='3':
                if record!=target and previous:previous=nvt3_seed(previous)
                write_profile22(target.with_name('prev-'+target.name),previous)
            write_profile22(target,data)
            return result(rev=data['rev'])""")
    compile(s,name,'exec')
    ensure(len(s.encode())<131072,'File too large')
    return s.encode()
def put(p,data,mode=0o600):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        try:
            f.write(data);f.flush();os.fchmod(f.fileno(),mode);os.fsync(f.fileno())
            os.replace(f.name,p)
        finally:Path(f.name).unlink(missing_ok=True)
def probe(ip,port,path):
    c=http.client.HTTPSConnection(ip,port,timeout=3,context=ssl._create_unverified_context())
    try:
        c.connect()
        ensure(c.sock.getpeercert(binary_form=True)==ssl.PEM_cert_to_DER_cert((ROOT/'dashboard.crt').read_text()),'Unexpected certificate')
        c.request('GET',path)
        r=c.getresponse()
        return r.status,r.read(240000)
    finally:c.close()
def health(ip,installed):
    a,h=probe(ip,8445,'/admin')
    ensure(a==200 and b'n3menu' in h and (b'ipadFamily' in h)==installed,'Admin check failed')
    a,h=probe(ip,8446,'/')
    ensure(a==200 and b'id="login"' in h,'Dashboard check failed')
    ensure(probe(ip,8446,'/me')[0]==401,'Account check failed')
def restart(ip,installed):
    subprocess.run(['systemctl','daemon-reload'],check=True,timeout=45)
    subprocess.run(['systemctl','restart',*SERVICES],check=True,timeout=100)
    for i in range(20):
        time.sleep(2)
        try:
            health(ip,installed)
            return
        except Exception:
            if i==19:raise
def library():
    return (LIB+'\nSHELL='+repr(SHELL)+'\nKIOSK='+repr(KIOSK)+'\nINJECT='+repr(INJECT)+'\n').encode()
def deploy(mode):
    paths=(ROOT/'admin.py',ROOT/'lan.py')
    for p in paths:
        ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+p.name)
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    old={p:p.read_bytes() for p in paths}
    perm={p:stat.S_IMODE(p.stat().st_mode) for p in paths}
    undo=mode=='--rollback'
    lib=library()
    compile(lib,'ipad_studio.py','exec')
    if undo:
        after={p:(BACK/p.name).read_bytes() for p in paths}
        ensure(all(build(p.name,x)==old[p] for p,x in after.items()) and MODULE.read_bytes()==lib,'Changed files. Stop.')
    else:
        ensure(not os.path.lexists(MODULE) and not (BACK/'admin.py').exists(),'Studio already installed or existing backup')
        after={p:build(p.name,x) for p,x in old.items()}
        health(ip,False)
        if mode=='--check':
            print('IPAD CHECK OK')
            return
    ensure(input('Restart NVT and Admin. Type YES: ').strip()=='YES','Cancelled')
    ensure(all(p.read_bytes()==old[p] for p in paths),'File changed')
    if not undo:
        for p,x in old.items():put(BACK/p.name,x)
        os.sync()
    try:
        if not undo:put(MODULE,lib,0o644)
        for p,x in after.items():put(p,x,perm[p])
        restart(ip,not undo)
        if undo:MODULE.unlink()
    except BaseException:
        if undo:put(MODULE,lib,0o644)
        for p,x in old.items():put(p,x,perm[p])
        restart(ip,undo)
        if not undo:
            MODULE.unlink(missing_ok=True)
            BACK.rename(BACK.with_name(BACK.name+'-failed-'+str(time.time_ns())))
        raise
    if undo:BACK.rename(BACK.with_name(BACK.name+'-undo-'+str(time.time_ns())))
    print('IPAD ROLLBACK OK' if undo else 'IPAD STUDIO OK')
if __name__=='__main__':
    ensure(os.geteuid()==0 and sys.argv[1:] in ([],['--check'],['--rollback']),'sudo python3 -I update_ipad.py [--check|--rollback]')
    os.umask(0o077)
    BACK.mkdir(exist_ok=True,mode=0o700)
    lock=Path('/root/nvt-ops/lock')
    with (lock if lock.exists() else BACK/'lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        deploy(sys.argv[1] if len(sys.argv)>1 else '')
