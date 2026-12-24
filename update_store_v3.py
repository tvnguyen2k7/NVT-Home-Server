"""NVT Store 3.0 for 2.1. Docker Hub/GHCR, GitHub and local JSON catalogues."""
import os,sys,stat,subprocess,time,tempfile,fcntl
from pathlib import Path
TARGET=Path('/opt/nvt/admin.py')
BACK=Path('/root/nvt-store-v3')
UNITS=Path('/etc/systemd/system')
WORK=Path('/usr/local/sbin/nvt-catalog-v3')
COMMON=r"""
CUSTOM_PATH=Path('/opt/nvt/catalog-v3.json')
def check_item(x):
    if type(x)!=dict or set(x)!={'id','title','image','port','target','data'}:
        raise ValueError('Cần id, title, image, port, target, data.')
    if not all(type(x[k])==str for k in ('id','title','image','data')):
        raise ValueError('Sai kiểu dữ liệu.')
    if not re.fullmatch(r'[a-z][a-z0-9-]{1,27}',x['id']) or not x['title'].strip() or len(x['title'])>60 or not x['title'].isprintable():
        raise ValueError('ID từ 2–28 ký tự, bắt đầu bằng chữ thường. Tên tối đa 60 ký tự.')
    if len(x['image'])>160 or not re.fullmatch(r'(?:(?:ghcr\.io|docker\.io)/)?[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_.-]*:[A-Za-z0-9_][A-Za-z0-9_.-]*',x['image']):
        raise ValueError('Dùng namespace/image:tag hoặc ghcr.io/namespace/image:tag.')
    if any(type(x[k])!=int or not lo<=x[k]<=65535 for k,lo in [('port',1024),('target',1)]):
        raise ValueError('Cổng TX3 từ 1024 đến 65535. Cổng ứng dụng từ 1 đến 65535.')
    if x['port'] in (8080,8445,8446,19999,1880,1984,3000,3001,8081):
        raise ValueError('Cổng đã dành cho dịch vụ khác.')
    if x['data'] and (len(x['data'])>100 or not re.fullmatch(r'(/[a-zA-Z0-9_-]+)+',x['data'])):
        raise ValueError('Đường dẫn trong container không hợp lệ.')
    return x
def read_custom():
    if not CUSTOM_PATH.exists():return {}
    return {'nvtx-'+x['id']:x for x in map(check_item,json.loads(CUSTOM_PATH.read_text()))}
"""
WORKER=r"""
import subprocess as sp,os,sys,json,re,shutil,socket,platform,tempfile
from pathlib import Path
"""+COMMON+r"""
op,k=sys.argv[1:]
x=read_custom()[k]
root=Path('/var/lib/nvt-addons')
root.mkdir(exist_ok=True,mode=0o755)
image=root/k
unit='nvt-extra@'+k+'.service'
docker='/usr/bin/docker'
def save(p,s):
    with tempfile.NamedTemporaryFile(dir=root,mode='w',delete=False) as f:f.write(s+'\n')
    os.replace(f.name,p)
def call(*args):
    sp.run(args,check=True)
if op=='run':
    ident=image.read_text().strip()
    if not re.fullmatch('sha256:[0-9a-f]{64}',ident):raise ValueError
    args=[docker,'run','--rm','--pull=never','--name',k,'--security-opt=no-new-privileges','--pids-limit=256','--log-opt','max-size=5m','--log-opt','max-file=2','-p','127.0.0.1:%d:%d'%(x['port'],x['target'])]
    if x['data']:args+=['-v',k+'-data:'+x['data']]
    os.execv(docker,args+[ident])
def main():
    if op in ('auto','manual'):
        if not image.is_file():raise ValueError('Chưa cài')
        return call('systemctl','enable' if op=='auto' else 'disable',unit)
    if op=='remove':
        call('systemctl','disable','--now',unit)
        image.unlink()
        return
    if op not in ('install','update') or image.exists()!=(op=='update'):raise ValueError('Làm mới trạng thái')
    if sp.run(['systemctl','is-active','--quiet',unit]).returncode==0:raise ValueError('Dừng trước khi cập nhật')
    if platform.machine() not in ('aarch64','arm64'):raise ValueError('Cần ARM64')
    if shutil.disk_usage('/var').free<1536*1048576:raise ValueError('Cần 1,5 GiB trống trên /var')
    if int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))<196608:raise ValueError('Cần 192 MiB RAM khả dụng')
    with socket.socket() as s:
        try:s.bind(('127.0.0.1',x['port']))
        except OSError:raise ValueError('Cổng TX3 đang bận')
    if not Path(docker).exists():
        call('apt-get','update')
        call('apt-get','-y','--no-remove','--no-install-recommends','install','docker.io')
    call('systemctl','start','docker.service')
    call(docker,'pull','--platform','linux/arm64',x['image'])
    arch,ident=sp.check_output([docker,'image','inspect','--format','{{.Architecture}} {{.Id}}',x['image']],text=True).split()
    if arch!='arm64' or not re.fullmatch('sha256:[0-9a-f]{64}',ident):raise ValueError('Ảnh không tương thích')
    save(image,ident)
log=root/(k+'.log')
save(log,'Đang xử lý '+op)
try:main()
except Exception as e:
    save(log,str(e) if isinstance(e,ValueError) else 'Lỗi · sudo journalctl -u nvt-extra-'+op+'@'+k+' -n 40')
    raise
save(log,'Hoàn thành '+op)
"""
def units():
    files={WORK:WORKER.encode(),UNITS/'nvt-extra@.service':f"""[Unit]
Requires=docker.service
After=docker.service
ConditionPathExists=/var/lib/nvt-addons/%i
[Service]
ExecStart=/usr/bin/python3 -I {WORK} run %i
ExecStop=/usr/bin/docker stop %i
TimeoutStopSec=45
[Install]
WantedBy=multi-user.target
""".encode()}
    for op in ('auto','manual','install','update','remove'):
        files[UNITS/('nvt-extra-'+op+'@.service')]=f"""[Service]
Type=oneshot
Environment=DEBIAN_FRONTEND=noninteractive
TimeoutStartSec=infinity
ExecStart=/usr/bin/python3 -I {WORK} {op} %i
""".encode()
    return files
HELP=COMMON+r"""
CUSTOM=read_custom()
def sync_custom(items):
    for k in CUSTOM:
        CATALOG.pop(k,None)
        BOX.pop(k,None)
    CUSTOM.clear()
    CUSTOM.update(items)
    for k,x in items.items():
        CATALOG[k]=(x['title'],'Docker cá nhân · '+x['id'],None)
        BOX[k]=(x['image'],x['port'],x['target'],[],('Volume '+k+'-data → '+x['data']) if x['data'] else 'Không có volume. Dữ liệu có thể mất khi dừng.')
sync_custom(dict(CUSTOM))
async def catalog_api(d):
    op=d.get('op')
    if op=='fetch':
        url=d['url'].strip()
        url=re.sub(r'^https://github.com/([\w.-]+/[\w.-]+)/blob/',r'https://raw.githubusercontent.com/\1/',url)
        if len(url)>512 or not re.fullmatch(r'https://raw\.githubusercontent\.com/[\w.-]+/[\w.-]+/[\w.-]+/[\w./-]+\.json',url) or '..' in url:
            raise ValueError('Dùng liên kết tệp JSON công khai trên GitHub.')
        async with ClientSession(timeout=ClientTimeout(total=12),cookie_jar=DummyCookieJar(),auto_decompress=False) as http:
            async with http.get(url,allow_redirects=False,headers={'Accept-Encoding':'identity'}) as response:
                if response.status!=200:raise ValueError('GitHub không trả về tệp JSON.')
                raw=bytearray()
                async for chunk in response.content.iter_chunked(4096):
                    raw.extend(chunk)
                    if len(raw)>65536:raise ValueError('Tệp quá 64 KiB.')
                data=json.loads(raw)
                if type(data)!=list or len(data)>64:raise ValueError('Danh mục phải là mảng tối đa 64 mục.')
                return dict(preview=list(map(check_item,data)))
    items=dict(CUSTOM)
    if op=='delete':
        k=d['id']
        if k not in items or managed(k):raise ValueError('Dừng và gỡ tiện ích trước khi xóa.')
        del items[k]
    elif op in ('add','edit'):
        x=check_item(d['item'])
        k='nvtx-'+x['id']
        if op=='edit':
            if k not in items or managed(k):raise ValueError('Gỡ trước khi sửa. Giữ nguyên ID để dùng lại volume.')
        elif k in items or len(items)>=32:raise ValueError('Trùng ID hoặc đã đủ 32 tiện ích cá nhân.')
        if any(a!=k and y['port']==x['port'] for a,y in items.items()):raise ValueError('Cổng đã dùng trong danh mục.')
        items[k]=x
    else:raise ValueError('Thao tác không hợp lệ.')
    write(CUSTOM_PATH,json.dumps(list(items.values())).encode())
    sync_custom(items)
    return dict(saved=True)

"""
API="""                if action=='catalog3':
                    if scenes.job and not scenes.job.done():return reply(409,error='Đang xử lý tiện ích.')
                    try:return reply(**await catalog_api(d))
                    except ValueError as err:return reply(400,error=str(err)[:180])
                    except Exception:return reply(400,error='Kiểm tra kết nối, định dạng JSON hoặc quyền ghi.')
"""
UI="""<details id="cat3"><summary>＋ Thêm tiện ích · Docker / GitHub / JSON</summary>
<p>Chỉ dùng ảnh tin cậy. Hỗ trợ ứng dụng web ARM64 có một cổng TCP, không cần quyền đặc biệt.</p>
<div class="c3grid"><label>ID<input id="c3id" placeholder="uptime-kuma"></label><label>Tên hiển thị<input id="c3title" placeholder="Uptime Kuma"></label>
<label>Docker Hub / GHCR<input id="c3image" placeholder="louislam/uptime-kuma:2"></label>
<label>Cổng trên TX3<input id="c3port" type="number" placeholder="3101"></label><label>Cổng ứng dụng<input id="c3target" type="number" placeholder="3001"></label>
<label>Thư mục trong container<input id="c3data" placeholder="/app/data"></label></div>
<button type="button" id="c3save">Thêm vào kho</button> <button class="alt" type="button" id="c3clear">Nhập mới</button>
<p>Nguồn GitHub · dán liên kết tệp JSON hoặc chọn tệp trên máy</p>
<input id="c3url" value="https://github.com/tvnguyen2k7/NVT-Home-Server/blob/main/addons/catalog.json">
<select id="c3sources" aria-label="Nguồn đã lưu"></select>
<button type="button" id="c3fetch">Xem danh mục</button>
<button type="button" class="alt" id="c3remember">Lưu nguồn trên trình duyệt</button>
<button type="button" class="alt" id="c3forget">Bỏ nguồn</button> <button class="alt" type="button" id="c3export">Xuất JSON cá nhân</button>
<input id="c3file" type="file" accept=".json"><div id="c3pick"></div><p role="status" id="c3note"></p></details>"""
CSS="""#cat3{padding:15px;border-radius:14px;background:#112535;margin-bottom:14px}#cat3 summary{cursor:pointer;color:#62e9ca;font-weight:700}.c3grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(210px,100%),1fr));gap:10px}#cat3 input{display:block;box-sizing:border-box;width:100%;min-width:0}#cat3 button{margin:6px 5px 4px 0}#c3note{color:#ffdb92}#store115 code{overflow-wrap:anywhere}"""
JS=r"""
var keys3=['id','title','image','port','target','data'];
function fill3(x,edit){
 keys3.forEach(function(k){el('c3'+k).value=x[k]||''});
 el('c3id').disabled=!!edit;el('c3save').textContent=edit?'Lưu thay đổi':'Thêm vào kho';
 el('cat3').open=true;el('cat3').scrollIntoView({block:'start'});
}
function preview3(a){
 var p=el('c3pick');p.textContent='';
 if(!Array.isArray(a)||a.length>64)throw Error('Cần danh mục JSON tối đa 64 mục.');
 a.forEach(function(x){if(!x||typeof x.image!=='string')throw Error('Thiếu image');
 add115(p,'button',x.title+' · '+x.image,function(){fill3(x,false)})});
 el('c3note').textContent=a.length+' mục · Chọn để xem và chỉnh trước khi thêm.'
}
el('c3save').onclick=function(){
 var x={};keys3.forEach(function(k){var v=el('c3'+k).value.trim();x[k]=['port','target'].includes(k)?Number(v):v});
 run('catalog3',{op:el('c3id').disabled?'edit':'add',item:x})
};
el('c3clear').onclick=function(){fill3({},false)};
var default3=el('c3url').value,urls3=[];
try{var stored3=JSON.parse(localStorage.getItem('nvt.catalog3')||'[]');if(Array.isArray(stored3))urls3=stored3.filter(x=>typeof x==='string').slice(0,16)}catch(e){}
function sources3(){
 var s=el('c3sources');s.textContent='';
 [default3].concat(urls3).forEach(function(u,i){add115(s,'option',i?u.split('/').slice(3).join('/'):'Kho NVT').value=u});
 s.value=el('c3url').value
}
function saveSources3(){
 try{localStorage.setItem('nvt.catalog3',JSON.stringify(urls3));el('c3note').textContent='Đã lưu nguồn trên trình duyệt này.'}catch(e){el('c3note').textContent='Không thể lưu trên trình duyệt.'}
 sources3()
}
sources3();el('c3sources').onchange=function(){el('c3url').value=this.value;el('c3pick').textContent=''};
el('c3remember').onclick=function(){
 var u=el('c3url').value.trim();
 if(!/^https:\/\/(github\.com|raw\.githubusercontent\.com)\/[\w./-]+\.json$/.test(u)||u.length>512){el('c3note').textContent='Nhập liên kết JSON công khai từ GitHub.';return}
 if(u!==default3&&!urls3.includes(u)&&urls3.length<16)urls3.push(u);saveSources3()
};
el('c3forget').onclick=function(){urls3=urls3.filter(x=>x!==el('c3url').value);el('c3url').value=default3;el('c3pick').textContent='';saveSources3()};
el('c3fetch').onclick=function(){run('catalog3',{op:'fetch',url:el('c3url').value})};
el('c3file').onchange=async function(){
 try{var f=this.files[0];if(!f)return;if(f.size>65536)throw Error('Tối đa 64 KiB');preview3(JSON.parse(await f.text()))}
 catch(e){el('c3note').textContent=e.message}finally{this.value=''}
};
el('c3export').onclick=function(){
 var a=document.createElement('a');a.download='nvt-addons.json';
 a.href=URL.createObjectURL(new Blob([JSON.stringify(storeRows.filter(t=>t.custom).map(t=>t.custom),null,2)],{type:'application/json'}));
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
};
"""
def patch(source):
    if 'def installed_store_packages' not in source or 'def catalog_api' in source:raise ValueError('Requires Store 2.1, or already upgraded')
    def change(a,b):
        nonlocal source
        if source.count(a)!=1:raise ValueError(a[:70])
        source=source.replace(a,b)
    change('def managed(k):',HELP+'def managed(k):')
    change('def svc(k):',"def svc(k):\n    if k in CUSTOM:return 'nvt-extra@'+k+'.service'")
    change("if k not in BOX and k not in MAP:continue","""if k in CUSTOM:
            t['custom']=CUSTOM[k]
            if not managed(k):t.update(state='missing',ops=[],auto=False)
        if k not in BOX and k not in MAP:continue""")
    change("        ctl(verb,svc(name))","""        ctl(verb,svc(name))
    elif name in CUSTOM:
        ctl('start','--no-block','nvt-extra-'+verb+'@'+name+'.service')
        for _ in range(1200):
            time.sleep(1)
            state=subprocess.check_output(['systemctl','show','-p','ActiveState','--value','nvt-extra-'+verb+'@'+name+'.service'],text=True,timeout=5).strip()
            if state=='inactive':return
            if state=='failed':raise ValueError
        raise TimeoutError""")
    change("                if action=='tool':",API+"                if action=='tool':")
    js=[('</style>',CSS+'</style>'),('<div id="storeBar">',UI+'<div id="storeBar">'),
        ('<option value="all">Tất cả</option>','<option value="all">Tất cả</option><option value="custom">Cá nhân</option>'),
        ('var storeRows=[]',JS+'var storeRows=[]'),
        ('var external=!t.apt',"""if(filter==='custom'&&!t.custom)return;
  var external=!t.apt"""),
        ('t.ops.forEach(function(op){',"""if(t.custom&&t.state==='missing'){
   add115(buttons,'button','Sửa',function(){fill3(t.custom,true)});
   add115(buttons,'button','Xóa khỏi kho',function(){if(confirm('Xóa '+t.title+' khỏi danh mục? Volume vẫn được giữ.'))run('catalog3',{op:'delete',id:t.id})})
  }
  if(t.custom&&t.version)add115(row,'code','sudo journalctl -u nvt-extra@'+t.id+' -n 40');
  t.ops.forEach(function(op){"""),
        ("if(action==='backup'){","""if(action==='catalog3'){
  el('note').textContent='Đã xử lý danh mục.';var result=await r.json();if(result.preview){preview3(result.preview);return}
  el('cat3').open=true;el('c3note').textContent='Đã lưu danh mục. Chọn Cài đặt để tải ảnh.';
  el('storeQuery').value='';el('storeFilter').value='custom';el('c3id').disabled=false;el('c3save').textContent='Thêm vào kho';
  keys3.forEach(k=>el('c3'+k).value='');setTimeout(()=>run('status'),50);return
 }
 if(action==='backup'){"""),
        ("catch(e){el('note').textContent=e.message}","catch(e){if(action==='catalog3'){el('cat3').open=true;el('c3note').textContent=e.message}el('note').textContent=e.message}"),
        ("function logout(){storeRows=", "function logout(){el('cat3').open=false;el('c3pick').textContent=el('c3note').textContent='';keys3.forEach(k=>el('c3'+k).value='');el('c3id').disabled=false;el('c3save').textContent='Thêm vào kho';storeRows=")]
    change('def setup(identifier):','HTML3=HTML3'+''.join('.replace('+repr(a)+','+repr(b)+')' for a,b in js)+'\n\ndef setup(identifier):')
    compile(source,'admin.py','exec')
    return source
def write(path,data,mode):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        p=Path(tmp.name)
        try:
            tmp.write(data)
            os.fchmod(tmp.fileno(),mode)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(p,path)
        finally:
            if p.exists():p.unlink()

def ctl(*args):
    subprocess.run(['systemctl',*args],check=True,timeout=90)

def restart():
    ctl('daemon-reload')
    ctl('restart','nvt-admin.service')
    time.sleep(4)
    ctl('is-active','--quiet','nvt-admin.service')

def run(mode):
    if TARGET.resolve()!=TARGET or TARGET.stat().st_uid or TARGET.stat().st_mode&0o022:
        sys.exit('Unsafe or missing Admin file')
    old=TARGET.read_bytes()
    perms=stat.S_IMODE(TARGET.stat().st_mode)
    files=units()
    undo=mode=='--rollback'
    backup=BACK/'admin.py.orig'
    if undo:
        if any(p for p in Path('/var/lib/nvt-addons').glob('nvtx-*') if not p.name.endswith('.log')):sys.exit('Remove managed boxes before rollback')
        new=backup.read_bytes()
        if patch(new.decode()).encode()!=old:sys.exit('Admin changed. Refusing to overwrite.')
        if any(p.is_symlink() or p.read_bytes()!=v for p,v in files.items()):sys.exit('Unit modified')
    else:
        if b'n3menu' not in old or b'ADMIN 2.3.0' not in old:sys.exit('Requires UI3 / NVT 2.3.0')
        if any(p.is_symlink() or p.exists() for p in files):sys.exit('Store units already present')
        new=patch(old.decode()).encode()
        if len(new)>131072:sys.exit('Admin too large')
    ctl('is-active','--quiet','nvt-admin.service')
    if mode=='--check':
        print('NVT STORE CHECK OK')
        return
    if input('Restart nvt-admin only. Type YES: ').strip()!='YES':return
    if TARGET.read_bytes()!=old:sys.exit('Admin changed')
    if not undo:
        write(backup,old,0o600)
        if backup.read_bytes()!=old:sys.exit('Backup error')
        os.sync()
    changed=[]
    try:
        for p,v in files.items():
            if undo:p.unlink()
            else:write(p,v,0o644)
            changed.append(p)
        write(TARGET,new,perms)
        restart()
    except BaseException:
        write(TARGET,old,perms)
        for p in changed:
            if undo:write(p,files[p],0o644)
            elif p.exists():p.unlink()
        restart()
        raise
    print('NVT STORE ROLLBACK OK' if undo else 'NVT STORE OK')

if __name__=='__main__':
    if os.geteuid() or sys.argv[1:] not in ([],['--check'],['--rollback']):
        sys.exit('sudo python3 -I update_store_v3.py [--check|--rollback]')
    os.umask(0o077)
    BACK.mkdir(mode=0o700,exist_ok=True)
    with (BACK/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(sys.argv[1] if len(sys.argv)>1 else '')
