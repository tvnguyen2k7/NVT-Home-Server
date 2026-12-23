"""TX3: inspect the running root disk and eMMC. Never opens either for writing."""
import mmap
import os
from pathlib import Path
import random
import statistics
import subprocess
import time


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def disks():
    root = output('findmnt', '-n', '-o', 'SOURCE', '/')
    parent = output('lsblk', '-ndo', 'PKNAME', root)
    if not parent or '/' in parent or len(parent.split()) != 1:
        raise RuntimeError('Không xác định được ổ gốc.')
    yield 'Armbian', parent
    for disk in sorted(Path('/sys/block').glob('mmcblk[0-9]*')):
        kind = disk / 'device/type'
        if disk.name != parent and disk.name[6:].isdigit() and kind.exists() and kind.read_text().strip() == 'MMC':
            yield 'eMMC', disk.name


def measure(fd, size, block, count, random_io, seconds=6):
    rng = random.Random(2300)
    # Bound both media to the same test region, starting 64 MiB into the device.
    base = 64 << 20
    span = min(size-base, 1024 << 20)//block
    if span < 1:
        raise ValueError('Ổ quá nhỏ')
    latency = []
    with mmap.mmap(-1, block) as buf:
        start = time.monotonic()
        for n in range(count):
            offset = base + (rng.randrange(span) if random_io else n % span)*block
            before = time.monotonic()
            if os.preadv(fd, [buf], offset) != block:
                raise OSError('Đọc thiếu dữ liệu')
            now = time.monotonic()
            latency.append((now-before)*1000)
            if now-start >= seconds:
                break
    latency.sort()
    rate = len(latency)/(now-start)
    return rate, statistics.median(latency), latency[int(.95*(len(latency)-1))]


def main():
    print(output('lsblk', '-o', 'NAME,MODEL,SIZE,TRAN,FSTYPE,MOUNTPOINTS'))
    print(output('df', '-h', '/'))
    for role, name in disks():
        dev = Path('/dev')/name
        print(role, dev, flush=True)
        try:
            if not dev.is_block_device():
                raise ValueError('Thiếu thiết bị')
            size = int((Path('/sys/block')/name/'size').read_text())*512
            fd = os.open(dev, os.O_RDONLY | os.O_DIRECT | os.O_NOFOLLOW)
            try:
                seq = measure(fd, size, 1 << 20, 256, False)
                rnd = measure(fd, size, 4096, 1024, True)
            finally:
                os.close(fd)
            print(f'Đọc tuần tự {seq[0]:.1f} MiB/s · 4 KiB QD1 {rnd[0]:.0f} IOPS · '
                  f'p50 {rnd[1]:.2f} ms · p95 {rnd[2]:.2f} ms')
        except (OSError, ValueError) as exc:
            print('Không đo được', exc)
    print('Không thử ghi. Không suy ra tuổi thọ từ kết quả này.')


if __name__ == '__main__':
    main()
