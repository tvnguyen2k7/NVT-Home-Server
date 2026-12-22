from contextlib import closing
import base64
import hmac
import json
import math
import os
import sqlite3
import queue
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
<small>TX3 MINI &nbsp; / &nbsp; v0.2.4</small><h1>NVT Home Server</h1>
<a href="/ipad">iPad · Camera và chuông</a>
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
  refresh=setTimeout(nextFrame,Math.max(0,98-(Date.now()-start)))
 };
 watch=setTimeout(failed,2500);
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


history_ok = None
history_last = None
pending = queue.Queue(maxsize=1)
SCHEMA = 'CREATE TABLE IF NOT EXISTS solar(t INTEGER PRIMARY KEY,w REAL)'


def init():
    global history_ok, history_last, saved
    try:
        with closing(sqlite3.connect(DB,timeout=1)) as db, db:
            db.execute(SCHEMA)
            history_last = db.execute('SELECT MAX(t) FROM solar WHERE t<=?', (int(time.time()),)).fetchone()[0]
            saved = history_last//60 if history_last is not None else None
        history_ok = True
    except sqlite3.Error:
        history_ok = False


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


def persist(point):
    global saved, history_ok, history_last
    now, w = point
    if saved == now//60 and history_ok:
        return True
    try:
        with closing(sqlite3.connect(DB,timeout=1)) as db, db:
            if not history_ok:
                db.execute(SCHEMA)
            db.execute('INSERT OR REPLACE INTO solar VALUES(?,?)',point)
            db.execute('DELETE FROM solar WHERE t < ?', (now-30*86400,))
        saved, history_last, history_ok = now//60, now, True
        return True
    except sqlite3.Error:
        if history_ok is not False:
            print('Solar history write failed; retrying',flush=True)
        history_ok = False
        return False


def record(now, w):
    global sample
    sample = now, w
    persist(sample)
    return False


def enqueue_sample(now,w):
    global sample
    sample = now,w
    # Never wait for storage on the MQTT callback thread.
    if now//60 != saved or not history_ok:
        try:
            pending.put_nowait(sample)
        except queue.Full:
            pass


def history_worker():
    while True:
        point=pending.get()
        if sample and point[0]<sample[0] and history_last and point[0]<=history_last:
            point=sample
        while not persist(point):
            time.sleep(15)
            point=sample or point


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
        if msg.retain:
            return
        now=int(time.time())
        if msg.topic=='nvt/solar':
            w=parse_watts(msg.payload) if len(msg.payload)<=4096 else None
            if w is not None:
                enqueue_sample(now,w)
            return
        if ingest(msg.topic, msg.payload, now):
            c.publish('nvt/dashboard/camera', '{"open_seconds":30}', qos=1)

    threading.Thread(target=history_worker,daemon=True).start()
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
        self.source = 'idle'
        self.resolution = None
        from collections import deque
        self.decoded_times = deque(maxlen=300)

    def stats(self):
        with self.cv:
            now = time.monotonic()
            recent = [t for t in self.times if now-t < 5]
            gaps = [b-a for a,b in zip(recent, recent[1:])]
            if recent:
                gaps.append(now-recent[-1])
            return dict(decoded_fps_5s=sum(now-t < 5 for t in self.decoded_times.copy())/5,
                        max_gap_ms=round(1000*max(gaps)) if gaps else None,
                        fps_5s=sum(now-t < 5 for t in self.times)/5, active=self.running, encoded=self.encoded, retries=self.retries,
                        skipped=self.skipped, mode=self.source, input_size=self.resolution,
                        jpeg_age_ms=round(1000*(time.monotonic()-self.latest[0])) if self.latest else None,
                        drift_ms=self.delay if self.running else None)

    def frames(self):
        from urllib.parse import urlsplit
        cfg = json.loads((Path(os.environ['CREDENTIALS_DIRECTORY'])/'camera').read_text())
        main = cfg['paths']['c1c']['source']
        base = urlsplit(main)
        candidates = [('sub-102', '/Streaming/Channels/102'),
                      ('sub-h264', '/h264/ch1/sub/av_stream'), ('main', None)]
        for name, path in candidates:
            url = base._replace(path=path, query='', fragment='').geturl() if path else main
            self.source, self.resolution = name, None
            received = False
            try:
                for data in self.read_source(url, bool(path)):
                    received = True
                    yield data
            except Exception as exc:
                if received or not path:
                    raise
                print('Preview:', name, type(exc).__name__, flush=True)
            if received or time.monotonic() >= self.until:
                return

    def read_source(self, url, sub):
        import av
        from fractions import Fraction
        av.logging.set_level(av.logging.PANIC)
        fps = 10 if sub else 8
        with av.open(url, options={'rtsp_transport':'tcp', 'analyzeduration':'500000'},
                     timeout=(6, 3)) as video:
            video.streams.video[0].thread_count = 2
            encoder = av.CodecContext.create('mjpeg', 'w')
            encoder.width, encoder.height = 768, 432
            encoder.pix_fmt = 'yuvj420p'
            encoder.time_base = Fraction(1, fps)
            encoder.qmin, encoder.qmax = 4, 5
            encoder.thread_count = 1
            baseline = previous = None
            self.delay = None
            due = 0
            seq = 0
            for frame in video.decode(video=0):
                now = time.monotonic()
                if now >= self.until:
                    return
                if self.resolution is None:
                    self.resolution = f'{frame.width}x{frame.height}'
                pts = frame.time
                if pts is not None:
                    offset = now - pts
                    if previous is None or pts < previous or pts - previous > 5:
                        baseline = offset
                    previous = pts
                    baseline = min(baseline, offset)
                    self.delay = round(1000*(offset - baseline))
                self.decoded_times.append(now)
                if now < due:
                    self.skipped += 1
                    continue
                due = now + .055 if sub else (due + .125 if now - due < .06 else now + .125)
                scaled = frame.reformat(width=768, height=432, format='yuvj420p', interpolation='FAST_BILINEAR')
                scaled.time_base = Fraction(1, fps)
                scaled.pts = seq
                seq += 1
                for packet in encoder.encode(scaled):
                    yield bytes(packet)

    def snapshot(self):
        with self.cv:
            self.until = time.monotonic() + 5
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
                    self.source = "idle"
                    self.running = False
                    return
            try:
                for data in self.frames():
                    with self.cv:
                        self.encoded += 1
                        self.times = self.times[-79:] + [time.monotonic()]
                        self.latest = (time.monotonic(), data)
                        self.cv.notify_all()
            except Exception as exc:
                print('MJPEG:', type(exc).__name__, flush=True)
            if time.monotonic() < self.until:
                self.retries += 1
                time.sleep(.5)

    def stream(self):
        last = None
        deadline = time.monotonic() + 65
        idle = time.monotonic() + 15
        try:
            while time.monotonic() < min(deadline, idle):
                with self.cv:
                    self.until = time.monotonic() + 5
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


IPAD = PAGE.replace('</style>', """
body{max-width:960px}h1{font-size:26px}#jpg:not([hidden]){position:fixed;top:0;left:0;width:100vw;height:100vh;max-height:none;background:black;z-index:5}
body.live #closePad,body.live #hint{position:fixed;z-index:6;bottom:18px}
body.live #closePad{right:18px}body.live #hint{left:18px;background:#0009}
body.live #hint:empty{display:none}
#closePad{font-weight:bold}#stamp{float:right;color:#70e5ce}
</style>""").replace('NVT Home Server</h1>', """<span id="stamp"></span>TX3 · Camera cổng</h1>
<p><a id="securePad">Dashboard · HTTPS 8444</a>
<a id="normalPad">HTTPS 8443</a></p>""").replace(
    '<a href="/ipad">iPad · Camera và chuông</a>', '').replace(
    '<button onclick="stopCam()">Đóng</button>', '<button id="closePad" onclick="stopCam()">Đóng camera</button>').replace(
    'function fast(){stopCam();', "function fast(){stopCam();document.body.classList.add('live');").replace(
    'function stopCam(){', "function stopCam(){document.body.classList.remove('live');").replace(
    "localStorage.auto==='1'", "localStorage.padBell!=='off'").replace(
    "localStorage.auto=this.checked?'1':'0'", "localStorage.padBell=this.checked?'on':'off'").replace(
    's.now-s.ring<30', 's.now-s.ring<6').replace('</script>', """
el('securePad').href='https://'+location.hostname+':8444/';
el('normalPad').href='https://'+location.hostname+':8443/';
function padClock(){el('stamp').textContent=new Date().toLocaleTimeString()}
padClock();setInterval(padClock,1000);
</script>""")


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
    if path in ('/', '/ipad', '/ipad/'):
        body = PAGE if path=='/' else IPAD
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
        try:
            with closing(sqlite3.connect(DB,timeout=1)) as db, db:
                body = json.dumps(db.execute('SELECT t,w FROM solar WHERE t>=? ORDER BY t',
                                             (now-86400,)).fetchall())
        except sqlite3.Error:
            start('503 Service Unavailable',headers+[('Content-Type',mime)])
            return [b'{"error":"history unavailable"}']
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

