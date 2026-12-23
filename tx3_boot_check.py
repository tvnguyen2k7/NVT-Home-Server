"""Read-only TX3 Mini diagnostic. Never execute boot commands or print raw env."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import zlib


def scan(data):
    # Look for sector-aligned legacy and redundant environments containing bootcmd.
    for offset in range(0, len(data), 512):
        for header in (4, 5):
            start = offset + header
            if not re.match(rb'[A-Za-z_0-9.-]+=', data[start:start+96]):
                continue
            end = data.find(b'\0\0', start, offset + 262144)
            if end < 0:
                continue
            entries = data[start:end].split(b'\0')
            if not any(s.startswith(b'bootcmd=') for s in entries):
                continue
            crc = int.from_bytes(data[offset:offset+4], 'little')
            for exp in range(10, 19):
                limit = offset + (1 << exp)
                if end + 2 <= limit <= len(data) and zlib.crc32(data[start:limit]) == crc:
                    yield offset, 1 << exp, dict(s.split(b'=', 1) for s in entries if b'=' in s)


def report(env):
    def contains(key, pattern):
        return bool(re.search(pattern, env.get(key, b'')))
    return {
        'bootcmd runs start_autoscript': contains(b'bootcmd', rb'\brun\s+start_autoscript\b'),
        'bootcmd runs storeboot': contains(b'bootcmd', rb'\brun\s+storeboot\b'),
        'start calls USB': contains(b'start_autoscript', rb'\brun\s+start_usb_autoscript\b'),
        'start calls eMMC': contains(b'start_autoscript', rb'\brun\s+start_emmc_autoscript\b'),
        'USB looks for s905_autoscript': contains(b'start_usb_autoscript', rb'\bs905_autoscript\b'),
        'MMC1 looks for emmc_autoscript': contains(b'start_emmc_autoscript', rb'fatload\s+mmc\s+1\s+[^;]*\bemmc_autoscript\b'),
        'bootfromsd defined (possible early exit)': b'bootfromsd' in env,
    }


def main():
    print('TX3 boot check | READ ONLY')
    disk = Path('/sys/block/mmcblk1')
    if (disk/'device/type').read_text().strip() != 'MMC' or int((disk/'size').read_text()) != 30212096:
        raise SystemExit('Unexpected eMMC. STOP')
    for mount in ('/', '/boot'):
        print(mount, subprocess.check_output(['findmnt','-no','SOURCE,UUID','-M',mount], text=True).strip())
    for name in ('aml_autoscript','s905_autoscript','emmc_autoscript','u-boot.ext'):
        data = (Path('/boot')/name).read_bytes()
        print(name, len(data), hashlib.sha256(data).hexdigest()[:16],
              'saveenv' if b'saveenv' in data and name.endswith('autoscript') else '')
    with open('/dev/mmcblk1','rb') as f:
        data = f.read(128 * 1024**2)
    count = 0
    for offset, size, env in scan(data):
        count += 1
        print(f'CRC OK at {offset:#x}, size {size}')
        for key, value in report(env).items():
            print(key, 'YES' if value else 'NO')
    print('CRC candidates in first 128 MiB:', count)
    print('Active boot path unconfirmed. No changes made.')


if __name__ == '__main__':
    if os.geteuid():
        raise SystemExit('Run with sudo')
    main()
