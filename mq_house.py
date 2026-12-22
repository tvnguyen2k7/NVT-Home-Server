"""Local copies of the two original MQ dashboard PNGs."""
import hashlib
from pathlib import Path
import urllib.request

IMAGES = {
    '/mq-day.png': 'd97fb8f8a54cfa2ce9bbb37a768b0389be128ff4965394d9f7e70150256ee7ec',
    '/mq-night.png': 'ca2dfd379006434807ff53080d1cd5d655714de74db16ed912648c3354a37c25',
}


def install_images(root, cloud, write):
    pending = {}
    for name, digest in IMAGES.items():
        dest = root / name[1:]
        if dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest() == digest:
            continue
        request = urllib.request.Request(cloud + name + '?v=1.0.0',
                                         headers={'User-Agent': 'NVT-Home-Server/1.0.1'})
        with urllib.request.urlopen(request, timeout=30) as response:
            data = response.read(1024 * 1024)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('Sai SHA256: ' + name)
        pending[dest] = data
    for dest, data in pending.items():
        write(dest, data, 0o644)
    write(root / 'mq_house.py', Path(__file__).read_bytes(), 0o644)


def image_response(root, path):
    from aiohttp import web
    if path not in IMAGES:
        raise web.HTTPNotFound()
    return web.FileResponse(root / path[1:], headers={
        'Content-Type': 'image/png', 'Cache-Control': 'private, max-age=86400',
        'X-Content-Type-Options': 'nosniff'})
