"""NVT UI3 Menu: fix early button binding. Run with sudo python3 -I fix_ui3_menu.py."""
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TARGET = Path("/opt/nvt/lan.py")
OLD = r"$(\'openNav3\').onclick=openNavUI3;"
NEW = r"document.addEventListener(\'DOMContentLoaded\',function(){var b=document.getElementById(\'openNav3\');if(b)b.onclick=openNavUI3;});"

def patch(src):
    if NEW in src and OLD not in src:
        return src
    if src.count(OLD) != 1 or "function openNavUI3()" not in src:
        raise ValueError("Expected UI3 Menu build not found. Nothing changed.")
    out = src.replace(OLD, NEW)
    compile(out, str(TARGET), "exec")
    return out

def write(data):
    info = TARGET.stat()
    with tempfile.NamedTemporaryFile(dir=TARGET.parent, delete=False) as tmp:
        path = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fchown(tmp.fileno(), info.st_uid, info.st_gid)
            os.fchmod(tmp.fileno(), stat.S_IMODE(info.st_mode))
            os.fsync(tmp.fileno())
            os.replace(path, TARGET)
        finally:
            if path.exists():
                path.unlink()

def restart():
    subprocess.run(["systemctl", "restart", "nvt.service"], check=True, timeout=100)
    time.sleep(5)
    subprocess.run(["systemctl", "is-active", "--quiet", "nvt.service"], check=True)

def main():
    if os.geteuid() or TARGET.resolve() != TARGET or TARGET.stat().st_uid or TARGET.stat().st_mode & 0o022:
        sys.exit("Run as root on TX3 with a root-owned NVT installation.")
    before = TARGET.read_bytes()
    after = patch(before.decode()).encode()
    if before == after:
        print("Already fixed.")
        return
    if "--check" in sys.argv:
        print("Compatible. No changes.")
        return
    if sys.argv[1:]:
        sys.exit("Unexpected argument")
    backup = Path(tempfile.mkdtemp(prefix="nvt-menu-", dir="/root")) / "lan.py"
    backup.write_bytes(before)
    print("Backup:", backup)
    if backup.read_bytes() != before or TARGET.read_bytes() != before:
        sys.exit("Source changed. Stopped.")
    write(after)
    try:
        restart()
    except BaseException:
        write(before)
        restart()
        raise
    print("NVT MENU FIX OK")

if __name__ == "__main__":
    main()
