"""NVT Ops for TX3 UI3 Debian 13. sudo python3 -I nvt_ops.py install"""
import os,sys,json,time,hashlib,subprocess as sp,shutil,tempfile,stat,fcntl,re,secrets,uuid,ssl,http.client
from pathlib import Path
ROOT=Path('/opt/nvt')
ADMIN=ROOT/'admin.py'
BASE=Path('/root/nvt-ops')
SELF=Path('/usr/local/sbin/nvt-ops.py')
UNITS=Path('/etc/systemd/system')
REMOTE=Path('/etc/nvt-ops-remote')
PROFILE=Path('/etc/NetworkManager/system-connections/NVT-Setup.nmconnection')
STATUS=Path('/var/lib/nvt-ops')
REPO='tvnguyen2k7/NVT-Home-Server'
def need(ok,msg):
    if not ok:raise SystemExit(msg)
def run(*a,t=90):sp.run(a,check=True,timeout=t)
def out(*a):return sp.check_output(a,text=True,timeout=15).strip()
def active(u):return sp.run(['systemctl','is-active','--quiet',u],timeout=10).returncode==0
def put(p,b,m=0o600):
    if isinstance(b,str):b=b.encode()
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        try:
            f.write(b);f.flush();os.fchmod(f.fileno(),m);os.fsync(f.fileno())
            os.replace(f.name,p)
        finally:Path(f.name).unlink(missing_ok=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def ip():return json.loads((ROOT/'nvt.json').read_bytes())['ip']
def restart():
    run('systemctl','restart','nvt-admin')
    for i in range(15):
        try:
            c=http.client.HTTPSConnection(ip(),8445,timeout=2,context=ssl._create_unverified_context())
            c.request('GET','/admin')
            if b'nvtOps4' in c.getresponse().read():return
        except OSError:pass
        time.sleep(1)
    raise RuntimeError('Admin health check failed')
HELP="""
def ops_data():
    data={}
    for k in ('network','release'):
        try:data[k]=json.loads((Path('/var/lib/nvt-ops')/k).read_bytes())
        except (OSError,ValueError):data[k]={}
    try:data['remote']=Path('/etc/nvt-ops-remote').read_text().strip()
    except OSError:data['remote']=''
    return data
"""
JS="""
function nvtOps4(d){
 var h=d.health||{},o=d.ops4||{},n=o.network||{},r=o.release||{},box=el('opsNet4');
 box.textContent='';
 function line(k,v,bad){
  var p=document.createElement('p');p.textContent=k+' · '+v;p.style.color=bad?'#ffba86':'#bde9dc';box.appendChild(p)
 }
 line('Kiểm tra mạng',n.time?new Date(n.time*1000).toLocaleString():'Chờ mẫu',Date.now()/1000-(n.time||0)>180);
 Object.entries(n.checks||{}).forEach(([k,v])=>line(k,v,/Lỗi|Mất|Không/.test(v)));
 line('MQTT',h.mqtt==null?'Chưa rõ':h.mqtt?'Đã kết nối':'Mất kết nối',!h.mqtt);
 line('Gateway',h.gateway_status||'Chưa có dữ liệu',false);
 line('Solar',h.solar_age==null?'Chưa có mẫu':h.solar_age+' giây trước',h.solar_age>180);
 line('Camera',h.camera&&h.camera.active?'Đang phát':'Đang nghỉ hoặc chưa xác định',false);
 line('Chuông gần nhất',h.ring?new Date(h.ring*1000).toLocaleString():'Chưa ghi nhận',false);
 line('Admin từ xa',o.remote?'https://'+o.remote+'/admin':'Chưa cấu hình',false);
 el('opsResult4').textContent=(r.time?new Date(r.time*1000).toLocaleString()+' · ':'')+(r.message||'Chỉ áp dụng bản phát hành tương thích UI3.');
}
el('opsGo4').onclick=function(){if(confirm('Kiểm tra GitHub và cài bản NVT tương thích? Dịch vụ có thể khởi động lại.'))run('ops4')};
"""
def patch(s):
    def change(a,b):
        nonlocal s
        need(s.count(a)==1,'Build mismatch: '+a[:60])
        s=s.replace(a,b)
    need('n3menu' in s and 'def installed_store_packages' in s,'Requires UI3 and Store 2.1 or V3')
    change('def app(ip,password,secret):',HELP+'\ndef app(ip,password,secret):')
    change('if req.host!=host:',"""expected=host
        if req.remote=='127.0.0.1':
            expected=ops_data()['remote']
            if not expected or req.host not in (expected,'127.0.0.1:8445','localhost:8445'):
                raise web.HTTPForbidden()
        elif req.host!=host:""")
    change("'https://'+host or req.content_type","'https://'+expected or req.content_type")
    change("host=cfg['ip'],port=8445","host=([cfg['ip'],'127.0.0.1'] if Path('/etc/nvt-ops-remote').is_file() else cfg['ip']),port=8445")
    change("return reply(accounts=await asyncio.to_thread(account_view),","return reply(ops4=ops_data(),accounts=await asyncio.to_thread(account_view),")
    change("                if action=='account':","""                if action in ('check','update'):
                    return reply(400,error='Dùng nút Cập nhật NVT trong giao diện mới để giữ UI3.')
                if action=='ops4':
                    if scenes.job and not scenes.job.done():return reply(409,error='Tiện ích đang bận.')
                    await asyncio.to_thread(ctl,'start','--no-block','nvt-release.service')
                    return reply(done=True)
                if action=='account':""")
    html="""<h2>NVT · Cập nhật GitHub</h2><button id="opsGo4" type="button">Kiểm tra và cập nhật NVT</button><p id="opsResult4"></p>"""
    pairs=[('<p id="devices"></p>','<p id="devices"></p><details open><summary>Kết nối TX3</summary><div id="opsNet4"></div></details>'),
        ('function draw(d){',JS+'\nfunction draw(d){nvtOps4(d);'),
        ('<h2>Cập nhật ứng dụng NVT</h2>',html+'<div hidden>'),
        ('<h2 style="margin-top:22px">Nhật ký trong RAM','</div><h2 style="margin-top:22px">Nhật ký trong RAM')]
    change('def setup(identifier):','HTML3=HTML3'+''.join('.replace('+repr(a)+','+repr(b)+')' for a,b in pairs)+'\n\ndef setup(identifier):')
    compile(s,'admin.py','exec')
    need(len(s.encode())<131072,'Admin too large')
    return s.encode()
def units():
    result={}
    for name,op in [('network','monitor'),('release','update'),('rescue','guard')]:
        kind='Type=oneshot\nTimeoutStartSec=600' if op=='update' else 'Restart=on-failure\nRestartSec=20'
        result[UNITS/('nvt-'+name+'.service')]=f"""[Unit]
Description=NVT {name}
After=network.target
[Service]
{kind}
ExecStart=/usr/bin/python3 -I {SELF} {op}
UMask=0077
[Install]
WantedBy=multi-user.target
""".encode()
    return result
def install():
    files=units()
    need(not (BASE/'original').exists(),'Already installed')
    need(all(not os.path.lexists(p) for p in [SELF,REMOTE,*files]),'Existing files, stop')
    need(active('nvt-admin') and ADMIN.resolve()==ADMIN and ADMIN.stat().st_uid==0 and not ADMIN.stat().st_mode&0o022,'Check nvt-admin')
    old=ADMIN.read_bytes()
    new=patch(old.decode())
    need(input('Install NVT Ops and restart Admin only? YES: ')=='YES','Cancelled')
    put(BASE/'original',old)
    put(BASE/'mode',str(stat.S_IMODE(ADMIN.stat().st_mode)))
    STATUS.mkdir(exist_ok=True,mode=0o755)
    try:
        put(SELF,Path(__file__).read_bytes(),0o700)
        for p,b in files.items():put(p,b,0o644)
        run('systemctl','daemon-reload')
        put(ADMIN,new,int((BASE/'mode').read_text()))
        restart()
        run('systemctl','enable','--now','nvt-network.service')
    except BaseException:
        undo(True)
        raise
    print('NVT OPS OK')
def undo(failed=False):
    old=(BASE/'original').read_bytes()
    if not failed:
        need(ADMIN.read_bytes()==patch(old.decode()),'Admin changed since install')
        need(not REMOTE.exists() and not PROFILE.exists(),'Run remote-off and ap-off first')
        need(not active('nvt-release'),'Update busy')
        need(input('Restore previous Admin? YES: ')=='YES','Cancelled')
    sp.run(['systemctl','disable','--now','nvt-network.service'])
    put(ADMIN,old,int((BASE/'mode').read_text()))
    for p in [SELF,*units()]:p.unlink(missing_ok=True)
    run('systemctl','daemon-reload')
    run('systemctl','restart','nvt-admin')
    (BASE/'original').rename(BASE/('original-'+str(time.time_ns())))
def monitor():
    import socket
    while True:
        c={}
        try:
            routes=json.loads(out('ip','-j','-4','route','show','default'))
            gw=next(r['gateway'] for r in routes if 'gateway' in r)
            c['Router']=gw+' · '+('Có phản hồi' if sp.run(['ping','-n','-c1','-W2',gw],stdout=sp.DEVNULL).returncode==0 else 'Không phản hồi ICMP')
        except Exception:c['Router']='Không xác định'
        for k,host in [('Internet · TCP 443','1.1.1.1'),('DNS + Worker · TLS','mq-dashboard-ipad.tvnguyen2k7.workers.dev')]:
            try:
                t=time.monotonic()
                with socket.create_connection((host,443),timeout=4) as sock:
                    if k.startswith('DNS'):
                        with ssl.create_default_context().wrap_socket(sock,server_hostname=host):pass
                c[k]=str(round(1000*(time.monotonic()-t)))+' ms'
            except Exception:c[k]='Lỗi kết nối'
        c['Wi-Fi cứu hộ']='Đã bật giám sát' if active('nvt-rescue') else 'Tắt'
        c['Tailscale']='Dịch vụ đang chạy' if active('tailscaled') else 'Tắt'
        put(STATUS/'network',json.dumps(dict(time=int(time.time()),checks=c)),0o644)
        time.sleep(90)
def remote():
    need(not REMOTE.exists(),'Remote already configured')
    if not shutil.which('tailscale'):
        need(shutil.which('curl'),'Install curl first')
        need('VERSION_CODENAME=trixie' in Path('/etc/os-release').read_text(),'Requires Trixie')
        src=Path('/etc/apt/sources.list.d/tailscale.list')
        key=Path('/usr/share/keyrings/tailscale-archive-keyring.gpg')
        if not src.exists():
            need(not key.exists(),'Check existing Tailscale keyring')
            b=sp.check_output(['curl','-fsSL','--proto','=https','--proto-redir','=https','--max-time','45','https://pkgs.tailscale.com/stable/debian/trixie.noarmor.gpg'])
            put(key,b,0o644)
            put(src,'deb [signed-by='+str(key)+'] https://pkgs.tailscale.com/stable/debian trixie main\n',0o644)
        run('apt-get','update',t=360)
        run('apt-get','install','--no-remove','tailscale',t=600)
    run('systemctl','enable','--now','tailscaled')
    status=sp.run(['tailscale','status','--json'],capture_output=True,text=True,timeout=15)
    if status.returncode or json.loads(status.stdout)['BackendState']!='Running':
        run('tailscale','up','--accept-dns=false',t=600)
    info=json.loads(out('tailscale','status','--json'))
    host=info['Self']['DNSName'].rstrip('.').lower()
    need(info['BackendState']=='Running' and re.fullmatch(r'[a-z0-9.-]+\.ts\.net',host),'Check Tailscale login, MagicDNS and HTTPS')
    config=json.loads(out('tailscale','serve','status','--json') or '{}') or {}
    need(not config.get('TCP',{}).get('9443') and not any((config.get('AllowFunnel') or {}).values()),'Existing Serve or Funnel config. Stop.')
    put(REMOTE,host+':9443\n',0o644)
    try:
        restart()
        run('tailscale','serve','--bg','--https=9443','https+insecure://127.0.0.1:8445',t=360)
    except BaseException:
        REMOTE.unlink(missing_ok=True)
        restart()
        raise
    print('https://'+host+':9443/admin')
def remote_off():
    need(REMOTE.is_file(),'No NVT Serve mapping')
    run('tailscale','serve','--https=9443','off')
    REMOTE.unlink()
    restart()
def ap():
    need(active('NetworkManager') and active('ssh') and shutil.which('nmcli') and shutil.which('nmtui'),'Requires existing NetworkManager, SSH and nmtui. No network changes.')
    need(out('nmcli','-g','WIFI-PROPERTIES.AP','dev','show','wlan0')=='yes','No AP support on wlan0')
    need(not out('nmcli','-g','GENERAL.STATE','dev','show','wlan0').startswith('10 '),'Unmanaged wlan0')
    need(not PROFILE.exists() and 'NVT-Setup' not in out('nmcli','-g','NAME','con','show').splitlines(),'Profile exists')
    need('192.168.50.' not in out('ip','-4','route'),'Setup subnet conflict')
    if not shutil.which('dnsmasq'):
        run('apt-get','--no-remove','install','dnsmasq-base',t=480)
    psk=secrets.token_hex(10)
    put(PROFILE,f"""[connection]
id=NVT-Setup
uuid={uuid.uuid4()}
type=wifi
interface-name=wlan0
autoconnect=false
[wifi]
mode=ap
ssid=NVT-Setup
band=bg
[wifi-security]
key-mgmt=wpa-psk
proto=rsn;
psk={psk}
[ipv4]
method=shared
address1=192.168.50.1/24
never-default=true
[ipv6]
method=disabled
""")
    try:
        run('nmcli','con','load',str(PROFILE))
        run('systemctl','enable','--now','nvt-rescue')
    except BaseException:
        ap_off()
        raise
    print('Keep this private. NVT-Setup WPA2:',psk)
    print('SSH nvt@192.168.50.1 then sudo nmtui. Edit home Wi-Fi profile, then sudo reboot.')
def ap_off():
    need(PROFILE.exists(),'No setup profile')
    run('systemctl','disable','--now','nvt-rescue')
    if 'NVT-Setup' in out('nmcli','-g','NAME','con','show').splitlines():run('nmcli','con','delete','NVT-Setup')
    PROFILE.unlink(missing_ok=True)
def guard():
    import signal
    signal.signal(signal.SIGTERM,lambda *a:sys.exit(0))
    def connected():
        return any(a.split(':')[1] in ('wifi','ethernet') and a.split(':')[2].startswith(('connected','connecting')) and not a.endswith(':NVT-Setup') for a in out('nmcli','-t','-f','DEVICE,TYPE,STATE,CONNECTION','dev').splitlines())
    while True:
        for i in range(6):
            time.sleep(15)
            if connected():break
        else:
            if not out('nmcli','-g','GENERAL.STATE','dev','show','wlan0').startswith('30 '):continue
            try:
                run('nmcli','-w','30','con','up','NVT-Setup','ifname','wlan0')
                for _ in range(60):
                    time.sleep(10)
                    if connected():break
            finally:
                sp.run(['nmcli','con','down','NVT-Setup'],timeout=25)
            time.sleep(30)
# Managed releases: nvt-release.json at main, files under releases/<version>/.
# Each entry is basename: [sha256_before,sha256_after]. Empty files = no update.
def get(url):
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'nvt-tx3'}),timeout=25) as r:
        need(r.geturl()==url,'Redirect')
        b=r.read(131073)
        need(len(b)<=131072,'Too large')
        return b
def report(msg):put(STATUS/'release',json.dumps(dict(time=int(time.time()),message=msg)),0o644)
def apply_files(data):
    for p,b in data.items():put(p,b,stat.S_IMODE(p.stat().st_mode))
    if ROOT/'dashboard.py' in data and active('nvt-dashboard'):run('systemctl','restart','nvt-dashboard')
    if any(p!=ADMIN for p in data):
        run('systemctl','restart','nvt')
        time.sleep(5)
        need(active('nvt'),'NVT failed')
        c=http.client.HTTPConnection(ip(),8080,timeout=8)
        c.request('GET','/dashboard')
        need(c.getresponse().status==401,'NVT health failed')
    if ADMIN in data:restart()
def update():
    report('Đang kiểm tra GitHub…')
    try:
        rev=json.loads(get('https://api.github.com/repos/'+REPO+'/git/ref/heads/main'))['object']['sha']
        need(re.fullmatch('[0-9a-f]{40}',rev),'Bad revision')
        url='https://raw.githubusercontent.com/'+REPO+'/'+rev+'/'
        m=json.loads(get(url+'nvt-release.json'))
        v=m['version']
        need(re.fullmatch('[0-9]+[.][0-9]+[.][0-9]+',v),'Bad version')
        old,new={},{}
        for name,(a,b) in m['files'].items():
            need(name in ('admin.py','server.py','lan.py','mq_house.py','dashboard.py'),'Unexpected file')
            p=ROOT/name
            need(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Permissions')
            data=p.read_bytes()
            if sha(data)==b:continue
            need(sha(data)==a,'Local build mismatch')
            raw=get(url+'releases/'+v+'/'+name)
            need(sha(raw)==b,'Hash mismatch')
            compile(raw,name,'exec')
            if name=='admin.py':need(b'nvtOps4' in raw and b'n3menu' in raw,'Missing UI3')
            if name=='lan.py':need(b'openNavUI3' in raw,'Missing UI3')
            old[p]=data
            new[p]=raw
        if not new:
            report('Không có bản NVT mới áp dụng · '+rev[:8])
            return
        dest=BASE/('release-'+str(time.time_ns()))
        dest.mkdir()
        for p,data in old.items():put(dest/p.name,data)
        put(dest/'after.json',json.dumps({p.name:sha(b) for p,b in new.items()}))
        os.sync()
        try:apply_files(new)
        except BaseException:
            apply_files(old)
            raise
        report('Đã cập nhật NVT '+v+' · '+rev[:8])
    except BaseException:
        report('Cập nhật lỗi. Xem sudo journalctl -u nvt-release -n 30')
        raise
def rollback():
    for d in sorted(BASE.glob('release-*'),reverse=True):
        if not (d/'after.json').exists():continue
        expected=json.loads((d/'after.json').read_text())
        if all(sha((ROOT/n).read_bytes())==h for n,h in expected.items()):
            need(input('Restore '+d.name+'? YES: ')=='YES','Cancelled')
            apply_files({ROOT/n:(d/n).read_bytes() for n in expected})
            report('Đã hoàn tác '+d.name)
            return
    sys.exit('No matching release backup')
def offline(dev):
    need(re.fullmatch('/dev/mmcblk[0-9]+',dev) and Path(dev+'boot0').exists() and Path(dev).is_block_device() and not Path(dev).is_symlink(),'Select eMMC only')
    disk=json.loads(out('lsblk','-Jb','-o','NAME,SIZE,TYPE,MOUNTPOINTS,MAJ:MIN',dev))['blockdevices'][0]
    need(disk['type']=='disk','Expected disk')
    swaps=Path('/proc/swaps').read_text()
    mounts={s.split()[2] for s in Path('/proc/self/mountinfo').read_text().splitlines()}
    for part in [disk]+disk.get('children',[]):
        name=part['name']
        need(part['type'] in ('disk','part') and not any(part['mountpoints']) and part['maj:min'] not in mounts and name not in swaps and not list((Path('/sys/class/block')/name/'holders').iterdir()),'Boot rescue SD and unmount all eMMC partitions first')
    cid=(Path('/sys/class/block')/disk['name']/'device/cid').read_text().strip()
    return int(disk['size']),sha(cid.encode())
def stream(reader,writer=None):
    h=hashlib.sha256()
    count=0
    while True:
        b=reader.read(4194304)
        if not b:break
        if writer:writer.write(b)
        count+=len(b)
        h.update(b)
    return [count,h.hexdigest()]
def decode(p,target=None):
    with sp.Popen(['gpg','--decrypt',str(p)],stdout=sp.PIPE) as proc:
        res=stream(proc.stdout,target)
        need(proc.wait()==0,'Cannot decrypt')
        return res
def image(op,dev,file):
    p=Path(file).absolute()
    need(p.suffix=='.gpg' and shutil.which('gpg'),'Use /mnt/usb/tx3.img.gpg and install gpg')
    size,cid=offline(dev)
    if os.isatty(0):os.environ['GPG_TTY']=os.ttyname(0)
    meta=Path(str(p)+'.json')
    if op=='image-save':
        need(not p.exists() and not meta.exists() and shutil.disk_usage(p.parent).free>size+268435456,'Use new file on ext4/exFAT with enough space')
        with open(dev,'rb') as src,sp.Popen(['gpg','--symmetric','--cipher-algo','AES256','--compress-algo','none','--output',str(p)],stdin=sp.PIPE) as proc:
            res=stream(src,proc.stdin)
            proc.stdin.close()
            need(proc.wait()==0 and res[0]==size,'Image incomplete')
        need(decode(p)==res,'Verification failed')
        put(meta,json.dumps([cid,res]))
        os.sync()
        print('Verified. Keep both files and passphrase.')
    else:
        stored,res=json.loads(meta.read_text())
        need(stored==cid and size==res[0] and decode(p)==res,'Wrong TX3 or damaged backup')
        if op=='image-check':
            print('Backup verified')
            return
        need(op=='image-restore' and input('OVERWRITE ALL eMMC USER DATA. Type RESTORE '+dev+': ')=='RESTORE '+dev,'Cancelled')
        need(offline(dev)==(size,cid),'Disk changed')
        with open(dev,'r+b') as dst:
            need(decode(p,dst)==res,'Write failed')
            dst.flush()
            os.fsync(dst.fileno())
            dst.seek(0)
            need(stream(dst)==res,'Readback failed')
        print('Restore verified. Power off before removing SD.')
if __name__=='__main__':
    os.environ['LC_ALL']='C'
    os.environ['PATH']='/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'
    os.umask(0o077)
    need(os.geteuid()==0,'sudo required')
    op,*args=sys.argv[1:] or ['help']
    if op=='check':
        print('NVT Ops', 'installed' if (BASE/'original').exists() else 'not installed')
        if not (BASE/'original').exists():patch(ADMIN.read_text())
        for u in ['nvt-admin','nvt','NetworkManager','ssh','nvt-network','nvt-rescue','tailscaled']:
            print(u,'active' if active(u) else 'inactive')
        if active('NetworkManager') and shutil.which('nmcli'):
            sp.run(['nmcli','-g','WIFI-PROPERTIES.AP','dev','show','wlan0'])
        if REMOTE.exists():print('https://'+REMOTE.read_text().strip()+'/admin')
        sys.exit()
    if op=='setup':
        print('Setup installs monitoring, enables fallback Wi-Fi if supported and configures Tailscale Serve on private port 9443. Use install alone for local monitoring and updates only.')
        if not (BASE/'original').exists():
            run(sys.executable,'-I',str(Path(__file__).resolve()),'install',t=900)
        need(SELF.is_file(),'Check Ops installation')
        if not PROFILE.exists():
            print('Wi-Fi fallback requires wlan0 AP mode and NetworkManager. Does not change active Wi-Fi.')
            if sp.run([sys.executable,'-I',str(SELF),'ap']).returncode:print('Fallback unavailable. See reason above.')
        if not REMOTE.exists():
            print('Tailscale: sign in using the link on this device. Do not share it.')
            run(sys.executable,'-I',str(SELF),'remote',t=1800)
        else:print('https://'+REMOTE.read_text().strip()+'/admin')
        sys.exit()
    if op in ('image-save','image-check','image-restore') and len(args)==2:
        image(op,*args)
        sys.exit()
    BASE.mkdir(exist_ok=True,mode=0o700)
    tasks={'install':install,'uninstall':undo,'remote':remote,'remote-off':remote_off,'ap':ap,'ap-off':ap_off,'monitor':monitor,'guard':guard,'update':update,'rollback':rollback}
    need(op in tasks and not args,'sudo python3 -I nvt_ops.py '+ ' | '.join(tasks)+' | image-save/check/restore /dev/mmcblkN /mnt/usb/tx3.img.gpg')
    if op in ('monitor','guard'):tasks[op]()
    else:
        with (BASE/'lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if op!='install':need((BASE/'original').exists(),'Install first')
            tasks[op]()
