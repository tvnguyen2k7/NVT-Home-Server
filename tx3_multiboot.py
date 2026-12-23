"""Specific TX3 USB reader only. Linux never opens eMMC for writing."""
import argparse
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import zlib
from tx3_env_backup import ROOT, SIZE, OFFSET, check, decode

BOOT = Path('/boot')
TEST = '514f70285e661cd2ff1b81a6c3d72fb56208ef996d6be766e4b4cf62e2c6e64f'
LOADER = '207cdbe16145bea4602d62cde4c5e1083f30c5742beef714bec259d15c94545c'
OLD = 'run storeboot'
NEW = 'if usb start; then if fatload usb 0 0x1000000 nvtboot.bin; then go 0x1000000; fi; fi; run storeboot'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def image(script):
    body = script.encode('ascii')
    payload = struct.pack('>II', len(body), 0) + body
    head = struct.pack('>7I4B32s', 0x27051956, 0, 0, len(payload), 0, 0,
                       zlib.crc32(payload), 5, 2, 6, 0, b'NVT TX3 USB')
    return head[:4] + struct.pack('>I', zlib.crc32(head)) + head[8:] + payload


def activation():
    # Only change the known default command. Do not reboot from recovery.
    return image('echo NVT TX3 enable\n'
                 'if test "${bootcmd}" = "run storeboot"; then\n'
                 f"if setenv bootcmd '{NEW}'; then\n"
                 'if saveenv; then echo NVT saved; else echo NVT save failed; fi;\n'
                 'fi;\nfi;\n'
                 'if fatload usb 0 0x1000000 u-boot.ext; then go 0x1000000; fi;\n')


def rollback():
    return image('echo NVT TX3 revert bootcmd\n'
                 f'if test "${{bootcmd}}" = "{NEW}"; then\n'
                 "if setenv bootcmd 'run storeboot'; then saveenv; fi;\nfi;\n"
                 'if fatload usb 0 0x1000000 u-boot.ext; then go 0x1000000; fi;\n')


def put(name, data, allowed=()):
    path = BOOT / name
    if path.exists():
        old = path.read_bytes()
        if old == data:
            return
        check(old in allowed, 'unexpected existing ' + name)
    with tempfile.NamedTemporaryFile(dir=BOOT, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    tmp = Path(f.name)
    check(tmp.read_bytes() == data, 'write check failed')
    os.replace(tmp, path)
    os.sync()
    check(path.read_bytes() == data, 'readback failed')


def cmd(*args):
    return subprocess.check_output(args, text=True).strip()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['prepare','status','disarm','revert'])
    mode = p.parse_args().mode
    check(os.geteuid() == 0, 'sudo required')
    for mount, uuid in [('/', ROOT), ('/boot', '4891-EF1F')]:
        check(cmd('findmnt','-no','UUID','-M',mount) == uuid, 'wrong '+mount)
    check(cmd('findmnt','-no','SOURCE','-M','/boot') == '/dev/sda1' and
          cmd('lsblk','-dnro','TRAN','/dev/sda') == 'usb', 'wrong USB')
    check(b'oranth,tx3-mini' in Path('/proc/device-tree/compatible').read_bytes(), 'wrong board')
    disk = Path('/sys/block/mmcblk1')
    check((disk/'device/name').read_text().strip() == 'RS016G' and
          int((disk/'size').read_text()) == 30212096, 'wrong eMMC')
    current = (BOOT/'aml_autoscript').read_bytes()
    if mode == 'disarm':
        original = (BOOT/'nvt-test.bin').read_bytes()
        check(sha(original) == TEST, 'bad rescue script')
        put('aml_autoscript', original, (activation(), rollback()))
        print('USB recovery script restored. Saved bootcmd unchanged.')
        return
    with open('/dev/mmcblk1','rb') as f:
        raw = os.pread(f.fileno(), SIZE, OFFSET)
    env = decode(raw)
    value = env[b'bootcmd']
    state = {OLD.encode():'ANDROID',NEW.encode():'USB FIRST'}.get(value,'UNKNOWN')
    print('Saved bootcmd:',state,'| Recovery:', 'TEST' if sha(current)==TEST else
          'ENABLE' if current==activation() else 'REVERT' if current==rollback() else 'UNKNOWN')
    if mode == 'status':
        print('USB loader verified:', (BOOT/'nvtboot.bin').exists() and
              sha((BOOT/'nvtboot.bin').read_bytes()) == LOADER)
        return
    if mode == 'revert':
        check(state == 'USB FIRST', 'unexpected bootcmd')
        check(sha((BOOT/'nvt-test.bin').read_bytes()) == TEST, 'missing rescue')
        check(sha(current)==TEST or current==activation(), 'unknown script')
        put('aml_autoscript',rollback(),(current,))
        print('REVERT READY. Recovery boot required.')
        return
    check(state == 'ANDROID' and env.get(b'storeboot') and b'bootfromsd' not in env,
          'unexpected environment')
    check(any(f.read_bytes()==raw for f in Path('/root').glob('tx3-env-*/env-4d400000.bin')),
          'no matching backup')
    check(5 <= raw.find(bytes(2), 5) < SIZE - 512, 'environment space needs review')
    check(sha(current)==TEST, 'expected known USB test script')
    loader = (BOOT/'u-boot.ext').read_bytes()
    check(sha(loader)==LOADER, 'unexpected loader')
    check(('root=UUID='+ROOT) in (BOOT/'extlinux/extlinux.conf').read_text(), 'wrong root')
    for name in ('boot_android','aml_sdc_burn.ini','recovery.img'):
        check(not (BOOT/name).exists(), 'unexpected '+name)
    put('nvt-test.bin',current)
    put('nvt-undo.bin',rollback())
    put('nvtboot.bin',loader)
    put('aml_autoscript',activation(),(current,))
    print('READY | USB staged only | eMMC unchanged')


if __name__ == '__main__':
    main()
