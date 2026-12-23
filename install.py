"""NVT Home Server. No disk or bootloader operations."""
import hashlib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

HOME = Path('/opt/nvt')
VERSION = 'v1.22.1'


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def run(*args):
    subprocess.run(args, check=True)


def check(usb_uuid=None):
    if platform.system() != 'Linux' or platform.machine() != 'aarch64':
        sys.exit('Cần Linux aarch64')
    if output('dpkg', '--print-architecture') != 'arm64' or not Path('/run/systemd/system').exists():
        sys.exit('Cần Debian/Ubuntu arm64 + systemd')
    root_disk = None
    internal = False
    for path in ('/', '/boot', '/var', '/opt', '/etc', '/usr', '/tmp', '/home', '/root'):
        if not Path(path).exists():
            continue
        src = output('findmnt', '-no', 'SOURCE', '-T', path).split('[')[0]
        print(path, src)
        if path != '/' and src == 'tmpfs':
            continue
        disk = output('lsblk', '-ndo', 'PKNAME', src)
        if path == '/':
            root_disk = disk
            if usb_uuid and src == '/dev/mmcblk1p2':
                marker = Path('/etc/nvt-tx3-emmc.json')
                if (disk != 'mmcblk1' or not marker.is_file() or marker.is_symlink()
                        or marker.stat().st_uid != 0 or marker.stat().st_mode & 0o022
                        or Path('/sys/block/mmcblk1/device/type').read_text().strip() != 'MMC'
                        or Path('/sys/block/mmcblk1/device/name').read_text().strip() != 'RS016G'
                        or b'oranth,tx3-mini' not in Path('/proc/device-tree/compatible').read_bytes()
                        or not (HOME/'admin.auth').is_file()
                        or output('findmnt','-no','SOURCE','-M','/boot') != '/dev/mmcblk1p1'
                        or output('lsblk','-ndo','UUID',src) != usb_uuid
                        or json.loads(marker.read_text()) != dict(root=usb_uuid,
                            boot=output('findmnt','-no','UUID','-M','/boot'))):
                    sys.exit('Không xác minh được bản NVT trên eMMC')
                internal = True
            elif usb_uuid:
                if not (re.fullmatch('sd[a-z]+', disk)
                        and src == '/dev/' + disk + '2'
                        and output('lsblk', '-ndo', 'TRAN', '/dev/' + disk) == 'usb'
                        and output('lsblk', '-ndo', 'UUID', src) == usb_uuid):
                    sys.exit('Không xác minh được root USB và UUID')
        if not disk or disk != root_disk:
            sys.exit('Khác ổ khởi động tại ' + path)
        if internal:
            if src != ('/dev/mmcblk1p1' if path == '/boot' else '/dev/mmcblk1p2'):
                sys.exit('Sai phân vùng eMMC tại ' + path)
            continue
        if usb_uuid:
            if src not in ('/dev/' + disk + '2', '/dev/' + disk + '1'):
                sys.exit('Phân vùng USB không hợp lệ')
            continue
        if not re.fullmatch('mmcblk[0-9]+', disk) or Path('/sys/block', disk, 'device/type').read_text().strip() != 'SD':
            sys.exit('Không xác minh được microSD tại ' + path)
    if shutil.disk_usage('/').free < 1024**3:
        sys.exit('Cần trống ít nhất 1 GiB')
    print('Đã xác minh các đường dẫn cài đặt trên ổ khởi động hoặc tmpfs')


def download():
    api = 'https://api.github.com/repos/bluenviron/mediamtx/releases/tags/' + VERSION
    with urllib.request.urlopen(api, timeout=30) as response:
        assets = json.load(response)['assets']
    asset, = [a for a in assets if re.fullmatch(r'mediamtx_.*_linux_arm64(v8)?\.tar\.gz', a['name'])]
    with urllib.request.urlopen(asset['browser_download_url'], timeout=120) as response:
        data = response.read(64000000)
    if asset.get('digest') != 'sha256:' + hashlib.sha256(data).hexdigest():
        sys.exit('Thiếu hoặc sai SHA256 MediaMTX')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        return archive.extractfile('mediamtx').read()


def write(path, data, mode=0o600):
    temp = path.with_suffix('.new')
    temp.write_bytes(data if isinstance(data, bytes) else data.encode())
    temp.chmod(mode)
    temp.replace(path)


def service(name, command, after):
    camera = 'LoadCredential=camera:/opt/nvt/nvt-camera.json' if name == 'nvt' else ''
    write(Path('/etc/systemd/system', name+'.service'), f"""[Unit]
Description=NVT {name}
Wants=network-online.target
After=network-online.target {after}
StartLimitIntervalSec=0
[Service]
DynamicUser=yes
StateDirectory={name}
WorkingDirectory=/opt/nvt
LoadCredential=config:/opt/nvt/{name}.json
{camera}
ExecStart={command}
Restart=always
RestartSec=8
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
UMask=0077
[Install]
WantedBy=multi-user.target
""", 0o644)


def ask_password():
    print('Tạo mật khẩu mới cho web NVT và luồng xem camera, khác mật khẩu EZVIZ.')
    print('Dùng 8–96 ký tự A-Z, a-z, 0-9.')
    while True:
        password = input('Mật khẩu NVT mới: ')
        errors = []
        if not password:
            errors.append('Chưa nhận được ký tự nào.')
        else:
            if not 8 <= len(password) <= 96:
                errors.append(f'Đã nhận {len(password)} ký tự, cần 8–96.')
            if any(ch.isspace() for ch in password):
                errors.append('Có khoảng trắng hoặc ký tự cách.')
            if re.search(r'[^a-zA-Z0-9\s]', password):
                errors.append('Có dấu, ký tự đặc biệt hoặc ký tự ngoài A-Z, a-z, 0-9.')
        if errors:
            print(' '.join(errors), 'Mời nhập lại.')
            continue
        if password == input('Nhập lại mật khẩu NVT để xác nhận: '):
            return password
        print('Hai lần nhập không khớp. Mời nhập lại mật khẩu NVT.')


HLS = dict(hlsAlwaysRemux=True, hlsSegmentDuration='500ms')


def tune_hls(restore=False):
    import time
    if os.geteuid():
        sys.exit('Cần sudo')
    os.umask(0o077)
    path = HOME/'nvt-camera.json'
    backup = HOME/'hls-before.json'
    old = path.read_bytes()
    cfg = json.loads(old)
    if cfg.get('hlsVariant') != 'mpegts' or 'c1c' not in cfg.get('paths', {}):
        sys.exit('Cấu hình camera không phù hợp')
    if restore:
        if not backup.exists():
            sys.exit('Chưa có bản sao thiết lập HLS')
        saved = json.loads(backup.read_bytes())
        for key in HLS:
            cfg.pop(key, None)
            if key in saved:
                cfg[key] = saved[key]
    else:
        if not backup.exists():
            write(backup, json.dumps({k: cfg[k] for k in HLS if k in cfg}))
        cfg.update(HLS)
    write(path, json.dumps(cfg))
    try:
        run('systemctl', 'restart', 'nvt-camera')
        time.sleep(5)
        run('systemctl', 'is-active', 'nvt-camera')
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        write(path, old)
        run('systemctl', 'restart', 'nvt-camera')
        sys.exit('Đã trả lại cấu hình trước khi chạy lệnh')
    if restore:
        backup.unlink()
    print('Đã khôi phục HLS' if restore else 'Đã bật HLS liên tục, đoạn tối thiểu 500 ms')


def upgrade_preview():
    import time
    if os.geteuid():
        sys.exit('Cần sudo')
    unit = Path('/etc/systemd/system/nvt.service')
    app = HOME/'server.py'
    old = app.read_bytes(), unit.read_bytes()
    for name in ('nvt.json','nvt-camera.json'):
        if not (HOME/name).is_file():
            sys.exit('Thiếu cấu hình NVT')
    code = Path(__file__).with_name('server.py').read_bytes()
    compile(code, 'server.py', 'exec')
    run('apt-get','update')
    run('apt-get','install','-y','--no-install-recommends','python3-av','python3-pil')
    run('/usr/bin/python3','-c','import av, PIL.Image, waitress, paho.mqtt.client')
    try:
        write(app, code, 0o644)
        service('nvt','/usr/bin/python3 /opt/nvt/server.py','mosquitto.service')
        run('systemctl','daemon-reload')
        run('systemctl','restart','nvt')
        time.sleep(5)
        run('systemctl','is-active','nvt')
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        write(app, old[0], 0o644)
        write(unit, old[1], 0o644)
        run('systemctl','daemon-reload')
        run('systemctl','restart','nvt')
        sys.exit('Đã khôi phục dịch vụ NVT cũ')
    print('NVT v0.2.4 • Mở trang 8080 và chọn Xem MJPEG')


def install():
    if os.geteuid() or int(output('systemctl','--version').split()[1]) < 252:
        sys.exit('Cần sudo và systemd >= 252')
    ip = str(ipaddress.IPv4Address(input('IPv4 LAN cố định của TX3: ').strip()))
    if not any(ipaddress.ip_address(ip) in ipaddress.ip_network(net) for net in
               ['192.168.0.0/16','172.16.0.0/12','10.0.0.0/8']) or (' '+ip+'/') not in output('ip','-4','addr'):
        sys.exit('IP LAN chưa gán')
    print('Lưu ý: URL camera và mật khẩu NVT sẽ hiện rõ khi nhập. Không chia sẻ ảnh có thông tin này.')
    source = input('URL RTSP C1C đầy đủ: ').strip()
    if urlsplit(source).scheme != 'rtsp' or not urlsplit(source).hostname:
        sys.exit('URL RTSP không hợp lệ')
    password = ask_password()
    binary = download()
    broker = Path('/etc/mosquitto/conf.d/nvt.conf')
    if Path('/etc/mosquitto/mosquitto.conf').exists() and not broker.exists():
        sys.exit('Máy đã có Mosquitto riêng. Dừng để giữ cấu hình cũ.')
    run('apt-get','update')
    run('apt-get','install','-y','mosquitto','mosquitto-clients','python3-waitress','python3-paho-mqtt','python3-av','python3-pil')
    HOME.mkdir(exist_ok=True, mode=0o755)
    write(broker, 'listener 1883 127.0.0.1\nallow_anonymous true\nmessage_size_limit 16384\n', 0o644)
    write(HOME/'mediamtx', binary, 0o755)
    write(HOME/'server.py', Path(__file__).with_name('server.py').read_bytes(), 0o644)
    write(HOME/'nvt.json', json.dumps(dict(ip=ip, password=password)))
    write(HOME/'nvt-camera.json', json.dumps(dict(
        logLevel='error', rtsp=False, rtmp=False, srt=False,
        hlsAddress=ip+':8888', hlsVariant='mpegts', hlsSegmentCount=5, **HLS,
        webrtcAddress=ip+':8889', webrtcLocalUDPAddress=ip+':8189',
        webrtcAdditionalHosts=[ip], authInternalUsers=[dict(user='admin', **{'pass':password},
        permissions=[dict(action='read', path='c1c')])],
        paths=dict(c1c=dict(source=source, rtspTransport='tcp')))))
    service('nvt-camera','/opt/nvt/mediamtx %d/config','')
    service('nvt','/usr/bin/python3 /opt/nvt/server.py','mosquitto.service')
    run('systemctl','daemon-reload')
    for name in ['mosquitto','nvt-camera','nvt']:
        run('systemctl','enable',name)
        run('systemctl','restart',name)
    import time
    time.sleep(5)
    run('systemctl','is-active','mosquitto','nvt-camera','nvt')
    print('http://'+ip+':8080/ • admin')


if __name__ == '__main__':
    import argparse
    import uuid
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--tune-hls', action='store_true')
    mode.add_argument('--restore-hls', action='store_true')
    mode.add_argument('--upgrade-preview', action='store_true')
    mode.add_argument('--install', action='store_true')
    parser.add_argument('--usb-root-uuid', type=uuid.UUID, help='UUID ext4 của phân vùng 2 trên đầu đọc USB')
    args = parser.parse_args()
    check(str(args.usb_root_uuid) if args.usb_root_uuid else None)
    if args.tune_hls or args.restore_hls:
        tune_hls(args.restore_hls)
    if args.upgrade_preview:
        upgrade_preview()
    if args.install:
        install()

