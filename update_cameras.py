"""NVT Camera Wall 1.0 - TX3 UI3. sudo python3 -I update_cameras.py [--check|--rollback]"""
import os,sys,time,json,hashlib,stat,subprocess,tempfile,ssl,http.client,fcntl,ast
from pathlib import Path
ROOT=Path('/opt/nvt')
BACK=Path('/root/nvt-camera-wall')
DROP=Path('/etc/systemd/system/nvt.service.d/95-camera-wall.conf')
META=ROOT/'ezviz.json'
SERVICES=['nvt.service','nvt-admin.service']
def ensure(cond,msg):
    if not cond:raise RuntimeError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
# RTSP credentials go over a private pipe, never via process arguments or HTTP replies.
DECODER=r"""
import av,sys,json,time,struct
av.logging.set_level(getattr(av.logging,'PANIC',0))
url,large,once=json.loads(sys.stdin.buffer.readline())
with av.open(url,options={'rtsp_transport':'tcp','allowed_media_types':'video'},timeout=(5,6)) as src:
    stream=src.streams.video[0]
    stream.thread_count=1
    enc=None
    due=0
    for frame in src.decode(stream):
        if time.monotonic()<due:continue
        due=time.monotonic()+(0.35 if large else 0.85)
        if enc is None:
            enc=av.CodecContext.create('mjpeg','w')
            enc.width=min(frame.width,960 if large else 480)//2*2
            enc.height=max(2,int(frame.height*enc.width/frame.width)//2*2)
            enc.pix_fmt='yuvj420p'
            from fractions import Fraction
            enc.time_base=Fraction(1,10)
            enc.thread_count=1
            enc.open()
        f=frame.reformat(width=enc.width,height=enc.height,format=enc.pix_fmt)
        f.pts=None
        for packet in enc.encode(f):
            data=bytes(packet)
            if len(data)>1000000:continue
            if not once:sys.stdout.buffer.write(struct.pack('!I',len(data)))
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()
            if once:sys.exit(0)
"""
COMMON=r"""
EZIDS=('c1c','cam2','cam3','cam4')
def ezkey(url):
    return hashlib.sha256(url.encode()).hexdigest()
def grants(u,paths,meta):
    allowed=u.get('camKeys',{'c1c':meta['initial']} if u.get('camera') else {})
    return [k for k in EZIDS if k in paths and allowed.get(k)==ezkey(paths[k])]
"""
AHELP=COMMON+r"""
EZMETA=ROOT/'ezviz.json'
def ezmeta():return obj(EZMETA)
def ezlabels():
    m=ezmeta()
    return {k:m.get('names',{}).get(k,k.upper()) for k in cameras()}
"""
LHELP=COMMON+r"""
def ezload():
    folder=Path(os.environ['CREDENTIALS_DIRECTORY'])
    paths=json.loads((folder/'cams').read_bytes())['paths']
    return {k:paths[k]['source'] for k in EZIDS if k in paths},json.loads((folder/'ezmeta').read_bytes())
def ezrights(u):
    paths,m=ezload()
    keys=grants(u,paths,m)
    door=m.get('door','c1c')
    if door not in paths:door='c1c'
    return dict(u,camera=door in keys,door=door,camlist={k:m.get('names',{}).get(k,k.upper()) for k in keys})
def ezpref(u):return SESSION.parent/('cam-view-'+u['uid']+'.json')
def ezorder(u):
    try:order=json.loads(ezpref(u).read_text())
    except (OSError,ValueError):order=list(u['camlist'])
    return [k for k in order if k in u['camlist']]
_ezjobs={}
async def ezdecode(key,slot,large):
    urls,_=ezload()
    url=urls[key]
    sub=re.sub(r'(?i)(/streaming/channels/)101$',r'\g<1>102',url)
    options=[sub,url] if not large and sub!=url else [url]
    try:
        for src in options:
            proc=None
            try:
                proc=await asyncio.create_subprocess_exec(sys.executable,'-I','-c',EZDEC,
                    stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
                proc.stdin.write(json.dumps([src,large,False]).encode()+b'\n')
                await proc.stdin.drain()
                proc.stdin.close()
                while time.monotonic()-slot['seen']<5:
                    header=await asyncio.wait_for(proc.stdout.readexactly(4),8)
                    n=int.from_bytes(header,'big')
                    if not 0<n<=1000000:raise ValueError
                    buf=await asyncio.wait_for(proc.stdout.readexactly(n),4)
                    slot['frame']=(time.monotonic(),buf)
                    slot['ready'].set()
                return
            except (OSError,asyncio.IncompleteReadError,asyncio.TimeoutError,ValueError):pass
            finally:
                if proc is not None and proc.returncode is None:
                    try:proc.kill()
                    except ProcessLookupError:pass
                    await proc.communicate()
    finally:
        slot['ready'].set()
        slot['ended']=time.monotonic()
async def ezframe(k,large):
    now=time.monotonic()
    slot=_ezjobs.get(k)
    if slot and not slot['task'].done() and slot['large']!=large and now-slot['seen']>0.23 and now-slot['started']>3:
        if large or now-slot.get('lastLarge',0)>3:
            slot['task'].cancel()
            slot=None
    if slot and slot['task'].done() and now-slot.get('ended',0)<3:raise web.HTTPServiceUnavailable()
    if not slot or slot['task'].done():
        slot=_ezjobs[k]=dict(seen=now,started=now,ready=asyncio.Event(),large=large)
        slot['task']=asyncio.create_task(ezdecode(k,slot,large))
    slot['seen']=now
    if large:slot['lastLarge']=now
    try:await asyncio.wait_for(slot['ready'].wait(),12)
    except asyncio.TimeoutError:raise web.HTTPServiceUnavailable()
    at,img=slot.get('frame',(0,None))
    if not img or time.monotonic()-at>6:raise web.HTTPServiceUnavailable()
    return web.Response(body=img,content_type='image/jpeg',headers=HEAD22)
"""
ROUTES="""        if path=='/cam-wall':
            if post:
                if req.headers.get('X-Account')!=u['uid'] or req.content_type!='application/json' or (req.content_length or 0)>256:raise web.HTTPForbidden()
                try:order=json.loads(await req.read())
                except ValueError:raise web.HTTPBadRequest()
                if type(order)!=list or len(order)>4 or not all(type(k)==str and k in u['camlist'] for k in order) or len(set(order))!=len(order):raise web.HTTPForbidden()
                with tempfile.NamedTemporaryFile(dir=SESSION.parent,delete=False) as f:
                    f.write(json.dumps(order).encode())
                os.replace(f.name,ezpref(u))
            return result(cams=u['camlist'],order=ezorder(u),door=u['door'] if u['camera'] else None)
        if path=='/cam-frame' or (path=='/camera.jpg' and u['door']!='c1c'):
            k=req.query.get('id') if path=='/cam-frame' else u['door']
            if post or k not in u['camlist']:raise web.HTTPForbidden()
            response=await ezframe(k,req.query.get('big')=='1')
            fresh=member22(token,database22(),host)
            if not fresh or k not in fresh['camlist']:raise web.HTTPForbidden()
            return response
"""
WALL=r"""
var ezPanel,ezGen=0;
function ezClose(){
 ezGen++;if(ezPanel){ezPanel.remove();ezPanel=null}
}
function ezShow(){
 if(ezPanel||document.hidden)return;
 var root=ezPanel=document.createElement('div'),cams={},order=[],size=4,offset=0,big='';
 root.id='ezPanel';root.style.cssText='position:fixed;inset:0;z-index:99990;background:#091421;color:#f3f9ff;display:flex;flex-direction:column;padding:10px;box-sizing:border-box;overflow:auto';
 document.body.appendChild(root);
 function add(p,tag,text,fn){var e=document.createElement(tag);e.textContent=text;p.appendChild(e);if(fn)e.onclick=fn;return e}
 function btn(p,text,fn){var b=add(p,'button',text,fn);b.type='button';b.style.cssText='color:#dcfff6;background:#19394a;border-radius:12px;border:0;padding:10px 14px;min-height:42px';return b}
 function bar(){var a=add(root,'div','');a.style.cssText='display:flex;gap:7px;flex-wrap:wrap;align-items:center;margin-bottom:8px';return a}
 function request(arr){
 var opts=arr?{method:'POST',headers:{'Content-Type':'application/json','X-Account':person22.uid},body:JSON.stringify(arr)}:{cache:'no-store'};
 return fetch('/cam-wall',opts).then(function(r){if(!r.ok)throw Error();return r.json()}).then(function(d){
 if(ezPanel!==root)return;cams=d.cams;order=d.order;offset=0;big='';paint()
 }).catch(function(){if(ezPanel===root){ezClose();alert('Không thể tải danh sách. Kiểm tra quyền hoặc đăng nhập lại.')}})
 }
 function choose(){
 ezGen++;root.textContent='';var a=bar(),draft=order.slice();
 add(a,'b','Camera của '+person22.name);
 btn(a,'Lưu',function(){request(draft)});btn(a,'Hủy',paint);
 add(root,'p','Chọn camera theo thứ tự muốn xem. Thay đổi chỉ áp dụng cho tài khoản này.');
 var box=add(root,'div','');
 function redraw(){box.textContent='';draft.concat(Object.keys(cams).filter(function(k){return draft.indexOf(k)<0})).forEach(function(k){
 var row=add(box,'div',''),idx=draft.indexOf(k);row.style.cssText='padding:12px;border-bottom:1px solid #284255;display:flex;gap:10px';
 btn(row,(idx<0?'＋ Thêm':(idx+1)+' · Bỏ')+' · '+cams[k],function(){if(idx<0)draft.push(k);else draft.splice(idx,1);redraw()});
 if(idx>0)btn(row,'↑ Lên',function(){draft.splice(idx,1);draft.splice(idx-1,0,k);redraw()})
 })}redraw()
 }
 function paint(){
 var gen=++ezGen;root.textContent='';var a=bar();
 btn(a,big?'‹ Trở lại':'‹ Dashboard',function(){if(big){big='';paint()}else ezClose()});
 if(!big){
 [1,2,4].forEach(function(n){var b=btn(a,n+' ô',function(){size=n;offset=0;paint()});if(n===size)b.style.background='#11766b'});
 if(order.length>size)btn(a,'Tiếp ›',function(){offset=offset+size>=order.length?0:offset+size;paint()});
 btn(a,'Chọn & sắp xếp',choose)
 }
 if(!order.length){add(root,'p','Chọn camera để thêm vào màn hình.');return}
 var list=big?[big]:order.slice(offset,offset+size),grid=add(root,'div','');
 grid.style.cssText='display:grid;flex:1;min-height:180px;gap:8px;grid-auto-rows:minmax(0,1fr);grid-template-columns:repeat('+(list.length>1&&(innerWidth>innerHeight||list.length>2)?2:1)+',minmax(0,1fr))';
 list.forEach(function(k){
 var tile=add(grid,'div','',function(){big=big?'':k;paint()});tile.style.cssText='position:relative;background:#03090e;overflow:hidden;border-radius:13px;cursor:pointer';
 var label=add(tile,'b',cams[k]+' · Đang kết nối…');label.style.cssText='position:absolute;z-index:2;top:8px;left:8px;background:#0b2136dd;color:#fff;padding:7px 12px;border-radius:9px';
 var pic=add(tile,'img','');pic.alt=cams[k];pic.style.cssText='width:100%;height:100%;object-fit:contain';
 function tick(){
 if(ezGen!==gen||document.hidden)return;
 var img=new Image();
 img.onload=function(){if(ezGen!==gen)return;label.textContent=cams[k];img.style.cssText=pic.style.cssText;img.alt=cams[k];tile.replaceChild(img,pic);pic=img;setTimeout(tick,list.length===1?380:1050)};
 img.onerror=function(){if(ezGen!==gen)return;pic.removeAttribute('src');label.textContent=cams[k]+' · Không có hình, đang thử lại';setTimeout(tick,4500)};
 img.src='/cam-frame?id='+k+'&big='+(list.length===1?'1':'0')+'&t='+Date.now()
 }tick()
 })
 }
 btn(bar(),'‹ Dashboard',ezClose);request()
}
window.addEventListener('pagehide',ezClose);
document.addEventListener('visibilitychange',function(){if(document.hidden)ezClose()});
"""
FORM="""<details open><summary>EZVIZ · Thiết lập nguồn</summary>
<label>Tên hiển thị<input id="ezName" maxlength="40" placeholder="Ví dụ – Sân trước"></label>
<label>Model<select id="ezModel"><option>C1C</option><option>H1C</option><option>C6N</option><option>H6C</option><option>Khác</option></select></label>
<label>IPv4 nội bộ<input id="ezIP" placeholder="192.168.1.20"></label>
<label>Cổng RTSP<input id="ezPort" type="number" value="554" min="1" max="65535"></label>
<label>Tài khoản camera<input id="ezUser" value="admin" autocomplete="off"></label>
<label>Mã xác minh hoặc mật khẩu RTSP<input id="ezPass" type="password" autocomplete="new-password"></label>
<label>Luồng<select id="ezStream"><option value="/Streaming/Channels/101">Chính 101 · thử 102 khi xem lưới</option><option value="/Streaming/Channels/102">Phụ 102</option><option value="/">Mặc định /</option><option value="custom">Nhập URL bên dưới</option></select></label>
<button type="button" class="alt" id="ezTest">Xem thử</button><p id="ezNote"></p><img id="ezPic" hidden style="width:100%;max-width:480px;border-radius:12px" alt="Ảnh thử">
</details><label>Camera khi có chuông trên Dashboard tài khoản<select id="ezDoor"></select></label>
<button class="alt" id="ezSet">Lưu camera chuông</button><p>Đổi nguồn cần cấp lại quyền cho camera đó. Không chia sẻ mật khẩu hệ thống hoặc đường dẫn HLS cho tài khoản gia đình.</p>"""
AJS=r"""
var ezData={names:{},door:'c1c'},ezKeys=['c1c','cam2','cam3','cam4'];
function ezList(m){
 if(!m||JSON.stringify(m)===JSON.stringify(ezData))return;
 ezData=m;el('ezDoor').textContent='';
 ezKeys.forEach(function(k,i){
 var text=k.toUpperCase()+' · '+(m.names[k]||'Trống');
 el('cam').options[i].textContent=text;el('ezL'+k).textContent=text+(k===m.door?' · Chuông':'');
 el('ez'+k).disabled=!m.names[k];if(m.names[k])el('ezDoor').add(new Option(text,k))
 });el('ezDoor').value=m.door
}
function ezReset(){
 el('ezName').value='';el('ezIP').value='';el('ezPass').value='';el('source').value='';el('ezPic').hidden=true;el('ezPic').removeAttribute('src');el('ezNote').textContent='';
 el('ezModel').selectedIndex=el('cam').selectedIndex;el('ezStream').selectedIndex=0
}
function ezURL(){
 if(el('source').value.trim())return el('source').value.trim();
 var ip=el('ezIP').value.trim(),port=Number(el('ezPort').value),kind=el('ezStream').value;
 if(kind==='custom'||!ip||!el('ezUser').value||!el('ezPass').value||!Number.isInteger(port)||port<1||port>65535)throw Error('Kiểm tra IP, cổng và mã camera hoặc nhập URL RTSP đầy đủ.');
 return 'rtsp://'+encodeURIComponent(el('ezUser').value)+':'+encodeURIComponent(el('ezPass').value)+'@'+ip+':'+port+kind
}
el('ezTest').onclick=function(){try{el('ezPic').hidden=true;el('ezNote').textContent='Đang thử…';run('eztest',{source:ezURL()})}catch(e){el('ezNote').textContent=e.message}};
el('ezSet').onclick=function(){if(confirm('Chuyển camera chuông? Dịch vụ NVT sẽ khởi động lại.'))run('ezdoor',{slot:el('ezDoor').value})};
"""
def build(name,b):
    s=b.decode()
    def change(a,z):
        nonlocal s
        ensure(s.count(a)==1,'Không khớp '+name+': '+a[:58])
        s=s.replace(a,z)
    common='EZDEC='+repr(DECODER)+'\n'
    if name=='lan.py':
        ensure('openNavUI3' in s,'Cần UI3 Menu')
        change("def database22():",common+'import tempfile\n'+LHELP+'\ndef database22():')
        change("return dict(u,name=record['name'])","return ezrights(dict(u,name=record['name']))")
        change("        if path=='/me' and not post:",ROUTES+"        if path=='/me' and not post:")
        change("camera=u['camera'],saved=record","camera=u['camera'],wall=bool(u['camlist']),saved=record")
        change("    ui_script=SCRIPT22\n","    ui_script=SCRIPT22+"+repr(WALL)+"\n")
        change('nav.hidden=!pages20.length||editing;', 'nav.hidden=(!pages20.length&&!(typeof person22!=="undefined"&&person22.wall))||editing;')
        change(' var b=nav.children[active20];',""" if(typeof person22!=='undefined'&&person22.wall){var ez=document.createElement('button');ez.textContent='Camera · Lưới';ez.onclick=ezShow;nav.appendChild(ez)}
 var b=nav.children[active20];""")
        change("    script=ui_script.replace(", """    if modern:
        ui_script=ui_script.replace('<button id="navProfile3">','<button id="ezNav">Camera · Lưới</button><button id="navProfile3">').replace(" $('navClose3').onclick=closeBox;", " $('ezNav').hidden=!person22.wall;$('ezNav').onclick=function(){closeBox();ezShow()}; $('navClose3').onclick=closeBox;")
    script=ui_script.replace(""")
        change("if(!person22.camera)return msg('Chưa có quyền camera.');","if(bell)ezClose();if(!person22.camera)return msg('Chưa có quyền camera.');")
        change("        if path=='/admin' and req.method=='GET':","""        if path=='/api/eztest' and req.method=='POST' and req.remote==ip and not member:
            if (req.content_length or 0)>4096:raise web.HTTPBadRequest()
            source=await req.text()
            import ipaddress
            from urllib.parse import urlsplit
            uz=urlsplit(source)
            if uz.scheme!='rtsp' or not any(ipaddress.IPv4Address(uz.hostname) in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):raise web.HTTPForbidden()
            proc=await asyncio.create_subprocess_exec(sys.executable,'-I','-c',EZDEC,stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
            try:
                img,_=await asyncio.wait_for(proc.communicate(json.dumps([source,False,True]).encode()),12)
                if not img.startswith(b'\\xff\\xd8'):raise web.HTTPBadGateway()
                return web.Response(body=img,content_type='image/jpeg',headers=common)
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.communicate()
        if path=='/admin' and req.method=='GET':""")
    else:
        change('<h3>Phiên đăng nhập</h3>','<h3>Phiên đăng nhập</h3><p>iPad dùng chung · Tạo tài khoản riêng, chọn từng kênh và camera. Trên iPad, vào Menu → Tài khoản để xem tên đăng nhập. Safari có thể hiển thị là Macintosh.</p>')
        change('def cameras():',AHELP+'\ndef cameras():')
        change('rows.append(dict(name=username,**','rows.append(dict(name=username,camIds=grants(user,cameras(),ezmeta()),**')
        change("            u.update(epoch=secrets.token_hex(16),edit=d['edit'],camera=d['camera'],","""            selected=d.get('camIds')
            sources=cameras()
            if type(selected)!=list or len(selected)>4 or not all(type(k)==str and k in sources for k in selected):
                raise ValueError('Dùng giao diện Admin mới để chọn từng camera.')
            u['camKeys']={k:ezkey(sources[k]) for k in selected}
            u.update(epoch=secrets.token_hex(16),edit=d['edit'],camera='c1c' in selected,""")
        change("cameras=list(cameras()),caller=req.remote","cameras=list(cameras()),ez=dict(names=ezlabels(),door=ezmeta()['door']),caller=req.remote")
        change("                elif action=='camera':","""                elif action=='eztest':
                    validate(dict(session=None,source=d['source']))
                    async with ClientSession(timeout=ClientTimeout(total=16)) as client:
                        async with client.post('http://'+ip+':8080/api/eztest',auth=BasicAuth('admin',password),data=d['source'],allow_redirects=False) as r:
                            if r.status!=200:return reply(400,error='Không có hình. Kiểm tra RTSP, IP, mật khẩu và luồng 101/102.')
                            return reply(picture=base64.b64encode(await r.read()).decode())
                elif action=='ezdoor':
                    m=ezmeta()
                    if d['slot'] not in cameras():raise ValueError
                    m['door']=d['slot']
                    await asyncio.to_thread(install_changes,{EZMETA:json.dumps(m).encode()},['nvt'],ip)
                elif action=='camera':""")
        change("""                    services=['nvt-camera','nvt'] if name=='c1c' else ['nvt-camera']
                    await asyncio.to_thread(install_changes,{CAM:config},services,ip)""","""                    m=ezmeta()
                    label=d.get('label','').strip()
                    if len(label)>40 or (label and not label.isprintable()):raise ValueError
                    if name not in paths:
                        m['names'].pop(name,None)
                        if m['door']==name:m['door']='c1c'
                    elif label:m['names'][name]=label
                    await asyncio.to_thread(install_changes,{CAM:config,EZMETA:json.dumps(m).encode()},['nvt-camera','nvt'],ip)""")
        change("default-src 'none'; connect-src", "default-src 'none'; img-src data:; connect-src")
        boxes='<fieldset><legend>Quyền xem từng camera</legend>'+''.join('<label><input type="checkbox" id="ez'+k+'" style="width:auto"><span id="ezL'+k+'">'+k+'</span></label>' for k in ('c1c','cam2','cam3','cam4'))+'</fieldset>'
        pairs=[('<label><input type="checkbox" id="cam22" style="width:auto"> Xem camera và chuông</label>',boxes),
            ("el('cam22').checked=!!(u&&u.camera);","ezKeys.forEach(function(k){el('ez'+k).checked=!!(u&&u.camIds.indexOf(k)>=0)});"),
            ("(u.camera?' · Camera':'')","(u.camIds.length?' · '+u.camIds.map(k=>ezData.names[k]||k).join(', '):' · Không xem camera')"),
            ("camera:el('cam22').checked","camera:el('ezc1c').checked,camIds:ezKeys.filter(k=>!el('ez'+k).disabled&&el('ez'+k).checked)"),
            ("var allowed22=[];",AJS+"\nvar allowed22=[];"),
            ('Chọn vị trí rồi nhập URL RTSP đầy đủ để thêm hoặc thay camera. Chuông cửa dùng C1C. Camera bổ sung xem qua HLS.','Chọn vị trí rồi điền thông tin EZVIZ hoặc dán URL RTSP. Xem thử trước khi lưu.'),
            ('<label>RTSP · IPv4 nội bộ',FORM+'<label>URL RTSP thủ công · ưu tiên khi có giá trị'),
            ("el('cam').onchange=function(){","el('cam').onchange=function(){ezReset();"),
            ("if(action==='account'){if(d.caps)","""if(action==='eztest'){el('ezPic').src='data:image/jpeg;base64,'+d.picture;el('ezPic').hidden=false;el('ezNote').textContent='Có hình. Bấm Lưu camera để áp dụng.';el('note').textContent='Xem thử thành công';return}
 if(action==='camera'||action==='ezdoor'){ezReset();setTimeout(function(){run('status')},300)}
 if(action==='account'){if(d.caps)"""),
            ("function setCamera(remove){if(confirm(","function setCamera(remove){var url='';try{if(!remove)url=ezURL()}catch(e){el('ezNote').textContent=e.message;return}if(confirm("),
            ("remove:remove,source:el('source').value.trim()","remove:remove,source:url,label:el('ezName').value.trim()||el('ezModel').value"),
            ("và khởi động lại dịch vụ camera?","và khởi động lại Camera cùng Dashboard?")]
        # Keep Admin UI extensions intact.
        for a,z in pairs:
            if a in ('var allowed22=[];',):
                change(a,z)
            else:
                idx=s.index('HTML3=HTML.replace')
                ensure(s[:idx].count(a)==1,'Admin HTML mismatch: '+a)
                s=s[:idx].replace(a,z)+s[idx:]
        change('def setup(identifier):',"HTML3=HTML3.replace('function draw(d){','function draw(d){ezList(d.ez);').replace('function logout(){','function logout(){ezReset();')\n\ndef setup(identifier):")
        change("if(!r.ok)throw Error((await r.json()).error||'Yêu cầu thất bại');","if(!r.ok){if(action==='eztest')el('ezNote').textContent='Không có hình. Kiểm tra RTSP, IP, mã và luồng.';throw Error((await r.json()).error||'Yêu cầu thất bại')}")
    ensure(len(s.encode())<131072,'File too large')
    compile(s,name,'exec')
    return s.encode()
CRED=b'[Service]\nLoadCredential=cams:/opt/nvt/nvt-camera.json\nLoadCredential=ezmeta:/opt/nvt/ezviz.json\n'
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
    ensure(a==200 and b'n3menu' in h and (b'ezTest' in h)==installed,'Admin check failed')
    a,h=probe(ip,8446,'/')
    ensure(a==200 and b'id="login"' in h,'Dashboard check failed')
    ensure(probe(ip,8446,'/cam-wall')[0]==401,'Account check failed')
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
def run(mode):
    files=[ROOT/'admin.py',ROOT/'lan.py']
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    for p in files:
        ensure(p.resolve()==p and p.is_file() and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Unsafe file '+p.name)
    old={p:p.read_bytes() for p in files}
    perms={p:stat.S_IMODE(p.stat().st_mode) for p in files}
    undo=mode=='--rollback'
    if undo:
        ensure(DROP.read_bytes()==CRED,'Credentials config changed')
        after={p:(BACK/p.name).read_bytes() for p in files}
        ensure(all(build(p.name,b)==old[p] for p,b in after.items()),'Sources changed, rollback blocked')
        meta=META.read_bytes()
    else:
        ensure(not any(os.path.lexists(p) for p in (DROP,META,BACK/'admin.py')),'Already installed or old backup present')
        ensure(DROP.parent.is_dir(),'Missing nvt.service.d')
        after={p:build(p.name,b) for p,b in old.items()}
        paths=json.loads((ROOT/'nvt-camera.json').read_bytes())['paths']
        meta=json.dumps(dict(initial=sha(paths['c1c']['source'].encode()),door='c1c',names={'c1c':'C1C · Camera cổng'})).encode()
        subprocess.run(['/usr/bin/python3','-I','-c',"import av;av.CodecContext.create('mjpeg','w')"],check=True)
        health(ip,False)
        if mode=='--check':
            print('NVT CAM CHECK OK')
            return
    ensure(input('Restart NVT and Admin. Type YES: ').strip()=='YES','Cancelled')
    ensure(all(p.read_bytes()==old[p] for p in files),'Files changed')
    if not undo:
        for p,b in old.items():put(BACK/p.name,b)
        os.sync()
    try:
        if undo:
            DROP.unlink()
            META.unlink()
        else:
            put(META,meta)
            put(DROP,CRED,0o644)
        for p,b in after.items():put(p,b,perms[p])
        restart(ip,not undo)
    except BaseException:
        for p,b in old.items():put(p,b,perms[p])
        if undo:
            put(META,meta)
            put(DROP,CRED,0o644)
        else:
            META.unlink(missing_ok=True)
            DROP.unlink(missing_ok=True)
        restart(ip,undo)
        if not undo:BACK.rename(BACK.with_name(BACK.name+'-failed-'+str(time.time_ns())))
        raise
    if undo:
        BACK.rename(BACK.with_name(BACK.name+'-undo-'+str(time.time_ns())))
    print('NVT CAM ROLLBACK OK' if undo else 'NVT CAM OK')
if __name__=='__main__':
    ensure(os.geteuid()==0 and sys.argv[1:] in ([],['--check'],['--rollback']),'sudo python3 -I update_cameras.py [--check|--rollback]')
    os.umask(0o077)
    BACK.mkdir(exist_ok=True,mode=0o700)
    lock=Path('/root/nvt-ops/lock')
    with (lock if lock.exists() else BACK/'lock').open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(sys.argv[1] if len(sys.argv)>1 else '')
