"""TX3 Mini: read the known environment, save on USB only. Never execute it."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
from tx3_boot_check import scan

OFFSET = 0x4d400000
SIZE = 65536
ROOT = 'bd27bc1d-bd4e-4684-bee9-c3a6c03f6d16'
KEYS = 'preboot bootcmd storeboot upgrade_check switch_bootmode update recovery_from_flash start_autoscript start_usb_autoscript start_emmc_autoscript'.split()
WORDS = set(KEYS + 'run if then else fi test exit reset reboot bootm booti autoscr source fatload mmc usb start store read imgread kernel boot recovery aml_autoscript s905_autoscript emmc_autoscript saveenv bootfromsd boot_android'.split())


def check(ok, reason):
    if not ok:
        raise SystemExit('STOP: ' + reason)


def decode(raw):
    matches = list(scan(raw))
    check(len(raw) == SIZE and len(matches) == 1 and matches[0][:2] == (0, SIZE),
          'unexpected offset, format or CRC')
    return matches[0][2]


def summary(env):
    for key in KEYS:
        value = env.get(key.encode())
        if value is None:
            continue
        words = re.findall(r'[a-zA-Z0-9_.-]+', value.decode('ascii', 'replace'))
        print(key, '=>', ' '.join(w for w in words if w in WORDS)[:150] or '(other)')
    print('bootfromsd present:', b'bootfromsd' in env)
    print('Exact run storeboot:', env[b'bootcmd'].strip().rstrip(b';').strip() == b'run storeboot')


def save(raw, base):
    env = decode(raw)
    folder = Path(tempfile.mkdtemp(prefix='tx3-env-', dir=base))
    filename = folder / 'env-4d400000.bin'
    digest = hashlib.sha256(raw).hexdigest()
    for path, data in [(filename, raw), (folder/'SHA256SUMS', f'{digest}  {filename.name}\n'.encode())]:
        with path.open('xb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    for path in (folder, Path(base)):
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    check(filename.read_bytes() == raw, 'backup readback failed')
    print('CRC OK | USB backup verified:', folder)
    summary(env)
    print('Saved environment only. Active boot path still unconfirmed.')
    return folder


def main():
    check(os.geteuid() == 0, 'sudo required')
    os.umask(0o077)
    def cmd(*args):
        return subprocess.check_output(args, text=True).strip()
    check(cmd('findmnt','-no','UUID','-T','/root') == ROOT and
          cmd('findmnt','-no','SOURCE','-T','/root') == '/dev/sda2' and
          cmd('lsblk','-dnro','TRAN','/dev/sda') == 'usb', 'unexpected backup destination')
    disk = Path('/sys/block/mmcblk1')
    check((disk/'device/type').read_text().strip() == 'MMC' and
          (disk/'device/name').read_text().strip() == 'RS016G' and
          int((disk/'size').read_text()) == 30212096, 'unexpected eMMC')
    with open('/dev/mmcblk1','rb',buffering=0) as f:
        raw = os.pread(f.fileno(), SIZE, OFFSET)
        check(raw == os.pread(f.fileno(), SIZE, OFFSET), 'inconsistent reads')
    save(raw, '/root')


if __name__ == '__main__':
    main()
