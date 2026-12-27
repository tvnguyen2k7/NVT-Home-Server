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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = '1.0.2'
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
    ensure(isinstance(r,dict) and set(r)=={'version','commit','installer','notes'}, 'Danh mục phát hành không hợp lệ')
    ensure(all(isinstance(v,str) for v in r.values()) and SHA.fullmatch(r['commit']) and SAFE_VERSION.fullmatch(r['version']) and len(r['notes'])<=500,'Thông tin phát hành không hợp lệ')
    if key=='home': ensure(re.fullmatch(r'\d{1,4}',r['version']) and r['installer']=='dashboard'+r['version']+'.py','Bộ cài Home chưa được hỗ trợ')
    elif key=='bms': ensure(r['installer']=='update_tx3.sh','Bộ cài BMS chưa được hỗ trợ')
    elif key=='remote':ensure(r['installer']=='nvt_remote_admin.py','Bộ cài Remote Admin chưa được hỗ trợ')
    else: raise Error('Thành phần không hợp lệ')
    return dict(r)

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

class Worker:
    def __init__(self):
        self.path=DATA/'state.json';self.lock=threading.RLock()
        self.state=read(self.path) if self.path.exists() else {'candidates':{},'installed':{},'rollback':{},'job':None,'history':[],'blocked':False}
        if self.state.get('job') and self.state['job']['state']=='running':
            self.state['blocked']=True;self.finish('interrupted','TX3 hoặc worker đã dừng giữa tác vụ. Không tự chạy lại; kiểm tra qua SSH.')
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
                row['can_apply']=cand.get('result')=='available' and not self.state['blocked'] and time.time()-cand.get('epoch',0)<3600
                row['can_rollback']=k in self.state['rollback'] and not self.state['blocked']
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
                ensure(c.get('result')=='available' and c.get('commit')==req['commit'] and time.time()-c.get('epoch',0)<3600,'Kiểm tra lại phiên bản trước khi cập nhật')
            else:
                ensure(set(req)=={'op','target','confirm'} and req['confirm'] is True and key in self.state['rollback'],'Không có phiên bản để khôi phục')
            jid=time.strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(4)
            self.state['job']={'id':jid,'op':op,'target':key,'state':'running','started':now(),'events':[]}; self.persist()
            threading.Thread(target=self.run_job,args=(op,key,jid),daemon=True).start()
            return {'accepted':True,'id':jid}
    def check_one(self,k,releases,log):
        self.event('Kiểm tra '+TARGETS[k]['name'])
        try:
            ensure(installed(k),'Thành phần chưa cài trên TX3')
            ensure(k=='bms' or k in releases,'Không có danh mục phát hành từ GitHub')
            r=private_bms_release(log) if k=='bms' else validate_release(k,releases[k])
            if k=='remote':fetch(k,log)
            verify_commit(k,r)
            with stage(k,r) as src:
                same=code_equal(k,r,src)
                if not same:preflight(k,r,src,log)
                else:health(k,log)
            val=dict(r,checked=now(),epoch=time.time(),result='current' if same else 'available',baseline=fingerprint(k))
            with self.lock:
                self.state['candidates'][k]=val
                if same:self.state['installed'][k]={'version':r['version'],'commit':r['commit'],'identity':identity(k)[1]}
                self.persist();self.status_at=0
            self.event('Đã ở phiên bản '+r['version'] if same else 'Có bản '+r['version']+' · '+r['commit'][:12]);return True
        except Exception as e:
            with self.lock:
                self.state['candidates'][k]={'result':'error','checked':now(),'error':str(e)[:240]}; self.persist()
            self.event('Không sẵn sàng: '+str(e)[:240]);return False
    def apply(self,key,jid,log):
        with self.lock:r=dict(self.state['candidates'][key]);previous=dict(self.state['installed'].get(key,{}))
        ensure(r['baseline']==fingerprint(key),'Mã hoặc cấu hình đã thay đổi từ lần kiểm tra; hãy kiểm tra lại')
        with stage(key,r) as src:
            self.event('Xác minh đúng Git commit '+r['commit'][:12]);preflight(key,r,src,log)
            ensure(not code_equal(key,r,src),'Phiên bản này đã được cài')
            folder=DATA/'backups'/jid; snapshot(key,folder)
            self.event('Đã chụp bản sao mã/đơn vị dịch vụ; giữ dữ liệu ứng dụng')
            with self.lock:self.state['job']['backup']=jid;self.persist()
            try:
                self.event('Đang cài đặt và kiểm tra khởi động…');install_release(key,r,src,log)
                ensure(code_equal(key,r,src),'Mã đã cài không khớp bản phát hành')
            except Exception:
                self.event('Cài đặt lỗi; xác minh và thử khôi phục mã trước đó')
                try:
                    if fingerprint(key)!=r['baseline']:
                        if key=='home':
                            # Home installer has its own guarded rollback and special backup lifecycle.
                            try:py(src,r['installer'],'rollback',log=log,timeout=360)
                            except Exception:restore(key,folder,log)
                        else:restore(key,folder,log)
                    ensure(fingerprint(key)==r['baseline'],'Mã chưa khôi phục đúng');health(key,log)
                    self.event('Mã trước đã được khôi phục, health check đạt')
                except Exception as rollback_error:
                    with self.lock:self.state['blocked']=True;self.persist()
                    self.event('Chưa khôi phục được; cần SSH: '+str(rollback_error)[:180])
                raise Error('Cập nhật không thành công; xem các bước và trạng thái khôi phục.')
        record={'backup':jid,'release':{f:r[f] for f in ('version','commit','installer','notes')},'after':fingerprint(key),'previous':previous}
        with self.lock:
            self.state['rollback'][key]=record
            self.state['installed'][key]={'version':r['version'],'commit':r['commit'],'identity':identity(key)[1]}
            self.state['candidates'][key]['result']='current';self.persist()
        self.event('Health check đạt; phiên bản '+r['version']+' đang hoạt động')
    def rollback(self,key,jid,log):
        with self.lock:r=dict(self.state['rollback'][key])
        ensure(r['after']==fingerprint(key),'Thành phần đã thay đổi sau cập nhật; không ghi đè để khôi phục')
        if key=='bms':ota_idle()
        self.event('Đang khôi phục mã trước lần cập nhật gần nhất')
        previous_backup=DATA/'backups'/r['backup']; current_backup=DATA/'backups'/jid
        snapshot(key,current_backup)
        try:
            if key=='home':
                with stage(key,r['release']) as src:py(src,r['release']['installer'],'rollback',log=log,timeout=360)
                health(key,log)
            else:restore(key,previous_backup,log)
        except Exception:
            try:
                if fingerprint(key)!=r['after']:restore(key,current_backup,log)
                health(key,log);self.event('Khôi phục không thành công; đã giữ lại mã trước thao tác')
            except Exception:
                with self.lock:self.state['blocked']=True;self.persist()
                self.event('Cần kiểm tra bằng SSH; worker đã khóa')
            raise
        with self.lock:
            self.state['rollback'].pop(key,None);self.state['candidates'].pop(key,None)
            if r['previous']:self.state['installed'][key]=r['previous']
            else:self.state['installed'].pop(key,None)
            self.persist()
        self.event('Khôi phục xong; health check đạt. Dữ liệu ứng dụng không bị chép đè.')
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
    def login(self,pw,auth):
        with self.lock:
            t=time.monotonic();self.attempts=[x for x in self.attempts if t-x<120]
            if len(self.attempts)>=5:raise Error('Thử quá nhiều lần, hãy đợi 2 phút')
            self.attempts.append(t)
            if not isinstance(pw,str) or not PASSWORD_MIN<=len(pw)<=PASSWORD_MAX:return None
            want=hashlib.pbkdf2_hmac('sha256',pw.encode(),bytes.fromhex(auth['salt']),310000).hex()
            if not hmac.compare_digest(want,auth['hash']):return None
            self.attempts=[];self.tokens={k:v for k,v in self.tokens.items() if v>t}
            if len(self.tokens)>=20:self.tokens.pop(next(iter(self.tokens)))
            token=secrets.token_urlsafe(32);self.tokens[token]=t+1800;return token
    def valid(self,token):
        with self.lock:return bool(token and self.tokens.get(token,0)>time.monotonic())
    def revoke(self,token):
        with self.lock:self.tokens.pop(token,None)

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
        # Tailscale Serve can preserve external Host or set backend Host.
        return self.headers.get('Host','').lower() in (self.server.host,self.server.host.split(':')[0],f'127.0.0.1:{PORT}',f'localhost:{PORT}')
    def body(self):
        ensure(self.headers.get('Transfer-Encoding') is None,'Không chấp nhận chunked request')
        ensure(self.headers.get('Content-Type','').split(';')[0]=='application/json','Yêu cầu JSON')
        n=int(self.headers.get('Content-Length','0'));ensure(0<n<=8192,'Kích thước yêu cầu không hợp lệ')
        return json.loads(self.rfile.read(n))
    def do_GET(self):
        if not self.validate_host():return self.reply(403,{'error':'Host không hợp lệ'})
        pages={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8')}
        if self.path in pages:
            p,kind=pages[self.path];return self.reply(200,(BASE/p).read_bytes(),kind)
        if self.path not in ('/api/status','/api/history'):return self.reply(404,{'error':'Không tìm thấy'})
        if not self.server.sessions.valid(self.token()):return self.reply(401,{'error':'Cần đăng nhập'})
        try:
            data=rpc({'op':'status'})
            if self.path=='/api/history':return self.reply(200,{'version':VERSION,'history':data['history']},extra={'Content-Disposition':'attachment; filename="nvt-update-history.json"'})
            return self.reply(200,data)
        except (OSError,Error,ValueError):return self.reply(503,{'error':'Worker chưa sẵn sàng; thử lại'})
    def do_POST(self):
        if not self.validate_host() or self.headers.get('Origin')!='https://'+self.server.host or self.headers.get('X-NVT-Request')!='1':return self.reply(403,{'error':'Yêu cầu không cùng nguồn HTTPS'})
        try:
            data=self.body();ensure(isinstance(data,dict),'Yêu cầu không hợp lệ')
            if self.path=='/api/login':
                ensure(set(data)=={'password'},'Yêu cầu không hợp lệ')
                token=self.server.sessions.login(data['password'],self.server.auth)
                if not token:return self.reply(401,{'error':'Mật khẩu không đúng'})
                return self.reply(200,{'ok':True},extra={'Set-Cookie':COOKIE+'='+token+'; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=1800'})
            if not self.server.sessions.valid(self.token()):return self.reply(401,{'error':'Cần đăng nhập'})
            if self.path=='/api/logout':
                self.server.sessions.revoke(self.token());return self.reply(200,{'ok':True},extra={'Set-Cookie':COOKIE+'=; Path=/; Secure; HttpOnly; SameSite=Strict; Max-Age=0'})
            if self.path!='/api/action':return self.reply(404,{'error':'Không tìm thấy'})
            ensure(data.get('op') in ('check','apply','rollback'),'Tác vụ không hợp lệ')
            return self.reply(202,rpc(data))
        except (Error,OSError,ValueError,TypeError) as e:return self.reply(400,{'error':str(e)[:220]})

def serve_web():
    ensure(os.geteuid()!=0,'Không chạy web bằng root')
    auth=read(CONF/'web.json')
    with ThreadingHTTPServer(('127.0.0.1',PORT),WebHandler) as server:
        server.sessions=Sessions();server.auth=auth;server.host=auth['host'];server.serve_forever()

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
After=nvt-update-worker.service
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

def pre_install():
    ensure(os.geteuid()==0,'Chạy sudo python3 -I update-center/center.py ...')
    ensure(sys.version_info>=(3,9),'Cần Python 3.9+');ensure(Path('/run/systemd/system').is_dir(),'Cần Linux systemd trên TX3')
    for exe in ('git','ssh','systemctl','tailscale','python3'):ensure(shutil.which(exe), 'Thiếu '+exe)
    ensure(shutil.disk_usage('/var/lib').free>=512*1024*1024,'Ổ còn dưới 512 MiB')
    for p in (BASE,CONF,DATA):
        if exists(p):ensure(p.is_dir() and not p.is_symlink() and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Thư mục đã tồn tại không an toàn: '+str(p))
    for name in UNIT_FILES:
        p=Path('/etc/systemd/system')/name
        if exists(p):ensure(safe_file(p).read_text().startswith('# NVT Update Center managed unit'),'Không ghi đè unit khác')
    host=tailscale_host()
    print('TX3: Tailscale OK · '+host);print('Home:',installed('home'),'BMS:',installed('bms'),'Remote Admin:',installed('remote'))
    return host

def setup(args):
    host=pre_install(); src=Path(__file__).resolve().parent
    files=['center.py','index.html','style.css','app.js']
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
    if not (CONF/'web.json').exists():write_auth(new_auth(host),info)
    else:
        auth=read(safe_file(CONF/'web.json'));auth['host']=host;write_auth(auth,info)
    if args.import_bms_key:
        try:
            configure_bms_repo(args.bms_repo);import_key()
        except Error as e:print('Cảnh báo:',e,'(Home/Remote vẫn có thể dùng).')
    paths={BASE/n:(src/n).read_bytes() for n in files}
    paths.update({Path('/etc/systemd/system')/n:v.encode() for n,v in UNIT_FILES.items()})
    before={p:safe_file(p).read_bytes() if exists(p) else None for p in paths}
    was=all(active(n) for n in UNIT_FILES)
    if was:
        ctl('stop','nvt-update-web.service')
        current=read(DATA/'state.json') if (DATA/'state.json').exists() else {}
        if current.get('job') and current['job']['state']=='running':
            ctl('start','nvt-update-web.service');raise Error('Có tác vụ vừa bắt đầu; không cập nhật Update Center')
        ctl('stop','nvt-update-worker.service')
    try:
        for p,raw in paths.items():atomic(p,raw,0o644)
        ctl('daemon-reload');ctl('enable','--now','nvt-update-worker.service','nvt-update-web.service')
        for _ in range(15):
            if SOCK.exists():
                try:
                    c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=3)
                    try:
                        c.request('GET','/api/status');ensure(c.getresponse().status==401,'Web phải yêu cầu đăng nhập')
                    finally:c.close()
                    ensure(all(active(n) for n in UNIT_FILES),'Dịch vụ không active');break
                except (OSError,Error):pass
            time.sleep(1)
        else:raise Error('Update Center health check lỗi')
    except BaseException:
        command(['/usr/bin/systemctl','stop','nvt-update-web.service','nvt-update-worker.service'],check=False)
        if not was:command(['/usr/bin/systemctl','disable','nvt-update-web.service','nvt-update-worker.service'],check=False)
        for p,raw in before.items():
            if raw is None:p.unlink(missing_ok=True)
            else:atomic(p,raw,0o644)
        ctl('daemon-reload')
        if was:ctl('start','nvt-update-worker.service','nvt-update-web.service')
        raise
    print('NVT UPDATE CENTER '+VERSION+' OK · nội bộ 127.0.0.1:'+str(PORT))
    print('Để bật HTTPS riêng trong Tailscale, kiểm tra sudo tailscale serve status trước:')
    print('sudo tailscale serve --bg --https='+str(HTTPS_PORT)+' http://127.0.0.1:'+str(PORT))
    print('Điện thoại: https://'+host+'/ (Tailscale ON). Không dùng Funnel.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['check','install','worker','web','status','password','import-bms-key','clear-interrupted']);p.add_argument('--import-bms-key',action='store_true');p.add_argument('--bms-repo',help='Kho BMS private dạng owner/repo (lưu riêng trên TX3)');a=p.parse_args()
    if a.action=='worker':return serve_worker()
    if a.action=='web':return serve_web()
    ensure(os.geteuid()==0,'Chạy với sudo')
    if a.action=='check':pre_install();return
    if a.action=='install':setup(a);return
    if a.action=='status':
        for u in UNIT_FILES:print(u,service_state(u))
        if (DATA/'state.json').exists():
            obj=read(DATA/'state.json');print(json.dumps({'blocked':obj['blocked'],'job':obj['job']},ensure_ascii=False,indent=2))
        return
    if a.action=='password':
        write_auth(new_auth(tailscale_host()),pwd.getpwnam(USER));ctl('restart','nvt-update-web.service');return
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
    except (Error,OSError,ValueError,sp.SubprocessError) as e:sys.exit(str(e))
