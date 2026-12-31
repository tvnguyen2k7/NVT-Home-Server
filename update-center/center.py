#!/usr/bin/env python3
"""NVT Update Center: private web UI + isolated, fixed-operation root runner."""
import argparse
import contextlib
import datetime
import getpass
import hashlib
import hmac
import http.client
import http.cookies
import ipaddress
import importlib.util
import json
import os
import pwd
import re
import secrets
import shutil
import socket
import socketserver
import ssl
import stat
import struct
import subprocess as sp
import sys
import tarfile
import tempfile
import threading
import time
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# -I deliberately excludes the script directory; load only the adjacent adapter.
_CF_SPEC = importlib.util.spec_from_file_location('nvt_cloud_workers', Path(__file__).resolve().with_name('cloud_workers.py'))
cf = importlib.util.module_from_spec(_CF_SPEC)
_CF_SPEC.loader.exec_module(cf)
VERSION = '1.0.9'
PASSWORD_MIN = 8
PASSWORD_MAX = 128
BASE = Path('/opt/nvt-update-center')
CONF = Path('/etc/nvt-update-center')
DATA = Path('/var/lib/nvt-update-center')
RUN = Path('/run/nvt-update-center')
SOCK = RUN / 'worker.sock'
USER = 'nvt-update-web'
PORT = 18749
HTTPS_PORT = 9444
LAN_PORT = 9444
LAN_CERT = "lan-server.crt"
LAN_KEY = "lan-server.key"
LAN_CA = "lan-ca.crt"
RFC1918 = tuple(ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))
OWNER = 'tvnguyen2k7'
SSH_HOST = 'github.com ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl\n'
HOME_FILES = ('/opt/nvt/lan.py', '/opt/nvt/admin.py')
BMS_CURRENT = '/opt/nvt-bms-monitor/current'
BMS_FILES = ('tx3_multi_bms.py', 'esp_relay.py', 'tx3_auth.py', 'tx3_poll_test.py', 'pack_math.py',
             'discovery.py', 'pack_names.py', 'pack_settings.py', 'diagnostics.py', 'ota_manager.py',
             'widget_api.py', 'tx3_dashboard.html', 'tx3_config.example.json')
BMS_BRIDGE = '/opt/nvt-bms-app/bms_app_bridge.py'
BMS_TRACK = (BMS_CURRENT, '/etc/systemd/system/nvt-bms-monitor.service', BMS_BRIDGE,
             '/etc/systemd/system/nvt-bms-app.service', '/etc/systemd/system/nvt-bms-monitor.service.d/60-nvt-bms-app.conf',
             '/etc/nvt-bms-app/bridge.env', '/etc/nvt-bms-monitor/android.env', '/etc/nvt-bms-monitor/widget.env')
REMOTE_CODE = '/usr/local/lib/nvt-remote-admin.py'
REMOTE_FILES = (REMOTE_CODE, '/etc/nvt-remote-admin/config.json')
TARGETS = {
    'home': dict(name='NVT Home Server', repo='NVT-Home-Server', branch='main', units=['nvt.service','nvt-admin.service'], paths=HOME_FILES),
    'bms': dict(name='NVT BMS Monitor', repo='bms-private', branch='main', units=['nvt-bms-monitor.service'], paths=BMS_TRACK),
    'remote': dict(name='NVT Remote Admin', repo='NVT-Home-Server', branch='nvt-remote-admin', units=['nvt-remote-admin.service'], paths=REMOTE_FILES),
}
OBSERVE = {'AdGuard Home':'AdGuardHome.service','Tailscale':'tailscaled.service','Cloudflare Dashboard':'nvt-cloud.service','Cloudflare Tunnel':'nvt-link.service','BMS App Bridge':'nvt-bms-app.service'}
SHA = re.compile(r'[0-9a-f]{40}')
SAFE_VERSION = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,39}')
COOKIE = '__Host-nvtupdate'
HUB_ASSETS = {
    '/hub/': ('hub.html','text/html; charset=utf-8'),
    '/hub/app.js': ('hub.js','text/javascript; charset=utf-8'),
    '/hub/style.css': ('hub.css','text/css; charset=utf-8'),
    '/hub/sw.js': ('hub-sw.js','text/javascript; charset=utf-8'),
    '/hub/manifest.webmanifest': ('hub.webmanifest','application/manifest+json'),
    '/hub/icon-192.png': ('hub-192.png','image/png'),
    '/hub/icon-512.png': ('hub-512.png','image/png'),
}
HUB_CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
HUB_CLOUD_KEYS = ('dashboard','admin','bms')
TAILNET_IPV4 = ipaddress.IPv4Network('100.64.0.0/10')


class Error(RuntimeError): pass

def ensure(cond, message):
    if not cond: raise Error(message)

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

def atomic(path, raw, mode=0o600):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.nvt-update-')
    try:
        with os.fdopen(fd,'wb') as out:
            os.fchmod(out.fileno(),mode); out.write(raw); out.flush(); os.fsync(out.fileno())
        os.replace(name,path)
        dfd=os.open(path.parent,os.O_DIRECTORY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    finally:
        if os.path.exists(name): os.unlink(name)

def save(path, data): atomic(path,json.dumps(data,ensure_ascii=False,indent=2).encode())
def read(path): return json.loads(Path(path).read_bytes())
def digest(raw): return hashlib.sha256(raw).hexdigest()
def exists(path): return os.path.lexists(path)

def safe_file(path):
    p=Path(path); s=p.lstat()
    ensure(stat.S_ISREG(s.st_mode) and s.st_uid==0 and not s.st_mode&0o022, 'Tệp hệ thống không an toàn: '+p.name)
    ensure(s.st_size<=32*1024*1024, 'Tệp quá lớn: '+p.name)
    return p

def env():
    return {'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','HOME':'/root','LANG':'C.UTF-8','LC_ALL':'C.UTF-8',
            'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'/dev/null','GIT_TERMINAL_PROMPT':'0',
            'GIT_SSH_COMMAND': '/usr/bin/ssh -F /dev/null -i '+str(CONF/'bms.key')+' -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile='+str(CONF/'github_known_hosts')+' -o GlobalKnownHostsFile=/dev/null -o HostKeyAlgorithms=ssh-ed25519 -o ConnectTimeout=12'}

def command(args, timeout=120, cwd=None, input_text=None, output=None, check=True):
    kw={'cwd':cwd,'env':env(),'timeout':timeout,'check':False,'stderr':sp.STDOUT,'stdout':output if output is not None else sp.PIPE}
    if input_text is None: kw['stdin']=sp.DEVNULL
    else: kw['input']=input_text.encode()
    c=sp.run(args,**kw)
    if check and c.returncode: raise Error('Lệnh '+Path(args[0]).name+' thất bại (mã '+str(c.returncode)+'). Xem nhật ký chi tiết qua SSH.')
    return c

def active(unit): return command(['/usr/bin/systemctl','is-active','--quiet',unit],timeout=6,check=False).returncode==0

def service_state(unit):
    c=command(['/usr/bin/systemctl','show',unit,'--property=LoadState','--property=ActiveState','--value'],timeout=6,check=False)
    lines=c.stdout.decode(errors='replace').splitlines()
    if 'not-found' in lines or not lines: return 'not-installed'
    return 'active' if 'active' in lines else 'inactive'

def ctl(*args,output=None): command(['/usr/bin/systemctl',*args],timeout=150,output=output)

def units(key):
    result=list(TARGETS[key]['units'])
    if key=='bms' and exists('/etc/systemd/system/nvt-bms-app.service'): result.append('nvt-bms-app.service')
    return result

def ota_url():
    p=Path('/etc/nvt-bms-app/bridge.env')
    if not p.exists():return None
    try:
        vals=dict(l.split('=',1) for l in safe_file(p).read_text().splitlines() if '=' in l)
        host=vals.get('NVT_BMS_APP_HOST','')
        if re.fullmatch(r'[a-z0-9][a-z0-9.-]{0,240}\.workers\.dev',host):return 'https://'+host+'/web/'
    except (OSError,ValueError,Error):pass
    return None

def installed_paths(key):
    return {'home':list(HOME_FILES),'bms':[BMS_CURRENT,'/var/lib/nvt-bms-monitor/admin-auth.json'],
            'remote':list(REMOTE_FILES)}[key]

def installed(key): return all(exists(p) for p in installed_paths(key))

def bms_current():
    p=Path(BMS_CURRENT)
    ensure(p.is_symlink() and p.lstat().st_uid==0, 'BMS current không phải symlink của root')
    t=p.resolve(strict=True); ensure(t.parent==Path('/opt/nvt-bms-monitor/releases') and t.is_dir() and t.stat().st_uid==0 and not t.stat().st_mode&0o022,'BMS release không hợp lệ')
    return t

def identity(key):
    if not installed(key): return 'Chưa cài', None
    if key=='home':
        contents=[safe_file(p).read_bytes() for p in HOME_FILES]
        marks=[set(re.findall(rb'nvtRelease(\d+)',b)) for b in contents]
        same=marks[0]&marks[1]
        version=str(max(map(int,same))) if same else 'UI3 / chưa xác định'
        return version,digest(b'\0'.join(contents))
    if key=='bms':
        p=bms_current(); raw=b'\0'.join(safe_file(p/n).read_bytes() if (p/n).exists() else b'' for n in BMS_FILES)
        if exists(BMS_BRIDGE): raw+=b'\0'+safe_file(BMS_BRIDGE).read_bytes()
        match=re.search(rb'server_version\s*=\s*["\']NVT-BMS/([0-9.]+)["\']',safe_file(p/'tx3_multi_bms.py').read_bytes())
        return (match.group(1).decode() if match else 'Release '+p.name[:12]),digest(raw)
    raw=safe_file(REMOTE_CODE).read_bytes();return 'Mã '+digest(raw)[:12],digest(raw)

def fingerprint(key):
    # Guard code, unit and relevant config against changes between check/apply and rollback.
    result={}
    for name in TARGETS[key]['paths']:
        p=Path(name)
        if not exists(p): result[name]=None
        elif name==BMS_CURRENT: result[name]=str(bms_current())
        else: result[name]=digest(safe_file(p).read_bytes())
    return result

def validate_release(key,r):
    required={'version','commit','installer','notes'}
    ensure(isinstance(r,dict) and required<=set(r)<=required|{'worker'}, 'Danh mục phát hành không hợp lệ')
    ensure(key in cf.WORKERS and ('worker' not in r or r['worker']==cf.WORKERS[key][0]), 'File Worker không đúng thành phần')
    ensure(all(isinstance(v,str) for v in r.values()) and SHA.fullmatch(r['commit']) and SAFE_VERSION.fullmatch(r['version']) and len(r['notes'])<=500,'Thông tin phát hành không hợp lệ')
    if key=='home': ensure(re.fullmatch(r'\d{1,4}',r['version']) and r['installer']=='dashboard'+r['version']+'.py','Bộ cài Home chưa được hỗ trợ')
    elif key=='bms': ensure(r['installer']=='update_tx3.sh','Bộ cài BMS chưa được hỗ trợ')
    elif key=='remote':ensure(r['installer']=='nvt_remote_admin.py','Bộ cài Remote Admin chưa được hỗ trợ')
    else: raise Error('Thành phần không hợp lệ')
    return dict(r,worker=cf.WORKERS[key][0])

def private_repo():
    p=CONF/'bms-repo.json'
    ensure(p.is_file(),'Chưa cấu hình kho GitHub BMS riêng')
    repo=read(p).get('repo','')
    ensure(isinstance(repo,str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}',repo) and all(v not in ('.','..') for v in repo.split('/')),'Tên kho BMS không hợp lệ')
    return repo

def mirror(key): return DATA/'git'/TARGETS[key]['repo']

def git(key,*args,output=None,timeout=180):
    return command(['/usr/bin/git','--git-dir='+str(mirror(key)),*args],timeout=timeout,output=output).stdout

def fetch(key, log):
    p=mirror(key);p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if not p.exists(): command(['/usr/bin/git','init','--bare',str(p)],output=log)
    t=TARGETS[key];branch=t['branch'];repo=t['repo']
    if key=='bms':
        ensure((CONF/'bms.key').is_file(),'Chưa cấu hình deploy key BMS trên TX3')
        url='git@github.com:'+private_repo()+'.git'
    else:url='https://github.com/'+OWNER+'/'+repo+'.git'
    git(key,'-c','protocol.file.allow=never','-c','http.sslVerify=true','fetch','--no-tags','--no-recurse-submodules',url,'+refs/heads/'+branch+':refs/heads/'+branch,output=log)

def catalog(log):
    fetch('home',log)
    raw=git('home','show','refs/heads/main:update-center/releases.json')
    ensure(raw and len(raw)<=32*1024,'Danh mục vượt kích thước'); obj=json.loads(raw)
    ensure(obj.get('schema')==1 and isinstance(obj.get('releases'),dict),'Danh mục không tương thích')
    return obj['releases']

def private_bms_release(log):
    # Private repo metadata stays on TX3. Pin the fetched main commit for explicit confirmation.
    fetch('bms',log)
    sha=git('bms','rev-parse','refs/heads/main').decode().strip()
    ensure(SHA.fullmatch(sha),'Commit BMS không hợp lệ')
    source=git('bms','show',sha+':tx3_multi_bms.py')
    match=re.search(rb'server_version\s*=\s*["\']NVT-BMS/([0-9]+(?:\.[0-9]+){1,3})["\']',source)
    ensure(match,'Không đọc được phiên bản BMS trong mã nguồn')
    return validate_release('bms',{'version':match.group(1).decode(),'commit':sha,'installer':'update_tx3.sh','notes':'BMS TX3 và bridge hiện có. Commit nhánh main của repo riêng đã được khóa; giữ dữ liệu, OTA ESP32 riêng.'})

def verify_commit(key,r):
    ref='refs/heads/'+TARGETS[key]['branch']
    ensure(command(['/usr/bin/git','--git-dir='+str(mirror(key)),'merge-base','--is-ancestor',r['commit'],ref],check=False,timeout=30).returncode==0,'Commit không thuộc nhánh đã đăng ký')
    ensure(git(key,'cat-file','-t',r['commit']).strip()==b'commit','Không phải Git commit')

def archive_extract(tf,dest):
    total=0; count=0; seen=set()
    for m in tf:
        count+=1;total+=m.size
        ensure(count<=20000 and total<=128*1024*1024,'Gói phát hành vượt giới hạn')
        p=Path(m.name)
        ensure(not p.is_absolute() and p.parts and '..' not in p.parts and '.git' not in p.parts and m.name not in seen,'Đường dẫn gói không hợp lệ')
        seen.add(m.name);out=dest/p
        if m.isdir():out.mkdir(mode=0o755,parents=True,exist_ok=True)
        else:
            ensure(m.isfile(),'Gói chứa symlink hoặc file đặc biệt')
            out.parent.mkdir(mode=0o755,parents=True,exist_ok=True)
            with tf.extractfile(m) as src, out.open('xb') as f:shutil.copyfileobj(src,f)
            out.chmod(0o755 if m.mode&0o111 else 0o644)

@contextlib.contextmanager
def stage(key,r):
    verify_commit(key,r)
    with tempfile.TemporaryDirectory(prefix='stage-',dir=DATA) as name:
        folder=Path(name); archive=folder/'archive.tar'; src=folder/'src';src.mkdir()
        with archive.open('wb') as out:
            # Do not combine stderr with the tar output.
            c=sp.run(['/usr/bin/git','--git-dir='+str(mirror(key)),'archive','--format=tar',r['commit']],stdout=out,stderr=sp.PIPE,stdin=sp.DEVNULL,env=env(),timeout=120)
            ensure(c.returncode==0,'Git archive thất bại')
        ensure(archive.stat().st_size<=160*1024*1024,'Gói quá lớn')
        with tarfile.open(archive,'r:') as tf:archive_extract(tf,src)
        archive.unlink()
        ensure((src/r['installer']).is_file(),'Thiếu bộ cài')
        yield src

def code_equal(key,r,src):
    if key=='home':
        mark=('nvtRelease'+r['version']).encode()
        return all(mark in safe_file(p).read_bytes() for p in HOME_FILES)
    if key=='remote': return safe_file(REMOTE_CODE).read_bytes()==(src/r['installer']).read_bytes()
    old=bms_current()
    return all((old/n).is_file() and (src/n).is_file() and safe_file(old/n).read_bytes()==(src/n).read_bytes() for n in BMS_FILES) and (not exists(BMS_BRIDGE) or safe_file(BMS_BRIDGE).read_bytes()==(src/'bms_app_bridge.py').read_bytes())

def py(src,name,*args,log,timeout=420,input_text=None):
    ensure((src/name).is_file(),'Thiếu '+name)
    command(['/usr/bin/python3','-I',str(src/name),*args],timeout=timeout,cwd=src,input_text=input_text,output=log)

def preflight(key,r,src,log):
    ensure(installed(key),'Chưa cài thành phần; Update Center chỉ nâng cấp, không cài mới')
    ensure(all(active(u) for u in units(key)),'Dịch vụ hiện tại chưa hoạt động; dừng để kiểm tra')
    ensure(shutil.disk_usage(DATA).free>=512*1024*1024,'Ổ TX3 còn dưới 512 MiB')
    if key=='home':
        version,_=identity(key)
        ensure(not version.isdigit() or int(version)<=int(r['version']),'Từ chối hạ phiên bản Home')
        py(src,r['installer'],'check',log=log,timeout=90)
    elif key=='bms':
        bms_current()
        current,_=identity(key)
        if re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}',current):
            ensure(tuple(map(int,current.split('.')))<=tuple(map(int,r['version'].split('.'))),'Từ chối hạ phiên bản BMS')
        ensure(not exists('/etc/nvt-bms-app/devices.json'),'Bridge đang dùng registry cũ; cần cập nhật qua SSH để di chuyển dữ liệu an toàn')
        for n in ('deploy_tx3.py','bms_app_bridge.py',*filter(lambda n:n.endswith('.py'),BMS_FILES)):
            compile((src/n).read_bytes(),n,'exec')
        ota_idle()
    else:
        compile((src/r['installer']).read_bytes(),r['installer'],'exec')
        ensure(read('/etc/nvt-remote-admin/config.json').get('mode')=='personal','Remote Admin không ở chế độ Personal tương thích')

def http_json(port,path,headers=None,include_server=False):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=4)
    try:
        c.request('GET',path,headers=headers or {});r=c.getresponse()
        body=json.loads(r.read(262144))
        if include_server:return r.status,body,r.getheader('Server','')
        return r.status,body
    finally:c.close()

def legacy_bms_without_ota():
    # The reviewed 0.5.18 release predates TX3-managed OTA (introduced in 0.5.19).
    # A version string alone is insufficient: reject backported/custom OTA code.
    release=bms_current()
    source=safe_file(release/'tx3_multi_bms.py').read_bytes()
    versions=re.findall(rb'server_version\s*=\s*["\']NVT-BMS/([0-9.]+)["\']',source)
    return (versions==[b'0.5.18'] and not exists(release/'ota_manager.py')
            and not re.search(rb'/api/(?:esp/)?ota/|\bota_manager\b|\bOTA\b|\bota\b',source,re.I))

def ota_idle():
    # Existing bridge gate is used locally only; never log or return this credential.
    p=Path('/etc/nvt-bms-monitor/android.env')
    if not p.exists():
        ensure(not exists(BMS_BRIDGE),'Bridge thiếu khóa kiểm tra OTA; cần kiểm tra bằng SSH')
        return  # no bridge; UI explicitly requires operator confirmation
    vals=dict(l.split('=',1) for l in safe_file(p).read_text().splitlines() if '=' in l)
    token=vals.get('NVT_BMS_APP_GATE_TOKEN','')
    ensure(bool(re.fullmatch(r'[0-9a-f]{64}',token)),'Không xác minh được trạng thái OTA')
    headers={'X-NVT-BMS-App-Gate':token,'X-NVT-BMS-App-Role':'admin'}
    status,body,server=http_json(8765,'/api/ota/status',headers,include_server=True)
    if status==404:
        ensure(legacy_bms_without_ota() and server.split(' ',1)[0]=='NVT-BMS/0.5.18'
               and isinstance(body,dict) and body.get('error')=='Không tìm thấy',
               'Không đọc được trạng thái OTA; dừng cập nhật BMS')
        # Confirm the live legacy service recognizes the existing local admin gate.
        # No generic 404/401/403 or unverified response is treated as idle.
        st,session,live=http_json(8765,'/api/session',headers,include_server=True)
        ensure(st==200 and isinstance(session,dict) and session.get('authenticated') is True
               and live.split(' ',1)[0]=='NVT-BMS/0.5.18',
               'Không xác thực được BMS 0.5.18; dừng cập nhật')
        return
    ensure(status==200 and isinstance(body,dict) and 'job' in body,'Không đọc được trạng thái OTA; dừng cập nhật BMS')
    job=body['job']
    ensure(job is None or (isinstance(job,dict) and job.get('state') in ('success','failed')),'ESP32 đang OTA hoặc chưa rõ kết quả; hãy xác minh trước khi cập nhật TX3')

def health(key,log):
    for _ in range(20):
        try:
            ensure(all(active(u) for u in units(key)),'Dịch vụ chưa sẵn sàng')
            if key=='bms':
                st,b=http_json(8765,'/api/health');ensure(st==200 and b.get('status')=='ok' and b.get('service')=='nvt-bms-monitor','BMS health thất bại')
                if exists(BMS_BRIDGE): command(['/usr/bin/python3','-I',BMS_BRIDGE,'status'],timeout=40,output=log)
            elif key=='remote':
                c=http.client.HTTPConnection('127.0.0.1',18748,timeout=3)
                try:c.request('GET','/');ensure(c.getresponse().status==403,'Remote Admin không chặn request chưa xác thực')
                finally:c.close()
            else:
                ip=str(ipaddress.IPv4Address(read('/opt/nvt/nvt.json')['ip']));cert=ssl.PEM_cert_to_DER_cert(safe_file('/opt/nvt/dashboard.crt').read_text())
                for port,path,want in [(8445,'/admin',200),(8446,'/me',401)]:
                    c=http.client.HTTPSConnection(ip,port,timeout=4,context=ssl._create_unverified_context())
                    try:
                        c.connect();ensure(c.sock.getpeercert(True)==cert,'Sai chứng chỉ Dashboard');c.request('GET',path);ensure(c.getresponse().status==want,'Home HTTP health thất bại')
                    finally:c.close()
            return
        except (OSError,ValueError,Error,http.client.HTTPException):time.sleep(1)
    raise Error('Health check không đạt; kiểm tra dịch vụ')

def snapshot(key,folder):
    folder.mkdir(mode=0o700,parents=True,exist_ok=False);meta={}
    for i,name in enumerate(TARGETS[key]['paths']):
        p=Path(name)
        if not exists(p):meta[name]=None
        elif name==BMS_CURRENT:meta[name]={'link':str(bms_current())}
        else:
            safe_file(p);raw=p.read_bytes();f='file-'+str(i);atomic(folder/f,raw)
            meta[name]={'file':f,'mode':stat.S_IMODE(p.stat().st_mode),'sha256':digest(raw)}
    save(folder/'manifest.json',meta)

def restore(key,folder,log):
    meta=read(folder/'manifest.json');ensure(set(meta)==set(TARGETS[key]['paths']),'Backup không hợp lệ')
    # Check every saved file before stopping services.
    for name,record in meta.items():
        if record and 'file' in record:
            p=folder/record['file'];ensure(p.parent==folder and digest(safe_file(p).read_bytes())==record['sha256'],'Backup không toàn vẹn')
        elif record and 'link' in record:
            t=Path(record['link']);ensure(name==BMS_CURRENT and t.parent==Path('/opt/nvt-bms-monitor/releases') and t.is_dir() and not t.is_symlink(),'Release BMS cũ không tồn tại')
    previous=[u for u in units(key) if service_state(u)!='not-installed'];ctl('stop',*previous,output=log)
    for name,rec in meta.items():
        p=Path(name)
        if rec is None: p.unlink(missing_ok=True)
        elif 'link' in rec:
            temp=p.with_name('.nvt-update-rollback');temp.unlink(missing_ok=True);temp.symlink_to(rec['link']);os.replace(temp,p)
        else:atomic(p,(folder/rec['file']).read_bytes(),rec['mode'])
    ctl('daemon-reload',output=log);ctl('start',*units(key),output=log);health(key,log)

def install_release(key,r,src,log):
    if key=='home':py(src,r['installer'],'install',log=log,timeout=360)
    elif key=='bms':
        # Same constituent steps as update_tx3.sh, without sudo or user-writable checkout.
        py(src,'deploy_tx3.py',log=log,timeout=480)
        if exists('/etc/nvt-bms-app/bridge.env'):py(src,'bms_app_bridge.py','upgrade',log=log,timeout=420)
    else:py(src,r['installer'],'upgrade',log=log,input_text='YES\n',timeout=300)
    health(key,log)

def cloud_urls():
    if not exists(CONF/'web.json'):return {}
    auth=read(safe_file(CONF/'web.json'))
    return (auth.get('hub') or {}).get('cloud') or {}

def cloud_config():
    path=CONF/'cloud-workers.json'
    if not exists(path):return None
    p=safe_file(path)
    ensure(stat.S_IMODE(p.stat().st_mode)==0o600,'Quyền tệp Cloudflare phải là root:600')
    return cf.valid_config(read(p))

def cloud_expected(key):
    if cloud_urls().get(cf.WORKERS[key][1]):return True
    if key=='home':return service_state('nvt-cloud.service')!='not-installed'
    if key=='bms':return exists('/etc/nvt-bms-app/bridge.env')
    return installed('remote')

def cloud_client(key):
    cfg=cloud_config()
    if cfg and key in cfg['targets']:
        url=cloud_urls().get(cf.WORKERS[key][1])
        ensure(url and cf.worker_host(url)==cfg['targets'][key],'Địa chỉ Worker đổi; cấu hình Cloudflare lại bằng SSH')
        return cf.Cloud(cfg,key)
    ensure(not cloud_expected(key),'Chưa thiết lập Cloudflare cho thành phần; chạy cloud-configure qua SSH trước khi cập nhật')
    return None

def cloud_check(key,r,src):
    client=cloud_client(key)
    if not client:return {'mode':'none'}
    ensure(r.get('worker')==cf.WORKERS[key][0],'Release chưa ghép Worker đúng thành phần')
    return client.plan(cf.read_source(key,src))

def cloud_summary(plan):
    if not plan:return {'state':'unchecked'}
    if plan.get('mode')=='none':return {'state':'not-used'}
    state='available' if plan.get('needs') else 'current'
    return {'state':state,'installed':plan['before']['sha256'][:12],'release':plan['desired'][:12]}

def cloud_prepare(key,r,src):
    plan=r.get('cloud')
    ensure(isinstance(plan,dict),'Kiểm tra lại release theo cơ chế TX3 + Worker mới')
    client=cloud_client(key)
    if not client:
        ensure(plan=={'mode':'none'},'Cloudflare đã đổi cấu hình; kiểm tra lại')
        return None,None
    ensure(plan.get('mode')=='managed','Cloudflare đã được thiết lập; kiểm tra lại release')
    version=client.prepare(plan,cf.read_source(key,src),r)
    return client,{'before':plan['before'],'new_version':version,'desired':plan['desired'],'attempted':False}

def cloud_record(folder,record):
    if record is not None:save(folder/'cloud.json',record)

def cloud_recover(client,record):
    if not client or not record:return None
    return client.recover(record['before'],record['attempted'],record['new_version'],record['desired'])

def restore_local(key,r,src,folder,log):
    if fingerprint(key)!=r['baseline']:
        if key=='home':
            try:py(src,r['installer'],'rollback',log=log,timeout=360)
            except Exception:restore(key,folder,log)
        else:restore(key,folder,log)
    ensure(fingerprint(key)==r['baseline'],'Mã chưa khôi phục đúng');health(key,log)

class Worker:
    def __init__(self):
        self.path=DATA/'state.json';self.lock=threading.RLock()
        self.state=read(self.path) if self.path.exists() else {'candidates':{},'installed':{},'rollback':{},'job':None,'history':[],'blocked':False}
        if self.state.get('job') and self.state['job']['state']=='running':
            self.state['blocked']=True;self.finish('interrupted','TX3 hoặc worker đã dừng giữa tác vụ. Không tự chạy lại; kiểm tra qua SSH.')
        # Old candidates cannot authorize a combined release.
        stale=[k for k,v in self.state.get('candidates',{}).items() if v.get('result') in ('available','current') and 'cloud' not in v]
        if stale:
            for key in stale:self.state['candidates'].pop(key,None)
            self.persist()
        self.status_cache={};self.status_at=0
    def persist(self):save(self.path,self.state)
    def event(self,message):
        with self.lock:
            j=self.state['job'];j['events'].append({'time':now(),'message':message});j['events']=j['events'][-30:];self.persist()
    def finish(self,state,message):
        with self.lock:
            j=self.state['job'];j.update(state=state,finished=now(),message=message)
            j['events'].append({'time':now(),'message':message})
            self.state['history'].insert(0,dict(j));self.state['history']=self.state['history'][:60];self.persist()
            self.status_at=0
    def status(self):
        with self.lock:
            if time.monotonic()-self.status_at>=8 or not self.status_cache:
                rows={}
                for k,t in TARGETS.items():
                    try:
                        label,fp=identity(k);prev=self.state['installed'].get(k,{})
                        if fp and prev.get('identity')==fp:label=prev['version']
                        rows[k]={'name':t['name'],'version':label,'installed':fp is not None,'services':{u:service_state(u) for u in units(k)}}
                    except (OSError,Error,sp.SubprocessError,ValueError) as e:rows[k]={'name':t['name'],'version':'Không xác định','installed':False,'services':{},'error':str(e)[:180]}
                self.status_cache={'targets':rows,'observe':{name:service_state(unit) for name,unit in OBSERVE.items()}};self.status_at=time.monotonic()
            result=json.loads(json.dumps(self.status_cache))
            for k,row in result['targets'].items():
                cand=self.state['candidates'].get(k,{})
                row['candidate']={f:v for f,v in cand.items() if f in ('version','commit','notes','checked','result','error')}
                row['can_apply']=cand.get('result')=='available' and 'cloud' in cand and not self.state['blocked'] and time.time()-cand.get('epoch',0)<3600
                row['local_current']=cand.get('local_current')
                row['cloud']=cloud_summary(cand.get('cloud'))
                if not cand.get('cloud'):
                    try:
                        if cloud_expected(k):
                            cfg=cloud_config()
                            row['cloud']={'state':'unchecked' if cfg and k in cfg['targets'] else 'setup'}
                    except (OSError,Error,cf.CloudError,ValueError):row['cloud']={'state':'setup'}
                backup=self.state['rollback'].get(k,{})
                row['can_rollback']=bool(backup and 'cloud' in backup) and not self.state['blocked']
            j=self.state.get('job')
            result.update(version=VERSION,job=j,history=self.state['history'],blocked=self.state['blocked'],ota_url=ota_url())
            return json.loads(json.dumps(result))
    def request(self,req):
        ensure(isinstance(req,dict),'Yêu cầu không hợp lệ')
        op=req.get('op');key=req.get('target')
        if op=='status' and set(req)=={'op'}:return self.status()
        ensure(op in ('check','apply','rollback') and (key in TARGETS or op=='check' and key=='all'),'Tác vụ không được hỗ trợ')
        with self.lock:
            ensure(not self.state['blocked'],'Worker bị khóa vì tác vụ gián đoạn; kiểm tra qua SSH')
            ensure(not self.state.get('job') or self.state['job']['state']!='running','Đang có tác vụ khác')
            if op=='check':ensure(set(req)=={'op','target'},'Yêu cầu check không hợp lệ')
            elif op=='apply':
                ensure(set(req)=={'op','target','commit','confirm'} and req['confirm'] is True,'Cần xác nhận cập nhật')
                c=self.state['candidates'].get(key,{})
                ensure(c.get('result')=='available' and 'cloud' in c and c.get('commit')==req['commit'] and time.time()-c.get('epoch',0)<3600,'Kiểm tra lại phiên bản trước khi cập nhật')
            else:
                ensure(set(req)=={'op','target','confirm'} and req['confirm'] is True and 'cloud' in self.state['rollback'].get(key,{}),'Không có bản sao TX3 + Worker để khôi phục')
            jid=time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(4)
            self.state['job']={'id':jid,'op':op,'target':key,'state':'running','started':now(),'events':[]}; self.persist()
            threading.Thread(target=self.run_job,args=(op,key,jid),daemon=True).start()
            return {'accepted':True,'id':jid}
    def check_one(self,k,releases,log):
        self.event('Kiểm tra '+TARGETS[k]['name'])
        r=None
        try:
            ensure(installed(k),'Thành phần chưa cài trên TX3')
            ensure(k=='bms' or k in releases,'Không có danh mục phát hành từ GitHub')
            r=private_bms_release(log) if k=='bms' else validate_release(k,releases[k])
            if k=='remote':fetch(k,log)
            verify_commit(k,r)
            with stage(k,r) as src:
                local_same=code_equal(k,r,src)
                plan=cloud_check(k,r,src)
                if not local_same or plan.get('needs'):preflight(k,r,src,log)
                else:health(k,log)
            same=local_same and not plan.get('needs')
            val=dict(r,checked=now(),epoch=time.time(),result='current' if same else 'available',
                     baseline=fingerprint(k),cloud=plan,local_current=local_same)
            with self.lock:
                self.state['candidates'][k]=val
                if local_same:self.state['installed'][k]={'version':r['version'],'commit':r['commit'],'identity':identity(k)[1]}
                self.persist();self.status_at=0
            self.event(('Worker đã khớp release' if not plan.get('needs') else 'Worker có mã đi kèm cần cập nhật') if plan['mode']=='managed' else 'Không dùng Cloudflare cho thành phần này')
            self.event('Đã ở phiên bản '+r['version'] if same else 'Có bản '+r['version']+' · '+r['commit'][:12]);return True
        except Exception as e:
            with self.lock:
                self.state['candidates'][k]={**({f:r[f] for f in ('version','commit','notes')} if r else {}),'result':'error','checked':now(),'error':str(e)[:240]}; self.persist()
            self.event('Không sẵn sàng: '+str(e)[:240]);return False

    def apply(self,key,jid,log):
        with self.lock:r=dict(self.state['candidates'][key]);previous=dict(self.state['installed'].get(key,{}))
        ensure(r['baseline']==fingerprint(key),'Mã hoặc cấu hình đã thay đổi từ lần kiểm tra; hãy kiểm tra lại')
        with stage(key,r) as src:
            self.event('Xác minh đúng Git commit '+r['commit'][:12]);preflight(key,r,src,log)
            local_change=not code_equal(key,r,src)
            ensure(local_change== (not r['local_current']),'Trạng thái TX3 đã thay đổi; kiểm tra lại')
            ensure(local_change or r['cloud'].get('needs'),'Phiên bản này đã được cài')
            # Upload inactive before changing local services.
            client,cloud=cloud_prepare(key,r,src)
            if client:self.event('Worker đã xác minh; '+('đã tải version chưa chuyển traffic' if r['cloud']['needs'] else 'mã hiện tại khớp release'))
            folder=DATA/'backups'/jid;snapshot(key,folder);cloud_record(folder,cloud)
            self.event('Đã chụp bản sao mã/đơn vị dịch vụ; giữ dữ liệu ứng dụng')
            with self.lock:self.state['job']['backup']=jid;self.persist()
            try:
                if local_change:
                    self.event('Đang cài TX3 và kiểm tra khởi động…');install_release(key,r,src,log)
                    ensure(code_equal(key,r,src),'Mã đã cài không khớp bản phát hành')
                else:health(key,log);self.event('TX3 đã đúng bản; chỉ đồng bộ Worker')
                if client:
                    if r['cloud']['needs']:
                        self.event('Chuyển Worker sang version đi kèm release')
                        cloud['attempted']=True;cloud_record(folder,cloud)
                        cloud['after']=client.deploy(cloud['before'],cloud['new_version'],cloud['desired'],cloud['before']['config'])
                        cloud_record(folder,cloud)
                    else:
                        client.verify(cloud['before']);cloud['after']=cloud['before'];cloud_record(folder,cloud)
                    client.probe();self.event('Cloudflare: version và kiểm tra HTTPS chưa đăng nhập đạt')
            except Exception:
                self.event('Lỗi cập nhật; thử khôi phục cả TX3 và Worker nếu đã thay đổi')
                errors=[]
                if client:
                    try:
                        cloud_recover(client,cloud)
                        self.event('Worker đã ở version trước')
                    except Exception:errors.append('Worker chưa xác minh khôi phục')
                try:
                    if local_change:restore_local(key,r,src,folder,log)
                    else:health(key,log)
                    self.event('TX3 đã khôi phục/giữ nguyên và health check đạt')
                except Exception:errors.append('TX3 chưa khôi phục đúng')
                if errors:
                    with self.lock:self.state['blocked']=True;self.persist()
                    self.event('; '.join(errors)+'; kiểm tra bằng SSH')
                raise Error('Cập nhật TX3/Worker không thành công; xem các bước khôi phục.')
        record={'backup':jid,'release':{f:r[f] for f in ('version','commit','installer','notes','worker')},
                'after':fingerprint(key),'before_local':r['baseline'],'previous':previous,'local_change':local_change,'cloud':cloud}
        with self.lock:
            self.state['rollback'][key]=record
            self.state['installed'][key]={'version':r['version'],'commit':r['commit'],'identity':identity(key)[1]}
            self.state['candidates'][key]['result']='current'
            self.state['candidates'][key]['local_current']=True
            if cloud:self.state['candidates'][key]['cloud'].update(before=cloud['after'],needs=False)
            self.persist()
        self.event('Health check đạt; release '+r['version']+' được đồng bộ')

    def rollback(self,key,jid,log):
        with self.lock:r=dict(self.state['rollback'][key])
        ensure(r['after']==fingerprint(key),'Thành phần đã thay đổi sau cập nhật; không ghi đè để khôi phục')
        if key=='bms':ota_idle()
        ensure('cloud' in r,'Bản sao cũ không có thông tin Worker; kiểm tra thủ công')
        client=cloud_client(key);cloud=r['cloud']
        ensure(bool(client)==bool(cloud),'Cấu hình Cloudflare đã thay đổi; không tự khôi phục')
        if client:
            client.verify(cloud['after'])
            prior=client.version(cloud['before']['version'])
            ensure(prior['sha256']==cloud['before']['sha256'] and prior['config']==cloud['before']['config'],'Version Worker cũ không còn đúng')
        self.event('Đang khôi phục TX3 và Worker của lần cập nhật gần nhất')
        previous_backup=DATA/'backups'/r['backup'];current_backup=DATA/'backups'/jid
        snapshot(key,current_backup)
        recovery=None
        if client:
            recovery={'before':cloud['after'],'new_version':cloud['before']['version'],'desired':cloud['before']['sha256'],'attempted':False}
            cloud_record(current_backup,recovery)
        try:
            if r['local_change']:
                if key=='home':
                    with stage(key,r['release']) as src:py(src,r['release']['installer'],'rollback',log=log,timeout=360)
                    health(key,log)
                else:restore(key,previous_backup,log)
            ensure(fingerprint(key)==r['before_local'],'TX3 chưa trở về đúng mã trước cập nhật')
            if client:
                if cloud['before']['version']!=cloud['after']['version']:
                    recovery['attempted']=True;cloud_record(current_backup,recovery)
                    recovery['after']=client.deploy(cloud['after'],cloud['before']['version'],cloud['before']['sha256'],cloud['before']['config'])
                    cloud_record(current_backup,recovery)
                else:client.verify(cloud['after'])
                client.probe()
            health(key,log)
        except Exception:
            errors=[]
            if client:
                try:
                    restored=cloud_recover(client,recovery)
                    with self.lock:self.state['rollback'][key]['cloud']['after']=restored;self.persist()
                except Exception:errors.append('Cloudflare')
            try:
                if fingerprint(key)!=r['after']:restore(key,current_backup,log)
                ensure(fingerprint(key)==r['after'],'Mã không đúng sau khôi phục');health(key,log)
            except Exception:errors.append('TX3')
            if errors:
                with self.lock:self.state['blocked']=True;self.persist()
                self.event('Cần kiểm tra qua SSH: '+', '.join(errors)+'; worker đã khóa')
            else:self.event('Khôi phục không thành công; giữ lại cả TX3 và Worker trước thao tác')
            raise Error('Khôi phục không thành công; xem kết quả từng thành phần')
        with self.lock:
            self.state['rollback'].pop(key,None);self.state['candidates'].pop(key,None)
            if r['previous']:self.state['installed'][key]=r['previous']
            else:self.state['installed'].pop(key,None)
            self.persist()
        self.event('Khôi phục xong TX3 và Worker. Dữ liệu ứng dụng không bị chép đè.')

    def run_job(self,op,key,jid):
        log_dir=DATA/'logs';log_dir.mkdir(mode=0o700,exist_ok=True)
        try:
            with (log_dir/(jid+'.log')).open('xb') as log:
                os.chmod(log.name,0o600)
                if op=='check':
                    releases={}
                    if key!='bms':
                        try:releases=catalog(log)
                        except Exception as e:
                            self.event('Không đọc được danh mục Home/Remote: '+str(e)[:160])
                    outcomes=[self.check_one(k,releases,log) for k in (TARGETS if key=='all' else (key,))]
                    self.finish('success' if all(outcomes) else 'failed','Đã kiểm tra' if all(outcomes) else 'Một hoặc nhiều thành phần chưa sẵn sàng');return
                if op=='apply':self.apply(key,jid,log)
                else:self.rollback(key,jid,log)
                self.finish('success','Hoàn tất')
        except Exception as e:
            self.finish('failed',str(e)[:240]);print('Job',jid,'failed:',type(e).__name__,flush=True)
        finally:
            # Keep detailed logs only on the box; exported web history contains no installer output.
            logs=sorted(log_dir.glob('*.log'),key=lambda p:p.name,reverse=True)
            for p in logs[60:]:p.unlink(missing_ok=True)

class WorkerHandler(socketserver.StreamRequestHandler):
    def handle(self):
        self.request.settimeout(8)
        try:
            pid,uid,gid=struct.unpack('3i',self.request.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            ensure(uid==self.server.web_uid,'Permission denied')
            raw=self.rfile.readline(8193);ensure(len(raw)<=8192 and raw.endswith(b'\n'),'Request too large')
            result=self.server.worker.request(json.loads(raw));reply={'ok':True,'data':result}
        except Exception as e:reply={'ok':False,'error':str(e)[:240]}
        try:self.wfile.write(json.dumps(reply,ensure_ascii=False).encode()+b'\n')
        except OSError:pass

class WorkerServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True

def serve_worker():
    ensure(os.geteuid()==0,'Worker phải chạy root');info=pwd.getpwnam(USER)
    ensure(RUN.is_dir(),'RuntimeDirectory missing');os.chown(RUN,0,info.pw_gid);os.chmod(RUN,0o750)
    SOCK.unlink(missing_ok=True)
    with WorkerServer(str(SOCK),WorkerHandler) as server:
        server.web_uid=info.pw_uid;server.worker=Worker();os.chown(SOCK,0,info.pw_gid);os.chmod(SOCK,0o660)
        server.serve_forever()

def rpc(req):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.settimeout(80);s.connect(str(SOCK));s.sendall(json.dumps(req).encode()+b'\n')
        with s.makefile('rb') as f:raw=f.readline(524289)
    ensure(len(raw)<=524288,'Phản hồi worker quá lớn'); obj=json.loads(raw)
    ensure(obj.get('ok'),obj.get('error','Worker chưa sẵn sàng'));return obj['data']

class Sessions:
    def __init__(self):self.lock=threading.Lock();self.tokens={};self.attempts=[]
    def login(self,pw,auth,scope=None):
        with self.lock:
            t=time.monotonic();self.attempts=[x for x in self.attempts if t-x<120]
            if len(self.attempts)>=5:raise Error('Thử quá nhiều lần, hãy đợi 2 phút')
            self.attempts.append(t)
            if not isinstance(pw,str) or not PASSWORD_MIN<=len(pw)<=PASSWORD_MAX:return None
            want=hashlib.pbkdf2_hmac('sha256',pw.encode(),bytes.fromhex(auth['salt']),310000).hex()
            if not hmac.compare_digest(want,auth['hash']):return None
            self.attempts=[];self.tokens={k:v for k,v in self.tokens.items() if v[0]>t}
            if len(self.tokens)>=20:self.tokens.pop(next(iter(self.tokens)))
            token=secrets.token_urlsafe(32);self.tokens[token]=(t+1800,scope);return token
    def valid(self,token,scope=None):
        with self.lock:
            value=self.tokens.get(token)
            return bool(value and value[0]>time.monotonic() and value[1]==scope)
    def revoke(self,token,scope=None):
        with self.lock:
            value=self.tokens.get(token)
            if value and value[1]==scope:self.tokens.pop(token,None)

class WebHandler(BaseHTTPRequestHandler):
    server_version='NVT-Update';sys_version=''
    def setup(self):super().setup();self.connection.settimeout(12)
    def log_message(self,*a):pass
    def reply(self,status,body,kind='application/json; charset=utf-8',extra=None):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status)
        for k,v in {'Content-Type':kind,'Content-Length':str(len(body)),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",**(extra or {})}.items():self.send_header(k,v)
        self.end_headers();self.wfile.write(body)
    def token(self):
        try:
            cookie=http.cookies.SimpleCookie(self.headers.get('Cookie',''));return cookie[COOKIE].value if COOKIE in cookie else ''
        except http.cookies.CookieError:return ''
    def validate_host(self):
        host=self.headers.get('Host','').lower()
        if getattr(self.server,'channel','tailscale')=='lan':
            return host==self.server.host
        # The HTTP loopback backend is only for Tailscale Serve, never the LAN.
        expected=self.server.host or ''
        return host in (expected,expected.split(':')[0],f'127.0.0.1:{PORT}',f'localhost:{PORT}') and bool(host)
    def lan_access(self):
        if getattr(self.server,'channel','tailscale')!='lan' or not self.validate_host():return False
        try:
            peer=ipaddress.IPv4Address(self.client_address[0])
            local=ipaddress.IPv4Address(self.connection.getsockname()[0])
            network=self.server.network
            if not any(network.subnet_of(n) for n in RFC1918) or peer not in network or local not in network:return False
            if peer in (network.network_address,network.broadcast_address,local):return False
            if any(k.lower() in ('forwarded','via','x-real-ip','cf-connecting-ip') or k.lower().startswith('x-forwarded-') for k in self.headers):return False
            return True
        except (ValueError,AttributeError,OSError):return False
    def authenticated(self):
        return self.lan_access() or self.server.sessions.valid(self.token(),self.server.host)
    def body(self):
        ensure(self.headers.get('Transfer-Encoding') is None,'Không chấp nhận chunked request')
        ensure(self.headers.get('Content-Type','').split(';')[0]=='application/json','Yêu cầu JSON')
        n=int(self.headers.get('Content-Length','0'));ensure(0<n<=8192,'Kích thước yêu cầu không hợp lệ')
        return json.loads(self.rfile.read(n))
    def do_GET(self):
        if not self.validate_host():return self.reply(403,{'error':'Host không hợp lệ'})
        if self.path == '/hub':
            return self.reply(302,b'',extra={'Location':'/hub/'})
        if self.path in HUB_ASSETS:
            name,kind=HUB_ASSETS[self.path]
            return self.reply(200,(BASE/name).read_bytes(),kind,{'Content-Security-Policy':HUB_CSP})
        if self.path=='/api/hub':
            if not self.authenticated():
                return self.reply(401,{'error':'Cần đăng nhập Update Center để lấy danh sách liên kết'})
            return self.reply(200,hub_catalog(self.server.auth))
        if self.path=='/lan-ca.crt':
            # Download the public CA ONLY through the existing Tailscale HTTPS origin.
            if getattr(self.server,'channel','tailscale')!='tailscale' or not self.server.host or not self.server.auth.get('lan'):
                return self.reply(404,{'error':'Chưa bật chứng chỉ LAN'})
            try:return self.reply(200,(CONF/LAN_CA).read_bytes(),'application/x-x509-ca-cert',{'Content-Disposition':'attachment; filename="NVT-Update-LAN-CA.crt"'})
            except OSError:return self.reply(404,{'error':'Không tìm thấy chứng chỉ LAN'})
        pages={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
        if self.path in pages:
            p,kind=pages[self.path];return self.reply(200,(BASE/p).read_bytes(),kind)
        if self.path not in ('/api/status','/api/history'):return self.reply(404,{'error':'Không tìm thấy'})
        if not self.authenticated():return self.reply(401,{'error':'Cần đăng nhập'})
        try:
            data=rpc({'op':'status'})
            data.update(access={'cloudflare':edge_url(self.server.auth),'lan':lan_url(self.server.auth.get('lan')), 'tailscale':('https://'+self.server.auth['host']+'/') if self.server.auth.get('host') else None,'channel':getattr(self.server,'channel','tailscale'),'passwordless':self.lan_access()})
            if self.path=='/api/history':return self.reply(200,{'version':VERSION,'history':data['history']},extra={'Content-Disposition':'attachment; filename="nvt-update-history.json"'})
            return self.reply(200,data)
        except (OSError,Error,ValueError):return self.reply(503,{'error':'Worker chưa sẵn sàng; thử lại'})
    def do_POST(self):
        if not self.server.host or not self.validate_host() or self.headers.get('Origin')!='https://'+self.server.host or self.headers.get('X-NVT-Request')!='1':return self.reply(403,{'error':'Yêu cầu không cùng nguồn HTTPS'})
        try:
            data=self.body();ensure(isinstance(data,dict),'Yêu cầu không hợp lệ')
            if self.path=='/api/login':
                ensure(set(data)=={'password'},'Yêu cầu không hợp lệ')
                token=self.server.sessions.login(data['password'],getattr(self.server,'login_auth',self.server.auth),self.server.host)
                if not token:return self.reply(401,{'error':'Mật khẩu không đúng'})
                return self.reply(200,{'ok':True},extra={'Set-Cookie':COOKIE+'='+token+'; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=1800'})
            if not self.authenticated():return self.reply(401,{'error':'Cần đăng nhập'})
            if self.path=='/api/logout':
                self.server.sessions.revoke(self.token(),self.server.host);return self.reply(200,{'ok':True},extra={'Set-Cookie':COOKIE+'=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0'})
            if self.path!='/api/action':return self.reply(404,{'error':'Không tìm thấy'})
            ensure(data.get('op') in ('check','apply','rollback'),'Tác vụ không hợp lệ')
            return self.reply(202,rpc(data))
        except (Error,OSError,ValueError,TypeError) as e:return self.reply(400,{'error':str(e)[:220]})

def cloud_hub_url(value):
    if value == 'off': return None
    ensure(isinstance(value,str) and 0<len(value)<=512 and not any(ch.isspace() or ord(ch)<32 for ch in value),'URL Cloudflare không hợp lệ')
    u=urlsplit(value)
    ensure(u.scheme=='https' and u.hostname and re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+',u.hostname)
           and not u.username and not u.password and u.port in (None,443) and not u.query and not u.fragment
           and '\\' not in value,'URL Cloudflare phải là HTTPS, không chứa tài khoản, token hoặc truy vấn')
    return value.rstrip('/')+'/'

def hub_tail_ip():
    c=command(['/usr/bin/tailscale','ip','-4'],timeout=8)
    ip=ipaddress.IPv4Address(c.stdout.decode().strip())
    ensure(ip in TAILNET_IPV4,'IP Tailscale không hợp lệ')
    return str(ip)

def configure_hub(args,old):
    saved=dict(old.get('hub') or {})
    cloud=dict(saved.get('cloud') or {})
    for key in HUB_CLOUD_KEYS:
        value=getattr(args,'hub_cloud_'+key,None)
        if value is not None:
            url=cloud_hub_url(value)
            if url:cloud[key]=url
            else:cloud.pop(key,None)
    saved['cloud']=cloud
    try:saved['tail_ip']=hub_tail_ip()
    except (Error,OSError,ValueError,sp.SubprocessError):pass
    return saved

def hub_catalog(auth):
    # All personal URL values are derived locally or passed privately at install time.
    # No network requests, credentials, service tokens or secrets are returned.
    lan=auth.get('lan');host=auth.get('host')
    ip=lan['ip'] if lan else None
    dns=host.split(':')[0] if host else None
    hub=auth.get('hub') or {};cloud=hub.get('cloud') or {}
    tail_ip=hub.get('tail_ip')
    bms_url=cloud.get('bms','').rstrip('/')
    def opt(label,url):
        return {'label':label,'url':url} if url else None
    def row(key,local,remote):
        return {'id':key,'lan':[v for v in local if v],'remote':[v for v in remote if v]}
    return {'schema':1,'services':[
        row('dashboard',[opt('Mở Dashboard',f'https://{ip}:8446/' if ip else None)],
            [opt('Cloudflare',cloud.get('dashboard')),opt('Tailscale',f'https://{dns}:8446/' if dns else None)]),
        row('admin',[opt('Mở Admin',f'https://{ip}:8445/admin' if ip else None)],
            [opt('Remote Admin · Cloudflare',cloud.get('admin')),opt('Admin · Tailscale',f'https://{dns}:9443/admin' if dns else None)]),
        row('bms',[opt('Mở BMS Monitor',f'http://{ip}:8765/' if ip else None)],
            [opt('BMS Web · Cloudflare',bms_url.removesuffix('/web')+'/web/' if bms_url else None),
             opt('BMS Monitor · Tailscale',f'http://{tail_ip}:8765/' if tail_ip else None)]),
        row('update',[opt('Mở Update Center',lan_url(lan))],
            [opt('Cloudflare',edge_url(auth)),opt('Tailscale','https://'+host+'/' if host else None)])
    ]}

def lan_url(lan):
    if not lan:return None
    return 'https://'+str(lan['ip'])+':'+str(lan['port'])+'/'

def private_lan(ip,network):
    ip=ipaddress.IPv4Address(ip);network=ipaddress.IPv4Network(network)
    ensure(ip in network and ip not in (network.network_address,network.broadcast_address)
           and any(network.subnet_of(n) for n in RFC1918),'LAN phải là IP IPv4 nội bộ RFC1918, không dùng IP Tailscale hoặc IP công cộng')
    return ip,network

class LanHTTPServer(ThreadingHTTPServer):
    def __init__(self,lan,auth,sessions,ctx):
        ip,network=private_lan(lan['ip'],lan['network'])
        self.network=network;self.channel='lan';self.host=str(ip)+':'+str(lan['port'])
        self.auth=auth;self.sessions=sessions;self.ctx=ctx;self.slots=threading.BoundedSemaphore(24)
        super().__init__((str(ip),lan['port']),WebHandler)
    def get_request(self):
        raw,peer=super().get_request()
        try:
            # Socket peer address, not a spoofable forwarded header. Refuse before TLS.
            if ipaddress.IPv4Address(peer[0]) not in self.network:raise OSError('Ngoài subnet LAN')
            raw.settimeout(12)
            return self.ctx.wrap_socket(raw,server_side=True,do_handshake_on_connect=False),peer
        except BaseException:
            raw.close();raise
    def process_request(self,request,client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request);return
        try:super().process_request(request,client_address)
        except BaseException:self.slots.release();raise
    def process_request_thread(self,request,client_address):
        try:super().process_request_thread(request,client_address)
        finally:self.slots.release()
    def handle_error(self,request,client_address):
        # TLS negotiation failures (e.g. a phone that has not imported the CA)
        # are expected and must not flood the journal with tracebacks.
        if isinstance(sys.exc_info()[1],(ssl.SSLError,ConnectionError,TimeoutError)):return
        super().handle_error(request,client_address)

def lan_tls_context(cert,key):
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(cert),str(key));return ctx

def lan_loop(auth,sessions):
    lan=auth['lan']
    while True:
        try:
            with LanHTTPServer(lan,auth,sessions,lan_tls_context(CONF/LAN_CERT,CONF/LAN_KEY)) as server:
                print('LAN HTTPS: '+lan_url(lan),flush=True);server.serve_forever()
        except (OSError,ValueError,Error,ssl.SSLError) as e:
            # LAN may not yet have its reserved address after boot. Keep remote working.
            print('LAN HTTPS chưa sẵn sàng: '+str(e)[:160],flush=True);time.sleep(15)

EDGE_PORT=18750

def edge_url(auth):
    return 'https://'+auth['edge']['host']+'/' if auth.get('edge') else None

def edge_settings(host,team,aud,email):
    host=host.strip().lower()
    team=team.strip().lower().removeprefix('https://').rstrip('/').removesuffix('.cloudflareaccess.com')
    email=email.strip().lower()
    ensure(cf.HOST.fullmatch(host),'Cần hostname Worker riêng dạng ten.team.workers.dev')
    ensure(re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',team),'Tên team không hợp lệ')
    ensure(re.fullmatch(r'[a-f0-9]{64}',aud),'Cần AUD 64 ký tự của ứng dụng Access riêng cho Hub')
    ensure(re.fullmatch(r'[^@\s]+@[^@\s]+',email),'Email không hợp lệ')
    return dict(host=host,issuer='https://'+team+'.cloudflareaccess.com',aud=aud,email=email)

class EdgeAccess:
    def __init__(self,cfg):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        self.cfg=cfg
        self.keys=jwt.PyJWKClient(cfg['issuer']+'/cdn-cgi/access/certs',timeout=6)
    def allowed(self,headers):
        import jwt
        if headers.get_all('X-NVT-Site')!=[self.cfg['host']]:return False
        tokens=headers.get_all('X-NVT-Access') or []
        if len(tokens)!=1 or not 1<=len(tokens[0])<=8192:return False
        try:
            token=tokens[0]
            key=self.keys.get_signing_key_from_jwt(token).key
            claims=jwt.decode(token,key,algorithms=['RS256'],issuer=self.cfg['issuer'],audience=self.cfg['aud'],
                              options={'require':['exp','iat','iss','aud','email','sub']})
            return claims.get('type')=='app' and claims['email'].lower()==self.cfg['email']
        except Exception:return False

class EdgeHandler(WebHandler):
    def validate_host(self):
        return self.server.access.allowed(self.headers)

def edge_server(auth,sessions):
    cfg=auth['edge']
    direct=cfg.get('mode')=='direct'
    access=DirectAccess(cfg) if direct else EdgeAccess(cfg)
    server=ThreadingHTTPServer(('127.0.0.1',EDGE_PORT),EdgeHandler)
    server.channel='cloudflare';server.host=auth['edge']['host'];server.auth=auth
    server.sessions=Sessions() if direct else sessions;server.access=access
    if direct:server.login_auth=cfg
    return server

def edge_challenge(host,issuer):
    c=http.client.HTTPSConnection(host,timeout=10)
    try:
        c.request('GET','/hub/',headers={'Accept':'text/html'})
        response=c.getresponse()
        loc=urlsplit(response.getheader('Location',''))
        ensure(response.status in (302,303,307,308) and loc.scheme=='https' and loc.hostname==urlsplit(issuer).hostname
               and loc.path.startswith('/cdn-cgi/access/login'),'Chưa thấy Access chuyển tới đúng team. Kiểm tra Access trước khi bật.')
    finally:c.close()

class DirectAccess:
    # Identifies the VPC site only. All private endpoints still require a session.
    def __init__(self,cfg):
        ensure(cf.HOST.fullmatch(cfg['host']) and cfg['hash'] and cfg['salt'] and 'issuer' not in cfg,'Cấu hình Hub không hợp lệ')
        self.host=cfg['host']
    def allowed(self,headers):
        return headers.get_all('X-NVT-Site')==[self.host]

def direct_settings(host,auth):
    host=host.strip().lower()
    ensure(cf.HOST.fullmatch(host),'Cần hostname Worker Hub dạng ten.team.workers.dev')
    ensure(all(urlsplit(v).hostname!=host for v in cloud_urls().values()),'Phải dùng Worker riêng cho Hub')
    pw=getpass.getpass(f'Tạo mật khẩu từ xa riêng cho Hub và Update Center ({PASSWORD_MIN}–{PASSWORD_MAX} ký tự): ')
    ensure(PASSWORD_MIN<=len(pw.strip())<=PASSWORD_MAX and len(pw)<=PASSWORD_MAX,f'Cần {PASSWORD_MIN}–{PASSWORD_MAX} ký tự')
    ensure(not Sessions().login(pw,auth),'Không dùng lại mật khẩu LAN')
    ensure(pw==getpass.getpass('Nhập lại mật khẩu từ xa: '),'Hai mật khẩu không trùng nhau')
    salt=secrets.token_bytes(16)
    return dict(mode='direct',host=host,salt=salt.hex(),hash=hashlib.pbkdf2_hmac('sha256',pw.encode(),salt,310000).hex())

def direct_probe(host):
    conn=http.client.HTTPSConnection(host,timeout=12)
    try:
        conn.request('GET','/api/hub')
        r=conn.getresponse()
        ensure(r.status==401 and 'Cần đăng nhập' in json.loads(r.read(4096)).get('error',''),'Không xác minh được trang đăng nhập NVT')
    finally:conn.close()

def edge_configure(disable=False,direct=None):
    auth=read(safe_file(CONF/'web.json'));old=dict(auth)
    info=pwd.getpwnam(USER)
    if disable:auth.pop('edge',None)
    elif direct is not None:auth['edge']=direct_settings(direct,auth)
    else:
        cfg=edge_settings(input('Hostname Worker Hub (không kèm https://): '),input('Zero Trust team: '),
                          input('AUD ứng dụng Access Hub: ').strip(),input('Email chủ TX3: '))
        urls=cloud_urls()
        ensure(all(urlsplit(v).hostname!=cfg['host'] for v in urls.values()),'Phải dùng Worker riêng cho Hub')
        try:EdgeAccess(cfg)
        except ImportError:raise Error('Cần cài python3-jwt và python3-cryptography') from None
        edge_challenge(cfg['host'],cfg['issuer'])
        auth['edge']=cfg
    state=read(DATA/'state.json') if (DATA/'state.json').exists() else {}
    ensure(not state.get('job') or state['job']['state']!='running','Chờ tác vụ hiện tại hoàn tất')
    try:
        write_auth(auth,info);ctl('restart','nvt-update-web.service')
        if not disable:
            for _ in range(12):
                try:
                    status,obj=http_json(EDGE_PORT,'/api/status')
                    if status==403 and obj.get('error')=='Host không hợp lệ':break
                except (OSError,ValueError,http.client.HTTPException):pass
                time.sleep(1)
            else:raise Error('Không xác nhận được cổng Hub riêng')
    except Exception:
        write_auth(old,info);ctl('restart','nvt-update-web.service');raise
    if disable:print('Đã tắt truy cập Hub qua Cloudflare trên TX3.');return
    if direct is not None:
        print(edge_url(auth)+'hub/')
        try:direct_probe(auth['edge']['host'])
        except Exception:print('Đã lưu trên TX3. Chưa xác minh được Worker, kiểm tra HUB và hub-publish.')
        else:print('Worker đã kết nối TX3 và yêu cầu đăng nhập NVT.')
        return
    print('TX3 đã bật kiểm tra Access. Cần Worker HUB và kiểm tra đăng nhập thực tế.')
    print(edge_url(auth)+'hub/')

def edge_publish():
    auth=read(safe_file(CONF/'web.json'));cfg=auth.get('edge')
    ensure(cfg,'Chạy hub-configure trước')
    direct=cfg.get('mode')=='direct'
    if not direct:edge_challenge(cfg['host'],cfg['issuer'])
    current=cloud_config()
    ensure(current,'Chưa có token Workers. Chạy cloud-configure hoặc dùng bản Worker thủ công.')
    ensure(all(h.split('.')[0]!=cfg['host'].split('.')[0] for h in current['targets'].values()),'Worker trùng thành phần khác')
    ensure(all(h.split('.',1)[1]==cfg['host'].split('.',1)[1] for h in current['targets'].values()),'Worker phải cùng tài khoản workers.dev')
    client=cf.Cloud(dict(current,targets={'hub':cfg['host']}),'hub')
    raw=safe_file(BASE/'hub_worker.mjs').read_bytes()
    plan=client.plan(raw)
    if not plan['needs']:print('Worker Hub đã đúng mã');return
    print('Worker riêng:',cfg['host'],'· thay mã hiện tại bằng NVT Hub',VERSION)
    ensure(input('Xác nhận đúng Worker mới dành riêng cho Hub, gõ HUB: ')=='HUB','Đã hủy')
    vid=client.prepare(plan,raw,{'version':VERSION,'commit':digest(raw)})
    old=plan['before']
    save(DATA/'hub-worker-previous.json',dict(before=old,new_version=vid,desired=plan['desired']))
    try:
        client.deploy(old,vid,plan['desired'],old['config'])
        if direct:direct_probe(cfg['host'])
        else:edge_challenge(cfg['host'],cfg['issuer'])
    except Exception:
        client.recover(old,True,vid,plan['desired']);raise
    print('Đã triển khai Worker. Kiểm tra đăng nhập từ 4G:',edge_url(auth)+'hub/')

def serve_web():
    ensure(os.geteuid()!=0,'Không chạy web bằng root')
    auth=read(CONF/'web.json');sessions=Sessions()
    with ThreadingHTTPServer(('127.0.0.1',PORT),WebHandler) as server:
        if auth.get('edge'):
            try:
                edge=edge_server(auth,sessions)
                threading.Thread(target=edge.serve_forever,daemon=True).start()
            except Exception:print('Cloudflare Hub chưa sẵn sàng, giữ LAN/Tailscale',flush=True)
        server.sessions=sessions;server.auth=auth;server.host=auth.get('host');server.channel='tailscale'
        if auth.get('lan'):threading.Thread(target=lan_loop,args=(auth,sessions),daemon=True).start()
        server.serve_forever()

WORKER_UNIT='''# NVT Update Center managed unit
[Unit]
Description=NVT Update Center privileged fixed-operation runner
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
ExecStart=/usr/bin/python3 -I /opt/nvt-update-center/center.py worker
RuntimeDirectory=nvt-update-center
RuntimeDirectoryMode=0750
UMask=0077
Restart=on-failure
RestartSec=5
TimeoutStopSec=30
[Install]
WantedBy=multi-user.target
'''
WEB_UNIT='''# NVT Update Center managed unit
[Unit]
Description=NVT Update Center private web
After=nvt-update-worker.service network-online.target
Wants=network-online.target
Requires=nvt-update-worker.service
[Service]
Type=simple
User=nvt-update-web
Group=nvt-update-web
ExecStart=/usr/bin/python3 -I /opt/nvt-update-center/center.py web
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectHome=yes
ProtectSystem=strict
RestrictAddressFamilies=AF_UNIX AF_INET
InaccessiblePaths=/var/lib/nvt-update-center
[Install]
WantedBy=multi-user.target
'''
UNIT_FILES={'nvt-update-worker.service':WORKER_UNIT,'nvt-update-web.service':WEB_UNIT}

def tailscale_host():
    c=command(['/usr/bin/tailscale','status','--json'],timeout=12);obj=json.loads(c.stdout)
    host=obj.get('Self',{}).get('DNSName','').rstrip('.').lower()
    ensure(obj.get('BackendState')=='Running' and re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+\.ts\.net',host),'Tailscale chưa kết nối hoặc chưa có MagicDNS')
    return host+':'+str(HTTPS_PORT)

def lan_configuration(ip,port):
    ip=ipaddress.IPv4Address(ip)
    ensure(isinstance(port,int) and 1024<=port<=65535 and port!=PORT,'Cổng LAN HTTPS không hợp lệ')
    iptool=shutil.which('ip');ensure(iptool,'Cần lệnh ip để xác minh địa chỉ LAN')
    data=json.loads(command([iptool,'-j','-4','addr','show'],timeout=10).stdout)
    for interface in data:
        if interface.get('ifname') in ('lo','tailscale0'):continue
        for addr in interface.get('addr_info',[]):
            if addr.get('local')!=str(ip) or addr.get('scope')!='global':continue
            network=ipaddress.IPv4Interface(str(ip)+'/'+str(addr['prefixlen'])).network
            private_lan(ip,network)
            return {'ip':str(ip),'network':str(network),'port':port}
    raise Error('IP LAN không được gán trên TX3; kiểm tra IP trong cấu hình Home Server')

def selected_access(args,old):
    existing=old.get('lan')
    if args.disable_lan:
        ensure(args.lan_ip is None and args.lan_port is None,'Không dùng địa chỉ LAN khi đã tắt LAN')
        lan=None
    elif args.enable_lan or existing:
        ip=args.lan_ip or (existing or {}).get('ip') or read(safe_file('/opt/nvt/nvt.json'))['ip']
        port=args.lan_port if args.lan_port is not None else (existing or {}).get('port',LAN_PORT)
        lan=lan_configuration(ip,port)
    else:
        ensure(args.lan_ip is None and args.lan_port is None,'Dùng --enable-lan để cấu hình IP/cổng LAN')
        lan=None
    try: host=tailscale_host()
    except (Error,OSError,ValueError,sp.SubprocessError):
        host=old.get('host')
        ensure(lan or host,'Tailscale chưa sẵn sàng; hoặc dùng --enable-lan')
        if host:ensure(re.fullmatch(r'[a-z0-9-]+\.[a-z0-9-]+\.ts\.net:'+str(HTTPS_PORT),host),'Hostname Tailscale đã lưu không hợp lệ')
        print('Tailscale chưa sẵn sàng; giữ cấu hình truy cập từ xa đã lưu (nếu có).')
    return host,lan

def cert_valid(ip,ca,cert,key):
    try:
        for path in (ca,cert,key):safe_file(path)
        ensure(not key.stat().st_mode&0o007,'Khóa TLS LAN phải giữ riêng')
        # Validate both the hostname/IP and expiry; no regeneration during routine upgrades.
        command(['/usr/bin/openssl','verify','-CAfile',str(ca),'-verify_ip',ip,str(cert)],timeout=12)
        for path in (ca,cert):command(['/usr/bin/openssl','x509','-checkend','1209600','-noout','-in',str(path)],timeout=12)
        lan_tls_context(cert,key)
        return True
    except (Error,OSError,ValueError,sp.SubprocessError,ssl.SSLError):return False

def prepare_lan_tls(lan):
    if not lan:return {},False
    ip=lan['ip'];ca=CONF/LAN_CA;cert=CONF/LAN_CERT;key=CONF/LAN_KEY
    if cert_valid(ip,ca,cert,key):return {},False
    ensure(shutil.which('openssl'),'Thiếu openssl để tạo HTTPS LAN')
    with tempfile.TemporaryDirectory(prefix='.lan-tls-',dir=CONF) as temp:
        d=Path(temp);ca_key=d/'ca.key';ca_crt=d/'ca.crt';leaf_key=d/'server.key';leaf_crt=d/'server.crt';csr=d/'server.csr';ext=d/'leaf.cnf'
        # A separate CA signs exactly one leaf. The CA signing key stays in this
        # root-only temporary directory and is discarded; only the leaf key is installed.
        command(['/usr/bin/openssl','req','-x509','-newkey','rsa:2048','-nodes','-sha256','-days','365',
            '-subj','/CN=NVT Update Center LAN CA','-keyout',str(ca_key),'-out',str(ca_crt),
            '-addext','basicConstraints=critical,CA:TRUE,pathlen:0','-addext','keyUsage=critical,keyCertSign,cRLSign',
            '-addext','nameConstraints=critical,permitted;IP:'+ip+'/255.255.255.255'],timeout=60)
        command(['/usr/bin/openssl','req','-new','-newkey','rsa:2048','-nodes','-sha256','-subj','/CN='+ip,
                 '-keyout',str(leaf_key),'-out',str(csr)],timeout=60)
        ext.write_text('basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectAltName=IP:'+ip+'\n')
        command(['/usr/bin/openssl','x509','-req','-in',str(csr),'-CA',str(ca_crt),'-CAkey',str(ca_key),
                 '-CAcreateserial','-days','365','-sha256','-extfile',str(ext),'-out',str(leaf_crt)],timeout=40)
        leaf_key.chmod(0o600)
        ensure(cert_valid(ip,ca_crt,leaf_crt,leaf_key),'Chứng chỉ HTTPS LAN mới không hợp lệ')
        return {ca:ca_crt.read_bytes(),cert:leaf_crt.read_bytes(),key:leaf_key.read_bytes()},True

def lan_probe(lan):
    if not lan:return
    ctx=ssl.create_default_context(cafile=str(CONF/LAN_CA))
    conn=http.client.HTTPSConnection(lan['ip'],lan['port'],context=ctx,timeout=4)
    try:
        conn.request('GET','/api/hub')
        # A connection originating on TX3 itself is not a trusted browser.
        ensure(conn.getresponse().status==401,'LAN HTTPS backend phải yêu cầu đăng nhập')
    finally:conn.close()

def display_access(host,lan):
    if lan:
        print('LAN: '+lan_url(lan)+' (không cần Tailscale)')
        if (CONF/LAN_CA).is_file():
            fp=command(['/usr/bin/openssl','x509','-in',str(CONF/LAN_CA),'-noout','-fingerprint','-sha256'],timeout=10).stdout.decode().strip()
            print('Chứng chỉ LAN CA '+fp)
        if host:print('Tải CA qua Tailscale HTTPS: https://'+host+'/lan-ca.crt')
    if host:print('Từ xa: https://'+host+'/ (Tailscale ON). Không dùng Funnel.')

def new_auth(host):
    pw=getpass.getpass(f'Tạo mật khẩu riêng cho NVT Update Center ({PASSWORD_MIN}–{PASSWORD_MAX} ký tự): ')
    ensure(PASSWORD_MIN<=len(pw)<=PASSWORD_MAX,f'Mật khẩu cần từ {PASSWORD_MIN} đến {PASSWORD_MAX} ký tự')
    ensure(pw==getpass.getpass('Nhập lại mật khẩu: '),'Hai mật khẩu không trùng nhau')
    salt=secrets.token_bytes(16);return {'host':host,'salt':salt.hex(),'hash':hashlib.pbkdf2_hmac('sha256',pw.encode(),salt,310000).hex()}

def write_auth(auth,info):
    atomic(CONF/'web.json',json.dumps(auth).encode(),0o640);os.chown(CONF/'web.json',0,info.pw_gid)

def configure_bms_repo(repo):
    if repo:
        ensure(re.fullmatch(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}',repo) and all(v not in ('.','..') for v in repo.split('/')),'Dùng owner/repository của kho BMS riêng')
        previous=read(CONF/'bms-repo.json').get('repo') if (CONF/'bms-repo.json').exists() else None
        ensure(not previous or previous==repo,'Kho BMS đã cấu hình; không tự thay đổi kho đang quản lý')
        save(CONF/'bms-repo.json',{'repo':repo})

def import_key():
    # Explicit opt-in; re-use existing read-only per-repository deploy key without showing it.
    repo=private_repo()
    info=pwd.getpwnam('nvt'); source=Path(info.pw_dir)/'.ssh/nvt_bms_deploy'
    ensure(source.is_file() and not source.is_symlink() and source.stat().st_uid==info.pw_uid and not source.stat().st_mode&0o077,'Không tìm thấy deploy key BMS riêng hoặc quyền file không đúng')
    ensure(source.stat().st_size<=32768,'Deploy key không hợp lệ')
    ensure(CONF.is_dir() and not CONF.is_symlink() and CONF.stat().st_uid==0,'Cài Update Center trước')
    old=(CONF/'bms.key').read_bytes() if (CONF/'bms.key').exists() else None
    atomic(CONF/'bms.key',source.read_bytes(),0o600);atomic(CONF/'github_known_hosts',SSH_HOST.encode(),0o600)
    # Verify remote authentication before enabling BMS updates. No private key is printed.
    result=command(['/usr/bin/git','ls-remote','--exit-code','git@github.com:'+repo+'.git','refs/heads/main'],timeout=35,check=False)
    if result.returncode!=0:
        if old is None:(CONF/'bms.key').unlink(missing_ok=True)
        else:atomic(CONF/'bms.key',old)
        raise Error('Deploy key BMS chưa dùng được. Kiểm tra SSH/GitHub rồi chạy lại import-bms-key.')
    print('BMS deploy key: kết nối GitHub OK')

def pre_install(args):
    ensure(os.geteuid()==0,'Chạy sudo python3 -I update-center/center.py ...')
    ensure(sys.version_info>=(3,9),'Cần Python 3.9+');ensure(Path('/run/systemd/system').is_dir(),'Cần Linux systemd trên TX3')
    for exe in ('git','ssh','systemctl','python3'):ensure(shutil.which(exe), 'Thiếu '+exe)
    ensure(shutil.disk_usage('/var/lib').free>=512*1024*1024,'Ổ còn dưới 512 MiB')
    for p in (BASE,CONF,DATA):
        if exists(p):ensure(p.is_dir() and not p.is_symlink() and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Thư mục đã tồn tại không an toàn: '+str(p))
    for name in UNIT_FILES:
        p=Path('/etc/systemd/system')/name
        if exists(p):ensure(safe_file(p).read_text().startswith('# NVT Update Center managed unit'),'Không ghi đè unit khác')
    old=read(safe_file(CONF/'web.json')) if exists(CONF/'web.json') else {}
    host,lan=selected_access(args,old)
    if host:print('Tailscale: '+host)
    if lan:
        ensure(shutil.which('openssl'),'Thiếu openssl để tạo HTTPS LAN')
        print('LAN: '+lan_url(lan)+' · subnet '+lan['network'])
    print('Home:',installed('home'),'BMS:',installed('bms'),'Remote Admin:',installed('remote'))
    return host,lan

def setup(args):
    host,lan=pre_install(args); src=Path(__file__).resolve().parent
    files=['center.py','cloud_workers.py','hub_worker.mjs','index.html','style.css','app.js']+[asset[0] for asset in HUB_ASSETS.values()]
    for n in files:ensure((src/n).is_file(),'Thiếu '+n)
    compile((src/'center.py').read_bytes(),'center.py','exec')
    state=read(DATA/'state.json') if (DATA/'state.json').exists() else {}
    ensure(not state.get('job') or state['job']['state']!='running','Có tác vụ đang chạy; không nâng cấp Update Center')
    try:info=pwd.getpwnam(USER)
    except KeyError:
        command(['/usr/sbin/useradd','--system','--user-group','--no-create-home','--home-dir','/nonexistent','--shell','/usr/sbin/nologin',USER]);info=pwd.getpwnam(USER)
    ensure(info.pw_uid!=0 and info.pw_shell=='/usr/sbin/nologin','Tài khoản web không hợp lệ')
    for p,mode in [(BASE,0o755),(CONF,0o750),(DATA,0o700)]:p.mkdir(mode=mode,exist_ok=True);os.chmod(p,mode)
    os.chown(CONF,0,info.pw_gid)
    old_auth=read(safe_file(CONF/'web.json')) if exists(CONF/'web.json') else None
    auth=dict(old_auth) if old_auth else new_auth(host)
    auth.update(host=host,lan=lan,hub=configure_hub(args,auth))
    tls_files,new_ca=prepare_lan_tls(lan)
    if args.import_bms_key:
        try:
            configure_bms_repo(args.bms_repo);import_key()
        except Error as e:print('Cảnh báo:',e,'(Home/Remote vẫn có thể dùng).')
    paths={BASE/n:(src/n).read_bytes() for n in files}
    paths.update({Path('/etc/systemd/system')/n:v.encode() for n,v in UNIT_FILES.items()})
    managed={p:(raw,0o644,0) for p,raw in paths.items()}
    managed[CONF/'web.json']=(json.dumps(auth).encode(),0o640,info.pw_gid)
    for p,raw in tls_files.items():managed[p]=(raw,0o640 if p.name==LAN_KEY else 0o644,info.pw_gid if p.name==LAN_KEY else 0)
    # Back up permissions/group as well as bytes, including old authentication and TLS files.
    before={}
    for p in managed:
        if exists(p):
            f=safe_file(p);st=f.stat();before[p]=(f.read_bytes(),stat.S_IMODE(st.st_mode),st.st_gid)
        else:before[p]=None
    was=all(active(n) for n in UNIT_FILES)
    if was:
        ctl('stop','nvt-update-web.service')
        current=read(DATA/'state.json') if (DATA/'state.json').exists() else {}
        if current.get('job') and current['job']['state']=='running':
            ctl('start','nvt-update-web.service');raise Error('Có tác vụ vừa bắt đầu; không cập nhật Update Center')
        ctl('stop','nvt-update-worker.service')
    try:
        for p,(raw,mode,gid) in managed.items():atomic(p,raw,mode);os.chown(p,0,gid)
        ctl('daemon-reload');ctl('enable','--now','nvt-update-worker.service','nvt-update-web.service')
        for _ in range(15):
            if SOCK.exists():
                try:
                    c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=3)
                    try:
                        c.request('GET','/api/status');ensure(c.getresponse().status==401,'Web phải yêu cầu đăng nhập')
                    finally:c.close()
                    ensure(all(active(n) for n in UNIT_FILES),'Dịch vụ không active');lan_probe(lan);break
                except (OSError,Error,ssl.SSLError,http.client.HTTPException):pass
            time.sleep(1)
        else:raise Error('Update Center health check lỗi')
    except BaseException:
        command(['/usr/bin/systemctl','stop','nvt-update-web.service','nvt-update-worker.service'],check=False)
        if not was:command(['/usr/bin/systemctl','disable','nvt-update-web.service','nvt-update-worker.service'],check=False)
        for p,item in before.items():
            if item is None:p.unlink(missing_ok=True)
            else:
                raw,mode,gid=item;atomic(p,raw,mode);os.chown(p,0,gid)
        ctl('daemon-reload')
        if was:ctl('start','nvt-update-worker.service','nvt-update-web.service')
        raise
    print('NVT UPDATE CENTER '+VERSION+' OK · nội bộ 127.0.0.1:'+str(PORT))
    if new_ca:print('Đã tạo CA LAN riêng mới. Tải/cài chứng chỉ CA công khai trên điện thoại một lần để xác thực HTTPS.')
    if host:
        print('Nếu chưa cấu hình Tailscale Serve, kiểm tra sudo tailscale serve status trước:')
        print('sudo tailscale serve --bg --https='+str(HTTPS_PORT)+' http://127.0.0.1:'+str(PORT))
    display_access(host,lan)

def configure_cloud():
    ensure(sys.stdin.isatty(),'Chạy cloud-configure trong phiên SSH tương tác để token không hiện trên màn hình')
    urls=cloud_urls()
    ensure(urls,'Chưa có địa chỉ Cloudflare trong NVT Hub')
    old=cloud_config()
    account=input('Cloudflare Account ID'+(' (Enter để giữ ID hiện tại)' if old else '')+': ').strip().lower()
    if not account and old:account=old['account']
    token=getpass.getpass('Cloudflare API token (không hiện ký tự): ').strip()
    cfg=cf.config_from_hub(account,token,urls)
    # GET only before committing the credential; no upload/deployment in setup.
    for key in cfg['targets']:
        cf.Cloud(cfg,key).inspect()
        print(TARGETS[key]['name']+': đã xác minh Worker và binding hiện tại')
    state=read(DATA/'state.json') if (DATA/'state.json').exists() else {}
    ensure(not state.get('job') or state['job']['state']!='running','Có tác vụ đang chạy')
    ensure(input('Lưu token root-only trên TX3, ghép Worker với release tương ứng? Gõ YES: ')=='YES','Đã hủy')
    ctl('stop','nvt-update-web.service')
    try:
        state=read(DATA/'state.json') if (DATA/'state.json').exists() else {}
        ensure(not state.get('job') or state['job']['state']!='running','Có tác vụ vừa bắt đầu; không thay cấu hình')
        ctl('stop','nvt-update-worker.service')
        try:
            atomic(CONF/'cloud-workers.json',json.dumps(cfg,ensure_ascii=False).encode(),0o600)
            if state:
                state['candidates']={};save(DATA/'state.json',state)
        finally:ctl('start','nvt-update-worker.service')
    finally:ctl('start','nvt-update-web.service')
    print('NVT CLOUDFLARE CONFIG OK · chưa triển khai Worker. Mở Update Center và Kiểm tra tất cả.')

def cloud_status():
    cfg=cloud_config();ensure(cfg,'Chưa cấu hình Cloudflare')
    for key in cfg['targets']:
        snap,_=cloud_client(key).inspect()
        print(TARGETS[key]['name']+': Worker đang chạy · mã '+snap['sha256'][:12])

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['check','install','worker','web','status','password','import-bms-key','clear-interrupted','cloud-configure','cloud-status','hub-configure','hub-direct','hub-disable','hub-publish']);p.add_argument('--import-bms-key',action='store_true');p.add_argument('--bms-repo',help='Kho BMS private dạng owner/repo (lưu riêng trên TX3)'); g=p.add_mutually_exclusive_group();g.add_argument('--enable-lan',action='store_true');g.add_argument('--disable-lan',action='store_true');p.add_argument('--lan-ip');p.add_argument('--lan-port',type=int)
    for key in HUB_CLOUD_KEYS:p.add_argument('--hub-cloud-'+key,help='URL HTTPS riêng của '+key+' (off để xóa, chỉ lưu ở TX3)')
    p.add_argument('--hub-host')
    a=p.parse_args()
    if a.action=='worker':return serve_worker()
    if a.action=='web':return serve_web()
    ensure(os.geteuid()==0,'Chạy với sudo')
    if a.action=='check':pre_install(a);return
    if a.action=='install':setup(a);return
    if a.action=='hub-direct':edge_configure(direct=a.hub_host or input('Hostname Worker Hub: '));return
    if a.action=='hub-configure':edge_configure();return
    if a.action=='hub-disable':edge_configure(True);return
    if a.action=='hub-publish':edge_publish();return
    if a.action=='cloud-configure':configure_cloud();return
    if a.action=='cloud-status':cloud_status();return
    if a.action=='status':
        for u in UNIT_FILES:print(u,service_state(u))
        if (DATA/'state.json').exists():
            obj=read(DATA/'state.json');print(json.dumps({'blocked':obj['blocked'],'job':obj['job']},ensure_ascii=False,indent=2))
        if exists(CONF/'web.json'):
            auth=read(safe_file(CONF/'web.json'));display_access(auth.get('host'),auth.get('lan'))
            if auth.get('lan'):
                try:lan_probe(auth['lan']);print('LAN HTTPS: OK')
                except (OSError,Error,ssl.SSLError,http.client.HTTPException) as e:print('LAN HTTPS: chưa sẵn sàng · '+str(e))
        return
    if a.action=='password':
        old=read(safe_file(CONF/'web.json'));old.update(new_auth(old.get('host')))
        write_auth(old,pwd.getpwnam(USER));ctl('restart','nvt-update-web.service');return
    if a.action=='import-bms-key':configure_bms_repo(a.bms_repo);import_key();return
    if a.action=='clear-interrupted':
        obj=read(DATA/'state.json');ensure(obj.get('blocked') and (not obj.get('job') or obj['job']['state']!='running'),'Chỉ mở khóa sau tác vụ gián đoạn hoặc lỗi khôi phục')
        ensure(input('Chỉ dùng sau khi kiểm tra dịch vụ và bản sao lưu qua SSH. Gõ CLEAR: ')=='CLEAR','Đã hủy')
        ctl('stop','nvt-update-web.service','nvt-update-worker.service')
        try:
            obj=read(DATA/'state.json');ensure(not obj.get('job') or obj['job']['state']!='running','Tác vụ còn đang chạy');obj['blocked']=False;obj['candidates']={};save(DATA/'state.json',obj)
        finally:ctl('start','nvt-update-worker.service','nvt-update-web.service')

if __name__=='__main__':
    try:main()
    except (Error,cf.CloudError,OSError,ValueError,http.client.HTTPException,sp.SubprocessError) as e:sys.exit(str(e))
