"""NVT 2.3 UI3: expand the curated add-on store. No packages installed by this updater."""
import os, sys, time, tempfile, subprocess, stat, fcntl
from pathlib import Path

TARGET = Path('/opt/nvt/admin.py')
BACK = Path('/root/nvt-store-v2')
UNITS = Path('/etc/systemd/system')
BOX={
'nodered':('nodered/node-red:latest',1880,1880,['/data'],'Cấu hình xác thực trước khi chia sẻ.'),
'go2rtc':('alexxit/go2rtc:latest',1984,1984,['/config'],'Thêm nguồn camera trong cấu hình.'),
'grafana-server':('grafana/grafana:latest',3000,3000,['/var/lib/grafana'],'Đổi mật khẩu khi đăng nhập lần đầu.'),
'zigbee2mqtt':('ghcr.io/koenkk/zigbee2mqtt:latest',8081,8080,['/app/data'],'Cần MQTT và bộ điều phối qua mạng. Chưa chuyển tiếp USB.'),
'AdGuardHome':('adguard/adguardhome:latest',3001,3000,['/opt/adguardhome/work','/opt/adguardhome/conf'],'Chọn cổng web 3000 trong trình thiết lập. Chưa mở DNS cho LAN.')}
MAP={'smbd':'samba','tailscaled':'tailscale'}
WORK=Path('/usr/local/sbin/nvt-addon-v2')
WORKER=r"""
import subprocess as sp,sys,os,shutil,socket,platform,re,tempfile
from pathlib import Path
k,op=sys.argv[1:]
assert k in BOX or k in MAP
root=Path('/var/lib/nvt-addons')
root.mkdir(mode=0o755,exist_ok=True)
def save(p,s):
    with tempfile.NamedTemporaryFile(dir=root,mode='w',delete=False) as f:
        f.write(s+'\n')
    os.replace(f.name,p)
def call(*a):
    sp.run(a,check=True)
def main():
    p=root/k
    unit='nvt-box-'+k+'.service'
    if op=='remove':
        if k in MAP:call('dpkg','--remove',MAP[k])
        else:
            call('systemctl','disable','--now',unit)
            p.unlink()
        return
    if op in ('auto','manual'):
        assert p.is_file() and k in BOX
        call('systemctl','enable' if op=='auto' else 'disable',unit)
        return
    assert op in ('install','update')
    if shutil.disk_usage('/var').free < (1536 if k in BOX else 300)*1048576:raise ValueError('Thiếu dung lượng /var')
    mem=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))
    if mem<196608:raise ValueError('Cần tối thiểu 192 MiB RAM trống')
    def apt(pkg):
        call('apt-get','update')
        call('apt-get','-y','--no-remove','--no-install-recommends',*(['--only-upgrade'] if op=='update' else []),'install',pkg)
    if k in MAP:
        apt(MAP[k])
        return
    if platform.machine() not in ('arm64','aarch64'):raise ValueError('Cần ARM64')
    if p.exists()!=(op=='update'):raise ValueError('Làm mới trạng thái')
    if sp.run(['systemctl','is-active','--quiet',unit]).returncode==0:raise ValueError('Dừng tiện ích trước khi cập nhật')
    image,port,_,_,_=BOX[k]
    with socket.socket() as s:
        try:s.bind(('127.0.0.1',port))
        except OSError:raise ValueError('Cổng đang bận '+str(port))
    docker='/usr/bin/docker'
    if not Path(docker).exists():
        if op=='update':raise ValueError('Thiếu Docker')
        apt('docker.io')
    call('systemctl','start','docker.service')
    call(docker,'pull','--platform','linux/arm64',image)
    ident=sp.check_output([docker,'image','inspect','--format','{{.Id}}',image],text=True).strip()
    if not re.fullmatch('sha256:[0-9a-f]{64}',ident):raise ValueError('Không đọc được ID ảnh')
    save(p,'IMAGE='+ident)
log=root/(k+'.log')
save(log,'Đang xử lý '+op)
try:main()
except Exception as e:
    prefix='nvt-boxjob-' if op in ('auto','manual') else 'nvt-tool-'
    save(log,str(e) if isinstance(e,ValueError) else 'Lỗi · xem sudo journalctl -u '+prefix+k+'-'+op+' -n 40')
    raise
save(log,'Hoàn thành '+op)
"""
def units():
    files={WORK:('BOX='+repr(BOX)+'\nMAP='+repr(MAP)+'\n'+WORKER).encode()}
    for k in [*BOX,*MAP]:
        for op in ['install','update','remove']+(['auto','manual'] if k in BOX else []):
            prefix='nvt-tool-'+k+'-'+op
            if op in ('auto','manual'):prefix='nvt-boxjob-'+k+'-'+op
            files[UNITS/(prefix+'.service')]=f"""[Service]
Type=oneshot
Environment=DEBIAN_FRONTEND=noninteractive
TimeoutStartSec=infinity
ExecStart=/usr/bin/python3 -I {WORK} {k} {op}
""".encode()
    for k,(_,port,dest,paths,_) in BOX.items():
        mounts=' '.join('-v nvt-'+k.lower()+'-'+str(i)+':'+v for i,v in enumerate(paths))
        files[UNITS/('nvt-box-'+k+'.service')]=f"""[Unit]
Requires=docker.service
After=docker.service
ConditionPathExists=/var/lib/nvt-addons/{k}
[Service]
EnvironmentFile=/var/lib/nvt-addons/{k}
ExecStart=/usr/bin/docker run --rm --pull=never --name nvt-{k} --security-opt=no-new-privileges --log-opt max-size=5m --log-opt max-file=2 -p 127.0.0.1:{port}:{dest} {mounts} ${{IMAGE}}
ExecStop=/usr/bin/docker stop nvt-{k}
TimeoutStopSec=45
[Install]
WantedBy=multi-user.target
""".encode()
    return files

HELP=r"""
def managed(k):
    return k in BOX and (Path('/var/lib/nvt-addons')/k).is_file()
def svc(k):
    return ('nvt-box-' if managed(k) else '')+k+'.service'
def store_rows():
    rows=base_rows()
    for t in rows:
        k=t['id']
        if k not in BOX and k not in MAP:continue
        root=Path('/var/lib/nvt-addons')
        try:t['log']=(root/(k+'.log')).read_text()[:200]
        except OSError:pass
        if k in MAP:
            t['pkg']=MAP[k]
            if t['state']=='missing' and not t.get('candidate') and not t.get('version') and not t.get('packageError'):
                t['ops']=['install']
                t['hint']='Cần nguồn APT Tailscale · https://pkgs.tailscale.com/stable/ · Sau cài chạy sudo tailscale up' if k=='tailscaled' else 'Làm mới APT trước khi cài Samba.'
            continue
        if managed(k) or t['state']=='missing':
            image,port,_,_,hint=BOX[k]
            t.update(box=image,hint=hint,port=None,localPort=port)
            if managed(k):
                t['version']='Docker'
                if t['state'] in ('inactive','failed'):t['ops']+=['update','remove']
            else:t['ops']=['install']
    return rows

"""
def patch(source):
    if 'def store_rows()' not in source or 'def managed(k)' in source:raise ValueError('Requires Store v1, or v2 already installed')
    def change(a,b):
        nonlocal source
        if source.count(a)!=1:raise ValueError(a[:50])
        source=source.replace(a,b)
    change('def catalogue():','BOX='+repr(BOX)+'\nMAP='+repr(MAP)+'\n'+HELP+'def catalogue():')
    change("*[k+'.service' for k in CATALOG]","*[svc(k) for k in CATALOG]")
    change("units.get(name+'.service',{})","units.get(svc(name),{})")
    change('def store_rows():\n    rows=catalogue()', 'def base_rows():\n    rows=catalogue()')
    change('versions={}\n    try:',"versions={}\n    packages=(*PACKAGES,*MAP.values())\n    try:")
    source=source.replace(',*PACKAGES],',',*packages],')
    change("if name in PACKAGES and line.strip()", "if name in packages and line.strip()")
    change("if k not in PACKAGES:continue","if k not in PACKAGES and k not in MAP:continue\n        k=MAP.get(k,k)")
    change("ctl(verb,name+'.service')","ctl(verb,svc(name))")
    change("job(name,verb)],check=True","job(name,verb).replace('nvt-tool-', 'nvt-boxjob-') if name in BOX and verb in ('auto','manual') else job(name,verb)],check=True")
    js=[
    ('Dùng danh sách APT cục bộ. Cài riêng cần dịch vụ systemd tương ứng. Cổng web là cổng mặc định.','Docker ARM64 · Dừng trước khi cập nhật hoặc gỡ. Dữ liệu và ảnh Docker được giữ lại.'),
    ('!t.apt&&t.state','!t.apt&&!t.box&&t.state'),
    ("t.apt?'APT · '+t.id","t.box?'Docker · '+t.box:t.apt?'APT · '+(t.pkg||t.id)"),
    ("if(t.cpu!=null", """if(t.hint)add115(row,'p',t.hint);
  if(t.log)add115(row,'p',t.log);
  if(t.localPort){var p=t.localPort;add115(row,'p','Chỉ trên TX3 · SSH từ máy tính');add115(row,'code','ssh -L '+p+':127.0.0.1:'+p+' nvt@'+location.hostname);add115(row,'p','http://127.0.0.1:'+p)}
  if(t.cpu!=null"""),
    ("if(confirm(verbs115[op]", """if(t.box&&op==='install')note=' Cài docker.io nếu thiếu, khởi động Docker (có thể thay đổi mạng), tải ảnh và chờ bạn bấm Chạy.';
    if(t.box&&op==='update')note=' Tải ảnh mới nhất. Sao lưu dữ liệu trước khi chạy phiên bản mới.';
    if(t.id==='smbd'&&op==='install')note+=' Samba có thể mở cổng chia sẻ tệp.';
    if(t.id==='tailscaled')note+=' Thay đổi có thể ngắt kết nối từ xa.';
    if(confirm(verbs115[op]"""),
    ("verbs115[op],function(){","t.box&&op==='update'?'Tải bản mới':verbs115[op],function(){")]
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
        if any((Path('/var/lib/nvt-addons')/k).exists() for k in BOX):sys.exit('Remove managed boxes before rollback')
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
        sys.exit('sudo python3 -I update_addons.py [--check|--rollback]')
    os.umask(0o077)
    BACK.mkdir(mode=0o700,exist_ok=True)
    with (BACK/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(sys.argv[1] if len(sys.argv)>1 else '')
