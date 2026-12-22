from contextlib import closing
import base64
import hmac
import json
import math
import os
import sqlite3
import time
import threading
from pathlib import Path

DB = '/var/lib/nvt/history.db'
PAGE = """<!doctype html><html lang="vi"><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>NVT Home Server</title>
<style>
body{margin:auto;max-width:820px;background:#0b1926;color:#edf6ff;font:17px system-ui;padding:5vw}
section{padding:22px;background:#152d40;margin:16px 0;border-radius:18px}
b,a{color:#70e5ce}strong{font-size:36px}button,a{display:inline-block;padding:12px;margin:4px;border:0;border-radius:12px;background:#234761;font:inherit;color:white}
button{background:#70e5ce;color:#092336}video,#jpg{width:100%;max-height:55vh;object-fit:contain}small{color:#a5bfd2}
</style>
<small>TX3 MINI &nbsp; / &nbsp; v0.2.2</small><h1>NVT Home Server</h1>
<b id="status">Đang kết nối…</b>
<section><small>CÔNG SUẤT SOLAR</small><p><strong id="watts">—</strong></p>
<span id="age"></span> · <a href="/api/history">Lịch sử 24 giờ</a></section>
<section><small>EZVIZ C1C</small><h2 id="bell">Camera cổng</h2>
<canvas id="jpg" width="768" height="432" hidden></canvas><div id="hint" role="status"></div><video controls muted playsinline id="cam" hidden></video>
<button onclick="fast()">Xem MJPEG</button><button onclick="play()">Xem HLS</button><button onclick="stopCam()">Đóng</button>
<a id="hls">Đăng nhập HLS ↗</a><a id="rtc">WebRTC ↗</a><p><label><input type=checkbox id="auto"> Mở camera 30 giây khi có chuông</label></p></section>
<script>
function el(id){return document.getElementById(id)}
var cam=el('cam'),last=0,timer;
el('hls').href='http://'+location.hostname+':8888/c1c/';
el('rtc').href='http://'+location.hostname+':8889/c1c/';
var jpg=el('jpg'),refresh,pending,watch;
function cancelFrame(){
 clearTimeout(refresh);clearTimeout(watch);
 if(pending){pending.onload=pending.onerror=null;pending.removeAttribute('src');pending=null}
}
function nextFrame(){
 if(jpg.hidden||document.hidden)return;
 var image=new Image(),start=Date.now();
 pending=image;
 function failed(){
  if(pending!==image)return;
  cancelFrame();
  el('hint').textContent='Đang chờ hình mới…';
  refresh=setTimeout(nextFrame,350)
 }
 image.onerror=failed;
 image.onload=function(){
  if(pending!==image)return;
  clearTimeout(watch);pending=null;
  jpg.getContext('2d').drawImage(image,0,0);
  el('hint').textContent=Date.now()-start>650?'Mạng chậm':'';
  refresh=setTimeout(nextFrame,Math.max(0,115-(Date.now()-start)))
 };
 watch=setTimeout(failed,1200);
 image.src='/camera.jpg?t='+start
}
document.addEventListener('visibilitychange',function(){cancelFrame();nextFrame()});
function fast(){stopCam();jpg.hidden=false;el('hint').textContent='Đang mở camera…';nextFrame()}
function play(){stopCam();cam.hidden=false;cam.src='http://'+location.hostname+':8888/c1c/index.m3u8';cam.play().catch(function(){el('bell').textContent='Hãy mở HLS trực tiếp để đăng nhập hoặc dùng WebRTC'})}
function stopCam(){clearTimeout(timer);cancelFrame();jpg.hidden=true;jpg.getContext('2d').clearRect(0,0,768,432);el('hint').textContent='';cam.pause();cam.removeAttribute('src');cam.load();cam.hidden=true}
el('auto').checked=localStorage.auto==='1';
el('auto').onchange=function(){localStorage.auto=this.checked?'1':'0'};
function poll(){fetch('/api/status').then(function(r){return r.json()}).then(function(s){
el('status').textContent=s.mqtt?'MQTT đã kết nối':'MQTT mất kết nối';
el('watts').textContent=s.age!==null&&s.age<120?s.watts+' W':'—';
el('age').textContent=s.age===null?'Chưa nhận dữ liệu':s.age+' giây trước';
if(s.ring>last && s.now-s.ring<30 && el('auto').checked){fast();timer=setTimeout(stopCam,(30-s.now+s.ring)*1000)}
last=s.ring;el('bell').textContent=s.now-last<30?'Có khách ở cổng':'Camera cổng'
}).catch(function(){el('status').textContent='Mất kết nối máy chủ';el('watts').textContent='—'}).then(function(){setTimeout(poll,2000)})}
poll()
</script></html>"""
connected = False
sample = None
ring = 0
saved = None


def init():
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS solar(t INTEGER PRIMARY KEY,w REAL)')


def ingest(topic, payload, now):
    global ring
    if topic == 'nvt/doorbell' and payload == b'1' and now-ring >= 3:
        ring = now
        return True
    if topic != 'nvt/solar' or len(payload) > 4096:
        return False
    w = parse_watts(payload)
    if w is None:
        return False
    return record(now, w)


def parse_watts(payload):
    try:
        w = json.loads(payload)['watts']
        if type(w) not in (float, int) or not 0 <= w <= 10000000 or not math.isfinite(w):
            return None
    except (ValueError, KeyError, TypeError, RecursionError):
        return None
    return w


def record(now, w):
    global sample, saved
    sample = now, w
    if saved != now//60:
        with closing(sqlite3.connect(DB)) as db, db:
            db.execute('INSERT OR REPLACE INTO solar VALUES(?,?)', sample)
            db.execute('DELETE FROM solar WHERE t < ?', (now-30*86400,))
        saved = now//60
    return False


def mqtt_start():
    import paho.mqtt.client as mqtt
    client = mqtt.Client()

    def connect(c, userdata, flags, rc):
        global connected
        connected = rc == 0
        if connected:
            c.subscribe([('nvt/solar',0), ('nvt/doorbell',1)])

    def disconnect(*args):
        global connected
        connected = False

    def message(c, userdata, msg):
        if not msg.retain and ingest(msg.topic, msg.payload, int(time.time())):
            c.publish('nvt/dashboard/camera', '{"open_seconds":30}', qos=1)

    client.on_connect = connect
    client.on_disconnect = disconnect
    client.on_message = message
    client.connect_async('127.0.0.1')
    client.loop_start()
    return client


class Preview:
    """Share the newest JPEG. Never queue a backlog for slow clients."""
    def __init__(self):
        self.cv = threading.Condition()
        self.slots = threading.BoundedSemaphore(2)
        self.until = 0
        self.running = False
        self.latest = None

        self.delay = None
        self.retries = 0
        self.encoded = 0
        self.times = []
        self.skipped = 0
        self.fallback = False

    def stats(self):
        with self.cv:
            now = time.monotonic()
            return dict(fps_5s=sum(now-t < 5 for t in self.times)/5, active=self.running, encoded=self.encoded, retries=self.retries,
                        skipped=self.skipped, fallback=self.fallback,
                        jpeg_age_ms=round(1000*(time.monotonic()-self.latest[0])) if self.latest else None,
                        drift_ms=self.delay if self.running else None)

    def decoded(self):
        import av
        av.logging.set_level(av.logging.PANIC)
        cfg = json.loads((Path(os.environ['CREDENTIALS_DIRECTORY'])/'camera').read_text())
        url = cfg['paths']['c1c']['source']
        opts = {'rtsp_transport':'tcp', 'analyzeduration':'500000'}
        if not self.fallback:
            opts.update(allowed_media_types='video', analyzeduration='100000',
                        probesize='131072', fpsprobesize='2')
        with av.open(url, options=opts, timeout=(6, 3)) as video:
            codec = video.streams.video[0].codec_context
            codec.thread_count = 3
            codec.thread_type = 'FRAME'
            baseline = previous = None
            self.delay = None
            for frame in video.decode(video=0):
                now = time.monotonic()
                if now >= self.until:
                    return
                pts = frame.time
                if pts is not None:
                    offset = now - pts
                    if previous is None or pts < previous or pts - previous > 5:
                        baseline = offset
                    previous = pts
                    baseline = min(baseline, offset)
                    self.delay = round(1000*(offset - baseline))
                yield frame

    def frames(self):
        import av
        from fractions import Fraction
        encoder = av.CodecContext.create('mjpeg', 'w')
        encoder.width, encoder.height = 768, 432
        encoder.pix_fmt = 'yuvj420p'
        encoder.time_base = Fraction(1, 8)
        encoder.qmin, encoder.qmax = 4, 5
        encoder.thread_count = 1
        # One replaceable slot, so scaling and JPEG never block RTSP reads.
        cv = threading.Condition()
        slot = None
        done = stop = False
        errors = []

        def read():
            nonlocal slot, done
            try:
                for frame in self.decoded():
                    with cv:
                        if stop:
                            break
                        if slot is not None:
                            self.skipped += 1
                        slot = frame
                        cv.notify()
            except Exception as exc:
                errors.append(exc)
            finally:
                with cv:
                    done = True
                    cv.notify()

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        due = seq = 0
        try:
            while True:
                with cv:
                    cv.wait_for(lambda: done or slot is not None)
                    if done and slot is None:
                        break
                    while not done and due > time.monotonic():
                        cv.wait(max(0, due - time.monotonic()))
                    frame, slot = slot, None
                due = time.monotonic() + .125
                scaled = frame.reformat(width=768, height=432, format='yuvj420p', interpolation='FAST_BILINEAR')
                scaled.time_base = Fraction(1, 8)
                scaled.pts = seq
                seq += 1
                for packet in encoder.encode(scaled):
                    yield bytes(packet)
            if errors:
                raise errors[0]
        finally:
            with cv:
                stop = True
            reader.join()

    def snapshot(self):
        with self.cv:
            self.until = time.monotonic() + 15
            if not self.running:
                threading.Thread(target=self.produce, daemon=True).start()
                self.running = True
            if self.latest and time.monotonic() - self.latest[0] < 1:
                return self.latest[1]
            return None

    def produce(self):
        while True:
            with self.cv:
                if time.monotonic() >= self.until:
                    self.latest = None
                    self.running = False
                    return
            before = self.encoded
            try:
                for data in self.frames():
                    with self.cv:
                        self.encoded += 1
                        self.times = self.times[-49:] + [time.monotonic()]
                        self.latest = (time.monotonic(), data)
                        self.cv.notify_all()
            except Exception as exc:
                print('MJPEG:', type(exc).__name__, flush=True)
            if time.monotonic() < self.until:
                self.retries += 1
                if self.encoded == before:
                    self.fallback = True
                time.sleep(.5)

    def stream(self):
        last = None
        deadline = time.monotonic() + 65
        idle = time.monotonic() + 15
        try:
            while time.monotonic() < min(deadline, idle):
                with self.cv:
                    self.until = time.monotonic() + 15
                    if not self.running:
                        threading.Thread(target=self.produce, daemon=True).start()
                        self.running = True
                    self.cv.wait_for(lambda: self.latest is not last, timeout=1)
                    if self.latest is last:
                        continue
                    last = self.latest
                if last and time.monotonic()-last[0] < 2:
                    idle = time.monotonic() + 15
                    yield (b'--nvtframe\r\nContent-Type: image/jpeg\r\nContent-Length: ' +
                           str(len(last[1])).encode() + b'\r\n\r\n' + last[1] + b'\r\n')
        finally:
            self.slots.release()


preview = Preview()


def app(env, start):
    headers = [('Cache-Control','no-store'),('X-Frame-Options','SAMEORIGIN')]
    if not hmac.compare_digest(env.get('HTTP_AUTHORIZATION','').encode(), token):
        start('401 Unauthorized', headers+[('WWW-Authenticate','Basic realm="NVT"')])
        return [b'Login required']
    path = env['PATH_INFO']
    now = int(time.time())
    mime = 'application/json'
    if path == '/api/preview':
        start('200 OK', headers+[('Content-Type',mime)])
        return [json.dumps(preview.stats()).encode()]
    if path == '/camera.jpg' and env['REQUEST_METHOD']=='GET':
        data = preview.snapshot()
        headers.append(('Cross-Origin-Resource-Policy','same-origin'))
        if data is None:
            start('503 Service Unavailable', headers)
            return [b'Waiting for camera']
        start('200 OK', headers+[('Content-Type','image/jpeg')])
        return [data]
    if path == '/camera.mjpg' and env['REQUEST_METHOD']=='GET':
        if not preview.slots.acquire(blocking=False):
            start('503 Service Unavailable', headers)
            return [b'Camera busy']
        start('200 OK', headers+[('Content-Type','multipart/x-mixed-replace; boundary=nvtframe')])
        return preview.stream()
    if path == '/':
        body = PAGE
        mime = 'text/html; charset=utf-8'
    elif path in ('/api/solar','/api/doorbell') and env['REQUEST_METHOD']=='POST':
        length = int(env.get('CONTENT_LENGTH') or 0)
        if not 0 < length <= 4096:
            start('400 Bad Request', headers)
            return [b'Invalid length']
        payload = env['wsgi.input'].read(length)
        if path.endswith('solar'):
            if parse_watts(payload) is None:
                start('400 Bad Request', headers)
                return [b'Invalid solar data']
        elif payload != b'1':
            start('400 Bad Request', headers)
            return [b'Invalid ring']
        if not connected or client.publish('nvt/'+path.split('/')[-1], payload, qos=1).rc:
            start('503 Service Unavailable', headers)
            return [b'MQTT offline']
        start('202 Accepted', headers+[('Content-Type',mime)])
        return [b'{"queued":true}']
    elif path == '/api/status':
        value = sample
        body = json.dumps(dict(mqtt=connected, now=now, ring=ring,
            watts=value[1] if value else None, age=now-value[0] if value else None))
    elif path == '/api/history':
        with closing(sqlite3.connect(DB)) as db, db:
            body = json.dumps(db.execute('SELECT t,w FROM solar WHERE t>=? ORDER BY t',
                                         (now-86400,)).fetchall())
    else:
        start('404 Not Found',headers)
        return [b'']
    start('200 OK',headers+[('Content-Type',mime)])
    return [body.encode()]


if __name__ == '__main__':
    from waitress import serve
    cfg = json.loads((Path(os.environ['CREDENTIALS_DIRECTORY'])/'config').read_text())
    token = b'Basic '+base64.b64encode(('admin:'+cfg['password']).encode())
    init()
    client = mqtt_start()
    serve(app, host=cfg['ip'], port=8080, threads=6, outbuf_high_watermark=131072, outbuf_overflow=524288, max_request_body_size=4096)
