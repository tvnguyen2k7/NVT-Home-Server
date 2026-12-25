import os,sys,time,json,hashlib,stat,subprocess,tempfile,ssl,http.client,fcntl,ast
from pathlib import Path
ROOT=Path('/opt/nvt')
BACK=Path('/root/nvt-cloud-restore')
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
ROUTE="""
            if post and path=='/wall-cloud':
                cookie=session().get('cookie')
                if not cookie:return result(error='TX3 chưa liên kết Cloudflare.')
                try:cloud=await WST['cloud_read'](CLOUD,globals()['headers'](cookie))
                except PermissionError:return result(error='Hãy liên kết lại TX3 với Cloudflare.')
                except Exception:return result(error='TX3 không đọc được /prefs trên Cloudflare.')
                if not WST['ticket'](database22(),SESSION.parent,studio) or session().get('cookie')!=cookie:raise web.HTTPUnauthorized()
                prev=json.loads(target.read_text()) if target.exists() else nvt3_seed(json.loads(record.read_text())) if record.exists() else {}
                try:data,msg,digest=WST['merge_cloud'](prev,cloud,nvt3_seed,check_tabs,studio)
                except Exception:return result(error='Không tìm thấy bản cài đặt Cloudflare tương thích.')
                if 'X-Cloud-Rev' in req.headers:
                    if digest!=req.headers['X-Cloud-Rev']:raise web.HTTPConflict()
                    data['rev']=secrets.token_hex(12)
                    write_profile22(backup,prev)
                    write_profile22(target,data)
                    return result(ok=True)
                page=WST['render'](personal22(nvt3_html(html),dict(u,edit=False),'wall',data,True),studio)
                return result(html=page,msg=msg,digest=digest)
"""
LIB=r'''
async def cloud_read(base,h):
    import aiohttp
    if not base.startswith('https://'):raise ValueError
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12),cookie_jar=aiohttp.DummyCookieJar()) as client:
        async with client.post(base+'/prefs',headers=h,data='{"action":"read"}',allow_redirects=False) as r:
            if r.status in (401,403):raise PermissionError
            if r.status!=200:raise ValueError
            buf=bytearray()
            async for part in r.content.iter_chunked(8192):
                buf.extend(part)
                if len(buf)>262144:raise ValueError
            return json.loads(buf)

def merge_cloud(prev,cloud,seed,check,key):
    s=cloud.get('settings') or {}
    if not isinstance(s,dict):raise ValueError
    prefs={}
    def safe(v,depth=0):
        if depth>6:return False
        if isinstance(v,dict):return all(k not in ('__proto__','prototype','constructor') and safe(k,depth+1) and safe(x,depth+1) for k,x in v.items())
        if isinstance(v,list):return all(safe(x,depth+1) for x in v)
        return not isinstance(v,str) or (len(v)<=512 and not re.search(r'[<>]|javascript:',v,re.I))
    for k in 'title city lat lon x y z c cal face cols height zoom timeout dim mode theme seconds tone6 showDate names hidden widths order extras8 androidLayout'.split():
        if k not in s or s[k] is None:continue
        v=s[k]
        if not safe(v):raise ValueError
        if k in ('title','names','order') and not isinstance(v,dict(title=str,names=dict,order=list)[k]):raise ValueError
        prefs[k]=v
    data=prev.copy()
    if prefs:data['settings']={**prev.get('settings',{}),**prefs}
    msg='Giữ nguyên lưới và tab hiện tại. Cloudflare không có lưới tương thích.'
    found=False
    for layout in [cloud.get('layout'),s.get('layout'),s.get('nvt.pages20'),s.get('androidLayout'),cloud,s]:
        try:
            if isinstance(layout,str):layout=json.loads(layout)
            if isinstance(layout,dict):layout=dict(home=layout['home'],tabs=layout['tabs'])
            if not layout or isinstance(layout,dict) and not (layout['home'] or layout['tabs']):continue
            layout=json.loads(json.dumps(layout))
            check(layout)
            if not safe(layout):continue
            new=seed(dict(layout=layout))['layout']
            check(new,True)
            if isinstance(new,list) and isinstance(prev.get('layout'),dict):
                new=dict(home=prev['layout']['home'],tabs=new)
                msg='Thay các tab, giữ lưới chính.'
            else:msg='Thay bố cục bằng bản Cloudflare.'
            data['layout']=new
            found=True
            break
        except (KeyError,ValueError,TypeError):continue
    if not prefs and not found:raise ValueError
    raw=json.dumps([key,prev,data],sort_keys=True,allow_nan=False).encode()
    return data,str(len(prefs))+' mục cài đặt. '+msg,hashlib.sha256(raw).hexdigest()
'''
BUTTONS='<button id="cloud">Xem bản Cloudflare</button><button hidden id="applyCloud">Áp dụng cho iPad</button><button hidden id="cancelCloud">Hủy xem trước</button>'
JS="""
 var digest='',message='';
 function lockCloud(on){
 ['adjust','tabs','copy','undo','import','cloud'].forEach(function(i){el(i).disabled=on});
 frame.style.pointerEvents=on?'none':'';frame.inert=on;
 el('applyCloud').hidden=el('cancelCloud').hidden=!digest
 }
 async function readCloud(apply){
 if(!apply&&busy())return problem(Error('Lưu hoặc hủy thay đổi trước.'));
 if(apply&&!confirm(el('name').textContent+' — '+message+' Áp dụng?'))return;
 var headers={'X-Wall-Edit':key};
 if(apply)headers['X-Cloud-Rev']=digest;
 digest='';lockCloud(true);el('note').textContent='Đang đọc Cloudflare…';
 try{
 var r=await fetch('/wall-cloud',{method:'POST',headers:headers,redirect:'error'});
 if(!r.ok)throw Error(r.status===409?'Dữ liệu đã thay đổi. Xem lại trước khi áp dụng.':'Mở lại trình chỉnh sửa từ Admin.');
 var d=await r.json();if(d.error)throw Error(d.error);
 if(apply&&d.ok){el('note').textContent='Đã lưu trên TX3. Mở lại Dashboard iPad.';load();lockCloud(false);return}
 if(!d.digest||!d.html)throw Error('Thiếu bản xem trước.');
 digest=d.digest;message=d.msg;frame.srcdoc=d.html;el('note').textContent='Xem trước · '+message;lockCloud(true);scale()
 }catch(e){problem(e);if(apply)load();lockCloud(false)}
 }
 el('cloud').onclick=function(){readCloud(false)};
 el('applyCloud').onclick=function(){readCloud(true)};
 el('cancelCloud').onclick=function(){digest='';el('note').textContent='';load();lockCloud(false)};
"""
def build(name,b):
    s=b.decode()
    if name=='lan.py':
        marker="            if path=='/wall-view' and not post:"
        ensure(s.count(marker)==1,'Install update_ipad.py first')
        s=s.replace(marker,ROUTE+marker)
        ensure(len(s.encode())<131072,'lan.py size')
    else:
        ensure(b'wall-view' in b and b'wall-import' in b or b'Nh\xe1\xba\xadp tab' in b,'Unknown Studio')
        s+=LIB+'\nSHELL=SHELL.replace(\'<button id="import">\','+repr(BUTTONS+'<button id="import">')+').replace(" el(\'import\').onclick=", '+repr(JS+" el('import').onclick=")+')\n'
    compile(s,name,'exec')
    return s.encode()
def restart(ip,on):
    subprocess.run(['systemctl','restart','nvt.service'],check=True,timeout=100)
    for _ in range(20):
        time.sleep(1)
        try:
            status,h=probe(ip,8446,'/wall-editor')
            if status==200 and b'wall-view' in h and (b'/wall-cloud' in h)==on and probe(ip,8446,'/me')[0]==401:return
        except Exception:pass
    raise RuntimeError('Dashboard health check failed')
def deploy(mode):
    paths=[MODULE,ROOT/'lan.py']
    for p in paths:ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+str(p))
    old={p:p.read_bytes() for p in paths}
    perm={p:stat.S_IMODE(p.stat().st_mode) for p in paths}
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    undo=mode=='--rollback'
    if undo:
        new={p:(BACK/p.name).read_bytes() for p in paths}
        ensure(all(build(p.name,new[p])==old[p] for p in paths),'Files changed')
    else:
        if all(b'/wall-cloud' in x for x in old.values()):return print('Already installed')
        ensure(not BACK.exists() and not any(b'/wall-cloud' in x for x in old.values()),'Check existing backup')
        new={p:build(p.name,v) for p,v in old.items()}
    if mode=='--check':return print('Cloud restore patch compatible')
    if input(('Rollback' if undo else 'Install')+' and restart nvt? Type YES: ')!='YES':return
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
