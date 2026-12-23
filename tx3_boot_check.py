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
            end = data.find(b'\0\0', start, offset + 1048576)
            if end < 0:
                continue
            entries = data[start:end].split(b'\0')
            if not any(s.startswith(b'bootcmd=') for s in entries):
                continue
            crc = int.from_bytes(data[offset:offset+4], 'little')
            for exp in range(10, 21):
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


def inspect_disk(fd, length, chunk=8*1024**2):
    marker = b'bootcmd='
    window = 1024**2
    hits = set()
    count = 0
    def read(pos, n):
        n = min(n, length-pos)
        data = os.pread(fd, n, pos)
        if len(data) != n:
            raise OSError('Incomplete read at %d' % pos)
        return data
    tail = b''
    for pos in range(0, length, chunk):
        if pos % (2*1024**3) == 0:
            print('Scanning GiB', pos // 1024**3, flush=True)
        data = tail + read(pos, chunk)
        index = data.find(marker)
        while index >= 0:
            absolute = pos - len(tail) + index
            count += 1
            if count > 512:
                raise SystemExit('Too many raw matches, scan incomplete')
            start = max(0, absolute - window) // 512 * 512
            for off, size, env in scan(read(start, 2*window+512)):
                key = (start+off, size)
                if key in hits:
                    continue
                hits.add(key)
                print('CRC OK at %#x, size %d' % key)
                for name, value in report(env).items():
                    print(name, 'YES' if value else 'NO')
            index = data.find(marker, index+len(marker))
        tail = data[-(len(marker)-1):]
    print('Raw matches:', count, '| CRC candidates:', len(hits))
    return count, len(hits)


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
    os.nice(10)
    with open('/dev/mmcblk1','rb', buffering=0) as f:
        inspect_disk(f.fileno(), 30212096 * 512)
    print('Active boot path unconfirmed. No changes made.')


if __name__ == '__main__':
    if os.geteuid():
        raise SystemExit('Run with sudo')
    main()
