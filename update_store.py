"""NVT 2.3 UI3: expand the curated add-on store. No packages installed by this updater."""
import os, sys, time, tempfile, subprocess, stat, fcntl
from pathlib import Path

TARGET = Path('/opt/nvt/admin.py')
BACK = Path('/root/nvt-store-v1')
UNITS = Path('/etc/systemd/system')
EXTRA = ('monit','collectd','netdata')
CAT = """
 'monit':('Monit','Theo dõi tiến trình và tình trạng dịch vụ',None),
 'collectd':('collectd','Thu thập chỉ số CPU, bộ nhớ và ổ đĩa',None),
 'netdata':('Netdata','Biểu đồ hiệu năng theo thời gian thực',19999),
"""
HELPER = r"""
_store_cache=(0,{})
def store_versions():
    global _store_cache
    versions={}
    try:
        q=subprocess.run(['dpkg-query','-W','-f=${Package} ${db:Status-Status} ${Version}\\n',*PACKAGES],
            capture_output=True,text=True,timeout=3)
        for line in q.stdout.splitlines():
            name,status,v=line.split()
            if status=='installed':versions[name]=v
    except (OSError,ValueError,subprocess.TimeoutExpired):
        return None,{}
    now=time.monotonic()
    if now>=_store_cache[0]:
        candidates={}
        try:
            q=subprocess.run(['apt-cache','-o','Dir::Cache::pkgcache=','-o','Dir::Cache::srcpkgcache=','policy',*PACKAGES],
                env=dict(os.environ,LC_ALL='C'),capture_output=True,text=True,timeout=8)
            name=None
            for line in q.stdout.splitlines():
                if line and not line[0].isspace():name=line.split(':')[0]
                if name in PACKAGES and line.strip().startswith('Candidate:'):
                    v=line.split()[-1]
                    if v!='(none)':candidates[name]=v
        except (OSError,subprocess.TimeoutExpired):pass
        _store_cache=(now+(600 if candidates else 60),candidates)
    return versions,_store_cache[1]

def store_rows():
    rows=catalogue()
    versions,candidates=store_versions()
    for t in rows:
        k=t['id']
        if k not in PACKAGES:continue
        t['apt']=True
        t['ops']=[a for a in t['ops'] if a not in ('install','update','remove')]
        if versions is None:
            t['packageError']=True
            continue
        v=versions.get(k)
        candidate=candidates.get(k)
        t.update(version=v,candidate=candidate)
        if v:
            if candidate and candidate!=v and subprocess.call(['dpkg','--compare-versions',candidate,'gt',v])==0:
                t['ops'].append('update')
            t['ops'].append('remove')
        elif candidate and t['state']=='missing':
            t['ops'].append('install')
    return rows

"""
UI='''<div id="storeBar"><input id="storeQuery" type="search" placeholder="Tìm tiện ích hoặc chức năng…" aria-label="Tìm tiện ích">
<select id="storeFilter" aria-label="Lọc tiện ích"><option value="all">Tất cả</option><option value="installed">Đã cài</option><option value="active">Đang chạy</option><option value="install">Có thể cài</option><option value="update">Có cập nhật</option><option value="external">Cài riêng</option></select>
<button class="alt" id="storeRefresh">Làm mới</button></div>
<p id="storeSummary" aria-live="polite"></p><small style="letter-spacing:0">Dùng danh sách APT cục bộ. Cài riêng cần dịch vụ systemd tương ứng. Cổng web là cổng mặc định.</small>'''
CSS="""
#storeBar{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
#storeBar input{flex:1 1 200px;margin:0}
#storeBar select,#storeBar button{margin:0;padding:11px;font:inherit}
#store115 .card115{background:#101b29;border:1px solid #2b4054;display:flex;flex-direction:column;gap:10px;padding:17px;border-radius:16px}
#store115 .card115 p{margin:0;font-size:14px;line-height:1.5}
#store115 .card115 h3{display:flex;align-items:center;gap:10px;margin:0;font-size:18px}
#store115 .card115 h3 span{background:#1b3840;color:#75e6cf;font-size:15px;display:grid;place-items:center;width:38px;height:38px;border-radius:12px}
#store115 .card115 footer{margin-top:auto;display:flex;flex-wrap:wrap;gap:6px;align-items:center}
#store115 footer button,#store115 footer a{padding:8px 11px;margin:0;font-size:14px;border-radius:9px}
#store115 .remove{color:#ff98a5;background:#402634}
#store115 .install,#store115 .update{background:#47d9b4;color:#08271f}
#store115 .tag{font-weight:600;font-size:14px;color:#a6bad1}
#store115 .active{color:#61e3bb}#store115 .failed{color:#ffabb6}
"""
JS="""
var storeRows=[],storeKey='';
function renderStore(){
 var store=el('store115'),filter=el('storeFilter').value;
 var norm=function(v){return v.toLowerCase().normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/đ/g,'d')};
 var query=norm(el('storeQuery').value.trim());
 var installed=function(t){return !!t.version||!['missing','unknown'].includes(t.state)};
 var count=0;
 store.textContent='';
 storeRows.forEach(function(t){
  var has=function(k){return t.ops.includes(k)};
  var external=!t.apt&&t.state==='missing';
  if(!norm(t.title+' '+t.desc+' '+t.id).includes(query))return;
  if(filter==='installed'&&!installed(t)||filter==='external'&&!external||filter==='active'&&t.state!=='active'||['install','update'].includes(filter)&&!has(filter))return;
  count++;
  var row=add115(store,'div','');row.className='card115';
  var title=add115(row,'h3','');add115(title,'span',t.title.slice(0,2).toUpperCase());add115(title,'strong',t.title);
  var label={active:'Đang chạy',inactive:'Đang dừng',failed:'Lỗi',unknown:'Chưa đọc được dịch vụ',missing:t.version?'Đã cài · thiếu dịch vụ':external?'Cần cài riêng':t.packageError?'Không đọc được gói':has('install')?'Có thể cài':'Chưa có gói APT'}[t.state]||t.state;
  add115(row,'div',label+(t.auto?' · Tự khởi động':'')).className='tag '+t.state;
  add115(row,'p',t.desc);
  add115(row,'p',t.apt?'APT · '+t.id+(t.version?' · '+t.version:'')+(t.candidate&&(!t.version||has('update'))?' → '+t.candidate:''):'systemd · '+t.id+'.service');
  if(t.cpu!=null||t.ram!=null)add115(row,'p',[t.cpu!=null?'CPU '+t.cpu+'%':'',t.ram!=null?t.ram+' MiB RAM':''].filter(Boolean).join(' · '));
  var buttons=add115(row,'footer','');
  t.ops.forEach(function(op){
   if(op==='start'&&t.state==='active'||['stop','restart'].includes(op)&&t.state!=='active')return;
   var b=add115(buttons,'button',verbs115[op],function(){
    var note=op==='install'?' Có thể cài thêm phụ thuộc và tự chạy dịch vụ.':op==='remove'?' Dịch vụ sẽ ngừng hoạt động.':'';
    if(t.id==='netdata'&&op==='install')note+=' Kiểm tra quyền truy cập cổng 19999.';
    if(confirm(verbs115[op]+' '+t.title+' trên TX3?'+note))run('tool',{id:t.id,op:op})
   });b.classList.add(op)
  });
  if(t.port&&t.state==='active'){var a=add115(buttons,'a','Mở');a.href='http://'+location.hostname+':'+t.port+'/';a.target='_blank';a.rel='noopener noreferrer'}
 });
 el('storeSummary').textContent=count+' / '+storeRows.length+' tiện ích · '+storeRows.filter(installed).length+' đã cài · '+storeRows.filter(function(t){return t.ops.includes('update')}).length+' có cập nhật';
 if(!count)add115(store,'p','Không có tiện ích phù hợp.')
}
el('storeQuery').oninput=el('storeFilter').onchange=renderStore;
el('storeRefresh').onclick=function(){run('status')};
"""
def patch(source):
    if 'def store_rows()' in source:raise ValueError('Store already installed')
    def change(a,b):
        nonlocal source
        if source.count(a)!=1:raise ValueError('Unsupported UI3 build: '+a[:40])
        source=source.replace(a,b)
    change('CATALOG={','CATALOG={'+CAT)
    change("PACKAGES=('vnstat','smartmontools')","PACKAGES=('vnstat','smartmontools')+"+repr(EXTRA))
    change('def tool_action(name,verb):',HELPER+'def tool_action(name,verb):')
    change('for x in catalogue() if','for x in store_rows() if')
    change('tools=await asyncio.to_thread(catalogue)','tools=await asyncio.to_thread(store_rows)')
    start=source.index(' var store=el(\'store115\');store.textContent=\'\';')
    end=source.index('function clearPass()',start)
    old=source[start:end]
    intro=source[source.index('<p>vnStat'):source.index('<b id="toolNote">')]
    replacement=""" var key=JSON.stringify(d.tools);
 if(key!==storeKey){storeRows=d.tools;storeKey=key;renderStore()}
}
"""
    code="HTML3=HTML3.replace('</style>',"+repr(CSS+'</style>')+").replace("+repr(intro)+","+repr(UI)+").replace("+repr(old)+","+repr(replacement+JS)+").replace('function logout(){','function logout(){storeRows=[];storeKey=\\'\\';')"
    change('def setup(identifier):',code+'\n\ndef setup(identifier):')
    compile(source,'admin.py','exec')
    return source

def units():
    files={}
    for name in EXTRA:
        cmds={'auto':'/usr/bin/systemctl enable '+name+'.service',
              'manual':'/usr/bin/systemctl disable '+name+'.service',
              'install':'/usr/bin/apt-get -y --no-remove --no-install-recommends install '+name,
              'update':'/usr/bin/apt-get -y --no-remove --only-upgrade install '+name,
              'remove':'/usr/bin/dpkg --remove '+name}
        for op,cmd in cmds.items():
            files[UNITS/('nvt-tool-'+name+'-'+op+'.service')]=(
                '[Unit]\nDescription=NVT Store '+name+' '+op+'\n[Service]\nType=oneshot\n'
                'TimeoutStartSec=infinity\nEnvironment=DEBIAN_FRONTEND=noninteractive\nExecStart='+cmd+'\n').encode()
    return files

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
        sys.exit('sudo python3 -I update_store.py [--check|--rollback]')
    os.umask(0o077)
    BACK.mkdir(mode=0o700,exist_ok=True)
    with (BACK/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(sys.argv[1] if len(sys.argv)>1 else '')
