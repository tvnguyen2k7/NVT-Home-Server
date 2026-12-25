import os,sys,time,json,hashlib,stat,subprocess,tempfile,ssl,http.client,fcntl,ast
from pathlib import Path
ROOT=Path('/opt/nvt')
BACK=Path('/root/nvt-dashboard-views')
MODULE=ROOT/'ipad_studio.py'
SERVICES=['nvt.service','nvt-admin.service']
def ensure(cond,msg):
    if not cond:raise RuntimeError(msg)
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
PANEL="""  var panel26=add115(row,'div','');
  var toggle26=add115(row,'button','Chỉnh sửa Dashboard',function(){
   panel26.hidden=!panel26.hidden;toggle26.setAttribute('aria-expanded',String(!panel26.hidden));
   if(!panel26.hidden)screen26.focus()
  });
  toggle26.setAttribute('aria-expanded','false');row.appendChild(panel26);panel26.hidden=true;
  panel26.style.cssText='flex-basis:100%;width:100%;padding:10px 0';
  var label26=add115(panel26,'label','Màn hình · '+u.name),screen26=add115(label26,'select','');
  var titles26={desktop:'Máy tính',phone:'Điện thoại',tablet:'Máy tính bảng',wall:'Màn hình gia đình (iPad Mini 2)'};
  Object.keys(titles26).forEach(function(k){screen26.add(new Option(titles26[k],k))});
  screen26.value=u.kiosk?'wall':'desktop';
  if(u.kiosk)add115(panel26,'p','Tài khoản này luôn mở Màn hình gia đình khi đang khóa chỉnh sửa trên iPad.');
  function launch26(source){run('studio',{name:u.name,screen26:screen26.value,copyFrom:source})}
  add115(panel26,'button','Mở trình chỉnh sửa',function(){launch26('')});
  if(data.users.length>1){
   var sel=add115(panel26,'select','');sel.add(new Option('Sao chép cùng loại màn hình từ…',''));
   data.users.forEach(function(v){if(v.name!==u.name)sel.add(new Option(v.name,v.name))});
   var copy26=add115(panel26,'button','Sao chép bố cục',function(){
    if(sel.value&&confirm(titles26[screen26.value]+' · '+sel.value+' → '+u.name+'. Chỉ sao chép tab và lưới. Xác nhận lần cuối trong trình sửa.'))launch26(sel.value)
   });
   copy26.disabled=true;sel.onchange=function(){copy26.disabled=!sel.value}
  }
"""
LIB=r'''
# screen26
SCREENS26={'desktop':('Máy tính',1366,768),'tablet':('Máy tính bảng',1024,768),'phone':('Điện thoại',390,844),'wall':('Màn hình gia đình (iPad Mini 2)',1024,768)}
def dimensions26(view,p):
    title,w,h=SCREENS26[view]
    if view=='wall' and p.exists():return json.loads(p.read_text())
    return w,h,0
def source26(record,modern,seed):
    if modern.exists():return json.loads(modern.read_text()).get('layout')
    if record.exists():return seed(json.loads(record.read_text())).get('layout')
    return None
SHELL=SHELL.replace('iPad Mini 2','Dashboard').replace('title="iPad"','title="Dashboard"').replace("'iPad · '+d.name","d.screen26+' · '+d.name").replace('iPad','Dashboard').replace(' · mặc định',' · mô phỏng').replace('Với 8080, chọn','Kiểm tra màn hình nguồn. Với 8080, chọn')
SHELL=SHELL.replace("function tool(id){","function tool(id){try{var w=frame.contentWindow;if(w.openEditor26){w.openEditor26(id);return}}catch(e){problem(e);return}")
INJECT+="""
;window.openEditor26=function(id){
 if(!person22.edit)throw Error('Hủy xem trước để chỉnh sửa.');
 if(pop||editing||work21)throw Error('Lưu hoặc đóng cửa sổ đang sửa trước.');
 if(id==='edit20')editor20();else if(id==='design21')start21()
};
"""
'''
def build(name,b):
    s=b.decode()
    def change(x,y):
        nonlocal s
        ensure(s.count(x)==1,'Unexpected version '+name+' '+x[:42])
        s=s.replace(x,y)
    if name=='admin.py':
        i=s.index("  add115(row,'button','Chỉnh màn hình iPad'")
        j=s.index("  add115(row,'p',({view:",i)
        s=s[:i]+PANEL+s[j:]
        change("if action=='studio':","""if action=='studio':
                    screen26=d.get('screen26','wall')
                    if screen26 not in ('desktop','tablet','phone','wall'):raise ValueError""")
        change('copyUid=other.get(', 'screen26=screen26,copyUid=other.get(')
        change("extra.name+' ↗'","extra.name+' · '+({desktop:'Máy tính',phone:'Điện thoại',tablet:'Máy tính bảng',wall:'Màn hình gia đình'})[extra.screen26]+' ↗'")
    elif name=='ipad_studio.py':
        change("studio=True,copyUid=", "studio=True,screen26=rec.get('screen26','wall'),copyUid=")
        s+=LIB
    else:
        change('body header,#nav20,#tools21{background:#101925;', 'body #nav20{background:transparent;border:0;box-shadow:none;scrollbar-width:none}body #nav20::-webkit-scrollbar{display:none}body #nav20 button[aria-pressed=false],body #nav20 button:not([aria-pressed]){background:rgba(18,36,56,.78);border-color:rgba(220,240,255,.24);color:#f5faff}body header,#tools21{background:#101925;')
        change("            record=profile22(u,'wall')","""            screen26=u['screen26']
            record=profile22(u,screen26)""")
        change("w,h,t=json.loads(dims.read_text()) if dims.exists() else (1024,768,0)","w,h,t=WST['dimensions26'](screen26,dims)")
        change("return result(copy=bool(u.get('copyUid'))","return result(screen26=WST['SCREENS26'][screen26][0],copy=bool(u.get('copyUid'))")
        change("nvt3_html(html),u,'wall',data,True","nvt3_html(html),u,screen26,data,True")
        s=s.replace("nvt3_html(html),dict(u,edit=False),'wall',data,True","nvt3_html(html),dict(u,edit=False),screen26,data,True")
        change("origin=nvt3_record(profile22(dict(uid=u['copyUid']),'wall'))","src26=profile22(dict(uid=u['copyUid']),screen26)\n                    origin=nvt3_record(src26)")
        change("if not origin.exists():raise web.HTTPNotFound()","if path!='/wall-copy' and not origin.exists():raise web.HTTPNotFound()")
        change("layout=json.loads(origin.read_text()).get('layout')","layout=WST['source26'](src26,origin,nvt3_seed)")
        change("req.query.get('view')!='wall'","req.query.get('view')!=screen26")
        change("if req.query.get('view')=='wall' and req.query.get('ui')=='3':","if (studio or req.query.get('view')=='wall') and req.query.get('ui')=='3':")
    compile(s,name,'exec')
    ensure(len(s.encode())<131072,'File too large')
    return s.encode()
def restart(ip,on):
    subprocess.run(['systemctl','restart',*SERVICES],check=True,timeout=110)
    for _ in range(22):
        time.sleep(1)
        try:
            a,h=probe(ip,8445,'/admin')
            d,w=probe(ip,8446,'/wall-editor')
            if a==d==200 and b'studioLink' in h and b'wall-view' in w and (b'screen26' in h)==on and (b'screen26' in w)==on and probe(ip,8446,'/me')[0]==401:return
        except Exception:pass
    raise RuntimeError('Health check failed')
def deploy(mode):
    paths=[MODULE,ROOT/'lan.py',ROOT/'admin.py']
    for p in paths:ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+str(p))
    old={p:p.read_bytes() for p in paths}
    perm={p:stat.S_IMODE(p.stat().st_mode) for p in paths}
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    undo=mode=='--rollback'
    if undo:
        new={p:(BACK/p.name).read_bytes() for p in paths}
        ensure(all(build(p.name,new[p])==old[p] for p in paths),'Files changed')
    else:
        if all(b'screen26' in x for x in old.values()):return print('Already installed')
        ensure(not BACK.exists() and not any(b'screen26' in x for x in old.values()),'Check existing backup')
        new={p:build(p.name,v) for p,v in old.items()}
    if mode=='--check':return print('Dashboard views patch compatible')
    if input(('Rollback' if undo else 'Install')+' and restart nvt and nvt-admin? Type YES: ')!='YES':return
    if not undo:
        BACK.mkdir(mode=0o700)
        for p,v in old.items():put(BACK/p.name,v)
    try:
        for p,v in new.items():put(p,v,perm[p])
        restart(ip,not undo)
    except BaseException:
        for p,v in old.items():put(p,v,perm[p])
        restart(ip,undo)
        if not undo:BACK.rename(str(BACK)+'-failed-'+str(time.time_ns()))
        raise
    if undo:BACK.rename(str(BACK)+'-old-'+str(time.time_ns()))
    print('OK')
if __name__=='__main__':
    ensure(sys.argv[1:] in ([],['--check'],['--rollback']) and os.geteuid()==0,'Use sudo, --check or --rollback')
    with open('/root/.nvt-cloud.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        deploy(next(iter(sys.argv[1:]),''))
