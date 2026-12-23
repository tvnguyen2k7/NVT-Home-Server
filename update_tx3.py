"""Upgrade an existing TX3 USB installation. Back up NVT before touching services."""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import sqlite3
import ssl
import subprocess
import sys
import tarfile
import time
import uuid
from contextlib import closing

APP = Path('/opt/nvt')
STATE = Path('/var/lib/private/nvt')
UNITS = Path('/etc/systemd/system')


def snapshot(folder, app=APP, state=STATE, units=UNITS):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    archive = folder/'nvt-before.tar'
    db = state/'history.db'
    files = []
    for base, pattern, prefix in [(app, '*', 'opt/nvt'), (state, '*.json', 'var/lib/private/nvt'),
                                  (units, 'nvt*.service', 'etc/systemd/system'),
                                  (units/'nvt.service.d', '*.conf', 'etc/systemd/system/nvt.service.d')]:
        for item in base.glob(pattern):
            if not item.is_file() or item.is_symlink() or item.name.startswith('login-'):
                continue
            files.append((item, prefix+'/'+item.name))
    if db.exists() and not db.is_symlink():
        with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as src, closing(sqlite3.connect(folder/'history.db')) as dest:
            src.backup(dest)
            if dest.execute('PRAGMA quick_check').fetchone()!=('ok',):
                raise RuntimeError('Lỗi kiểm tra lịch sử SQLite')
        files.append((folder/'history.db','var/lib/private/nvt/history.db'))
    if not {'opt/nvt/nvt.json','opt/nvt/lan.py','opt/nvt/admin.py'}.issubset({n for _,n in files}):
        raise RuntimeError('Thiếu tệp NVT, dừng trước khi cài.')
    with tarfile.open(archive,'x',dereference=True) as out:
        for item,name in files:
            out.add(item,arcname=name,recursive=False)
    archive.chmod(0o600)
    with archive.open('rb') as f:
        os.fsync(f.fileno())
        digest=hashlib.sha256()
        for block in iter(lambda:f.read(1024*1024),b''):
            digest.update(block)
    (folder/'SHA256SUMS').write_text(digest.hexdigest()+'  '+archive.name+'\n')
    subprocess.run(['sha256sum','-c','SHA256SUMS'],cwd=folder,check=True)
    (folder/'history.db').unlink(missing_ok=True)
    return archive


def verify(cfg):
    ip=cfg['ip']
    ctx=ssl.create_default_context(cafile=str(APP/'dashboard.crt'))
    token=base64.b64encode(('admin:'+cfg['password']).encode()).decode()
    for port,path,marker in [(8080,'/dashboard',b'v2.3.0'),(8445,'/admin',b'ADMIN 2.3.0'),(8446,'/',b'id="login"')]:
        conn=(http.client.HTTPConnection(ip,port,timeout=8) if port==8080 else
              http.client.HTTPSConnection(ip,port,timeout=8,context=ctx))
        with closing(conn):
            conn.request('GET',path,headers={'Authorization':'Basic '+token} if port==8080 else {})
            response=conn.getresponse()
            if response.status!=200 or marker not in response.read():
                raise RuntimeError('Kiểm tra thất bại cổng '+str(port))
        print('OK',port,path,flush=True)


def main():
    if os.geteuid()!=0:
        sys.exit('Chạy sudo python3 update_tx3.py')
    import install
    os.umask(0o077)
    root=str(uuid.UUID(subprocess.check_output(['findmnt','-no','UUID','/'],text=True).strip()))
    install.check(root)
    cfg=json.loads((APP/'nvt.json').read_text())
    if not STATE.is_dir() or not (APP/'admin.auth').is_file():
        sys.exit('Chỉ dùng cho TX3 đã có NVT Admin.')
    if not shutil.which('sha256sum'):
        sys.exit('Thiếu sha256sum')
    folder=Path('/root')/('nvt-pre-update-'+time.strftime('%Y%m%d-%H%M%S'))
    archive=snapshot(folder)
    print('Bản sao riêng tư:',archive,flush=True)
    if '--backup-only' in sys.argv:
        return
    import admin,lan
    if admin.tag(Path(lan.__file__).read_bytes())!='2.3.0':
        sys.exit('Không đúng phiên bản LAN 2.3.0.')
    lan.page((APP/'dashboard.html').read_text())
    admin.setup(root)
    verify(cfg)
    print('NVT 2.3.0 OK')


if __name__=='__main__':
    if sys.argv[1:] not in ([],['--backup-only']):
        sys.exit('sudo python3 update_tx3.py [--backup-only]')
    main()
