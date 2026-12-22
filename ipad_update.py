"""Add a separate TLS 1.2 listener without replacing the 8443 service."""
import os
from pathlib import Path
import sys
import time
import uuid
import install

def main():
    if os.geteuid() or len(sys.argv)!=2:
        sys.exit('sudo python3 ipad_update.py UUID')
    install.check(str(uuid.UUID(sys.argv[1])))
    home=install.HOME
    units=Path('/etc/systemd/system')
    old=(home/'server.py').read_bytes()
    for name in ('dashboard.html','dashboard.key','dashboard.crt','nvt.json'):
        if not (home/name).is_file():
            sys.exit('Thiếu '+name)
    unit=(units/'nvt-dashboard.service').read_text()
    cmd='ExecStart=/usr/bin/python3 /opt/nvt/dashboard.py\n'
    if cmd not in unit:
        sys.exit('Cần kiểm tra nvt-dashboard.service')
    root=Path(__file__).resolve().parent
    server=(root/'server.py').read_bytes()
    pad=(root/'dashboard.py').read_bytes()
    compile(pad,'dashboard.py','exec')
    compile(server,'server.py','exec')
    install.write(home/'dashboard-ipad.py',pad,0o644)
    install.write(units/'nvt-ipad.service',unit.replace(cmd,'ExecStart=/usr/bin/python3 /opt/nvt/dashboard-ipad.py --ipad\n'),0o644)
    install.run('systemctl','daemon-reload')
    try:
        install.write(home/'server.py',server,0o644)
        install.run('systemctl','restart','nvt')
        time.sleep(4)
        install.run('systemctl','is-active','nvt')
    except BaseException:
        install.write(home/'server.py',old,0o644)
        install.run('systemctl','restart','nvt')
        raise
    install.run('systemctl','enable','nvt-ipad')
    install.run('systemctl','restart','nvt-ipad')
    time.sleep(3)
    install.run('systemctl','is-active','nvt-ipad')
    install.run('openssl','x509','-in',str(home/'dashboard.crt'),'-noout','-fingerprint','-sha256')

if __name__=='__main__':
    main()
