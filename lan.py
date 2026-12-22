"""Optional LAN dashboard sharing the existing NVT HTTP listener."""
import mq_house
import asyncio
import base64
import hmac
import io
import json
import os
from pathlib import Path
import re
import sys
import time
from aiohttp import ClientError, web, ClientSession, ClientTimeout, DummyCookieJar, WSMsgType
from dashboard import CLOUD

ROOT=Path('/opt/nvt')
SESSION=Path('/var/lib/nvt/lan-session.json')


def page(html):
    def replace(start,end,value):
        nonlocal html
        a=html.index(start)
        html=html[:a]+value+html[html.index(end,a):]
    replace('function pair(){','function sample(){',"""var reason12='TX3 · Chưa ghép Gateway';
function pair(){
 disconnectMQ();nvtLocal=true;paired=false;state={};lastOK=0;render();
 $('badge').hidden=false;$('badge').textContent=reason12;
 $('badge').onclick=function(){location.reload()}
}
""")
    replace('function setupSolar(){','var nvtLocal=',"""function setupSolar(){msg('Cấu hình trên TX3 bằng SSH · sudo python3 lan.py mq')}
""")
    replace('function connectMQ(){','function updateSolar(){', '''function connectMQ(){
 if(demo||!state.solarEnabled||document.hidden||mqSocket||Date.now()<retryAt||!mqSet.length)return;
 var x=mqSocket=new XMLHttpRequest();mqSince=Date.now();x.close=function(){x.abort()};
 x.open('GET','/lan/solar');x.setRequestHeader('X-MQ','1');x.timeout=4000;
 x.onloadend=function(){
  if(mqSocket!==x)return;
  mqSocket=null;retryAt=Date.now()+1000;
  if(x.status!==200){mqNote='TX3 · Mất kết nối MQ';return}
  var s=JSON.parse(x.responseText),now=Date.now();mqNote=s.note;mqRows={};lastMQ=0;checkDay();
  s.rows.forEach(function(r){
   if(mqSet.indexOf(r.id)<0)return;
   var v=r.payload;if(v.limmiter_power==null)v.limmiter_power=v.limiter_power;
   if(v.limmiter_today==null)v.limmiter_today=v.limiter_today;
   lastMQ=Math.max(lastMQ,now-r.age);mqRows[r.id]={time:now-r.age,v:v};
   var daily=mqDaily[r.id]||(mqDaily[r.id]={});
   ['today_kwh','energy_today','limmiter_today'].forEach(function(k){if(typeof v[k]==='number'&&v[k]>=0)daily[k]=k==='limmiter_today'?Math.max(daily[k]||0,v[k]):v[k]})
  });
  if(lastMQ-cacheStamp>8000){cacheStamp=lastMQ;try{localStorage.setItem('solarDay',JSON.stringify({tag:dayTag,values:mqDaily}))}catch(e){}}
  state.solar=calculateSolar(mqSet,mqRows,mqDaily,now);solar();mqFeedback()
 };x.send()
}
''')
    html=html.replace(",'/'+path);if(job)",",'/lan/'+path);if(job)")
    html=html.replace("if(nvtLocal)return pair()", "if(nvtLocal)return location.reload()")
    html=html.replace("function send(d,c,value){","function send(d,c,value){if(!state.lanControl)return msg('Điều khiển đang tắt trên HTTP');")
    html=html.replace("b.disabled=!!test||demo||!a", "b.disabled=!state.lanControl||!!test||demo||!a")
    html=html.replace("b.textContent=test||demo?", "b.textContent=!state.lanControl?'Chỉ xem':test||demo?")
    html=html.replace('v1.0.1 · Camera','v1.1.2 · Camera')
    html=html.replace('</style>','''
#cards button[data-a],#openGate{touch-action:manipulation}
#cards button[data-a]:active,#openGate:active{transform:scale(.94);filter:brightness(1.45)}
#cards button.wait5{opacity:1;box-shadow:inset 0 0 0 2px #ffcb68;color:#ffda87}
</style>''',1)
    html=html.replace('function send(d,c,value){','''var pending5={},audio5,refreshTimer5;
function tap5(){
 try{if(navigator.vibrate&&navigator.vibrate(22))return}catch(e){}
 try{
  var a=audio5||(audio5=new (window.AudioContext||window.webkitAudioContext)());
  if(a.state==='suspended')a.resume().catch(function(){});
  var o=a.createOscillator(),gain=a.createGain(),t=a.currentTime;
  o.frequency.value=980;gain.gain.setValueAtTime(.09,t);
  gain.gain.exponentialRampToValueAtTime(.0001,t+.06);
  o.connect(gain);gain.connect(a.destination);o.start(t);o.stop(t+.065)
 }catch(e){}
}
function refresh5(){
 clearTimeout(refreshTimer5);
 if(document.hidden||asleep6)return;
 if(current6){refreshTimer5=setTimeout(refresh5,180);return}
 poll()
}
function finish5(id,p,error){
 if(pending5[id]!==p)return;
 clearTimeout(p.timer);delete pending5[id];delete lock[id];
 if(error){render();msg('Chưa xác nhận lệnh. Kiểm tra thiết bị.');refresh5()}
}
function confirm5(){
 (state.devices||[]).forEach(function(d){
  if(!ready(d))return;
  d.caps.forEach(function(c){
   var id=chan(d,c),p=pending5[id];
   if(p&&p.sent&&c.value===p.target)finish5(id,p,false)
  })
 })
}
function send(d,c,value){''')
    html=html.replace('state=s;updateSolar();','state=s;confirm5();updateSolar();')
    html=html.replace('function btn(v,label,cl,disabled){actions.push',"""function btn(v,label,cl,disabled){
 if(pending5[id]){cl+=' wait5';label=pending5[id].target?'… Bật':'… Tắt'}
 actions.push""")
    html=html.replace("if(g){\n  lock[id]=Infinity", "tap5();if(g){\n  lock[id]=Infinity")
    replace(" lock[id]=Date.now()+(c.type==='enum'","\n}", """ var p=null;
 if(c.type==='bool'){
  p=pending5[id]={target:value};lock[id]=Infinity;
  p.timer=setTimeout(function(){finish5(id,p,true)},8000)
 }else{
  lock[id]=Date.now()+450;
  setTimeout(function(){if(lock[id]<=Date.now()){delete lock[id];render()}},460)
 }
 render();
 api('command',{platform:d.platform,deviceId:d.id,capability:c.id,value:value,gate:g}).then(function(){
  if(p)p.sent=true;
  refresh5();
  if(p)[650,1600,3200,6000].forEach(function(ms){setTimeout(function(){if(pending5[id]===p)refresh5()},ms)})
 },function(){if(p)finish5(id,p,true);else msg('Chưa xác nhận lệnh. Kiểm tra thiết bị trước khi thử lại.')})""")

    # Commands sent from other clients have no local tap to trigger refresh5.
    # Reuse the normal poll guard and leave retry scheduling to the error path.
    html=html.replace('setInterval(poll,15000);', """
function externalState6(){
 if(!lastOK||current6||document.hidden||asleep6||nvtLocal||demo)return;
 poll()
}
setInterval(externalState6,2000);
window.addEventListener('focus',externalState6);
""")
    if 'function externalState6()' not in html:
        raise ValueError('Không tìm thấy lịch cập nhật trạng thái Dashboard')
    html=html.replace('layout();weather();forecast();if(demo)', 'layout();render();weather();forecast();if(demo)')
    if "'/lan/'+path" not in html or 'nvtNext' not in html or 'id=code ' in html:
        raise ValueError('Dashboard không tương thích')
    html=html.replace("'● Mất kết nối'", "(nvtLocal?reason12:'● Mất kết nối')")
    html=html.replace("if(x.status===401){paired=false;", """if(x.status===401){
 var denied={};try{denied=JSON.parse(x.responseText)}catch(ignore){}
 reason12=denied.error==='ip'?'IP '+denied.ip+' chưa được cấp quyền':denied.error==='unpaired'?'TX3 · Chưa ghép Gateway':'Phiên Gateway hết hạn · Kiểm tra Admin';
 paired=false;""")
    html=html.replace("function btn(v,label,cl,disabled){","function btn(v,label,cl,disabled){if(!demo&&!state.lanControl)disabled=true;")
    html=html.replace("Điều khiển đang tắt trên HTTP","Thiết bị này chỉ được xem")
    html=html.replace("$('badge').hidden=!demo&&!!lastOK;", "$('badge').hidden=!demo&&!!lastOK&&!!state.lanControl;")
    html=html.replace("reason12:'● Mất kết nối'):''", "reason12:'● Mất kết nối'):(!state.lanControl?'Chỉ xem':'')")
    html=html.replace("$('logout').onclick=function(){api('logout',{}).then(function(){location.reload()})};", "$('logout').hidden=true;$('sync').disabled=!state.lanControl;")
    html=html.replace("function prefsCall7(action){","function prefsCall7(action){if(!demo&&!state.lanControl&&action!=='read')return Promise.reject('readonly');")
    html=html.replace("Cấu hình trên TX3 bằng SSH · sudo python3 lan.py mq","Mở Admin → Gateway và MQ Solar")
    if "denied.error==='ip'" not in html or "api('logout'" in html:
        raise ValueError('Dashboard không tương thích với phân quyền')
    return html


def session():
    try:
        return json.loads(SESSION.read_text())
    except FileNotFoundError:
        return {}


def headers(cookie):
    return {'Origin':CLOUD,'Referer':CLOUD+'/', 'Cookie':cookie,'X-MQ':'1',
            'Content-Type':'text/plain;charset=UTF-8','User-Agent':'NVT-Home-Server/1.0.1'}


def masked_token(prompt='Gateway Token: '):
    import termios
    with open('/dev/tty', 'r+b', buffering=0) as tty:
        fd = tty.fileno()
        old = termios.tcgetattr(fd)
        mode = termios.tcgetattr(fd)
        mode[3] &= ~(termios.ECHO | termios.ICANON | termios.ECHONL)
        mode[3] |= termios.ISIG
        mode[6][termios.VMIN] = 1
        mode[6][termios.VTIME] = 0
        chars = []
        try:
            termios.tcsetattr(fd, termios.TCSANOW, mode)
            tty.write(prompt.encode())
            while True:
                ch = tty.read(1)
                if not ch or ch in (b'\x03', b'\x04'):
                    raise KeyboardInterrupt
                if ch in (b'\r', b'\n'):
                    return ''.join(chars)
                if ch in (b'\x08', b'\x7f', b'\x15'):
                    count = len(chars) if ch == b'\x15' else min(1, len(chars))
                    if count:
                        del chars[-count:]
                        tty.write(b'\b \b' * count)
                elif 32 <= ch[0] <= 126:
                    chars.append(chr(ch[0]))
                    tty.write(b'*')
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
            tty.write(b'\n')


async def pair(ipad,control):
    import ipaddress
    ip=ipaddress.IPv4Address(ipad)
    if not ip.is_private or ip.is_loopback:
        sys.exit('Cần IP Wi-Fi của iPad')
    code=re.sub(r'^Bearer\s+','',masked_token().strip(),flags=re.I)
    if len(code)<32:
        sys.exit('Token quá ngắn')
    async with ClientSession(timeout=ClientTimeout(total=25),cookie_jar=DummyCookieJar()) as client:
        async with client.post(CLOUD+'/pair',headers=headers(''),data=json.dumps({'code':code}),allow_redirects=False) as r:
            if r.status!=200 or not r.cookies:
                sys.exit('Ghép thất bại HTTP '+str(r.status))
            cookie='; '.join(k+'='+v.coded_value for k,v in r.cookies.items())
        async with client.get(CLOUD+'/state',headers=headers(cookie),allow_redirects=False) as r:
            if r.status!=200 or not isinstance((await r.json(content_type=None)).get('devices'),list):
                sys.exit('Không xác nhận được phiên Gateway')
    clients=dict(session().get('clients',{}))
    clients.pop(str(ip),None)
    save_session(dict(ip=str(ip),cookie=cookie,control=control,clients=clients))
    print('Đã ghép. Tải lại /dashboard trên iPad.')


def save_session(cfg):
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w',dir=SESSION.parent,delete=False) as f:
        json.dump(cfg,f)
        st=SESSION.parent.stat()
        os.fchown(f.fileno(),st.st_uid,st.st_gid)
    os.replace(f.name,SESSION)


def device_ids(raw):
    ids=re.split(r'[,;\s]+',raw.strip())
    if len(set(ids))!=len(ids) or not all(re.fullmatch(r'(CHG|GTIL)[a-zA-Z0-9_-]+',v) for v in ids):
        raise ValueError('ID phải bắt đầu bằng CHG hoặc GTIL và không được trùng')
    return ids


async def setup_mq():
    cfg=session()
    if not cfg.get('cookie'):
        sys.exit('Cần ghép Gateway trước bằng lệnh pair')
    try:
        ids=device_ids(input('Device ID (CHG..., GTIL..., cách nhau bằng dấu phẩy): '))
    except ValueError as e:
        sys.exit(str(e))
    key=re.sub(r'^Bearer\s+','',masked_token('MQ Solar API Token: ').strip(),flags=re.I)
    if not key:
        sys.exit('Chưa nhập token MQ')
    async with ClientSession(timeout=ClientTimeout(total=26),cookie_jar=DummyCookieJar()) as http:
        async with http.post(CLOUD+'/mq-config',headers=headers(cfg['cookie']),
                             data=json.dumps({'key':key,'ids':','.join(ids)}),allow_redirects=False) as r:
            if r.status!=200:
                sys.exit('Không lưu được MQ, HTTP '+str(r.status))
            from http.cookies import SimpleCookie
            jar=SimpleCookie()
            jar.load(cfg['cookie'])
            jar.update(r.cookies)
            cookie='; '.join(k+'='+v.coded_value for k,v in jar.items() if v['max-age']!='0')
        async with http.get(CLOUD+'/state',headers=headers(cookie),allow_redirects=False) as r:
            if r.status!=200:
                sys.exit('Không xác nhận được phiên Gateway')
            state=await r.json(content_type=None)
            if not state.get('solarEnabled') or set(state.get('mqIds') or [])!=set(ids):
                sys.exit('Chưa xác nhận được danh sách MQ, giữ nguyên phiên cũ')
        if cfg!=session():
            sys.exit('Phiên Gateway đã thay đổi. Vui lòng thử lại.')
        save_session(dict(cfg,cookie=cookie,ids=ids))
        print('Đã lưu cấu hình MQ cho',len(ids),'thiết bị. Tải lại Dashboard.')


def access(cfg,ip):
    if not ip or not cfg.get('cookie'):
        return None
    if ip==cfg.get('ip'):
        return cfg.get('control') is True
    role=cfg.get('clients',{}).get(ip)
    return role=='control' if role in ('view','control') else None


def solar_cfg(cfg):
    return {k:cfg[k] for k in ('cookie','ids') if k in cfg}


class Solar:
    def __init__(self):
        self.reset({})

    def reset(self,cfg):
        self.cfg=cfg
        self.rows={}
        self.note='Đang kết nối MQ'
        self.sent=-100

    def accept(self,msg,nvt,now):
        if not isinstance(msg,dict):
            return
        if msg.get('error'):
            self.note='MQ từ chối · Kiểm tra token và ID'
            return
        ident=msg.get('id')
        data=msg.get('payload')
        if ident not in self.cfg.get('ids',[]) or not isinstance(data,dict):
            return
        # Only forward numeric values used by the widget.
        fields=('charge_power','pv_voltage','pv_current','bat_voltage','bat_current',
                'output_power','ac_voltage','limiter_power','limmiter_power',
                'today_kwh','energy_today','limiter_today','limmiter_today')
        values={k:data[k] for k in fields if type(data.get(k)) in (int,float) and -1e12<data[k]<1e12}
        if not values:
            return
        self.rows[ident]=(now,values)
        self.note='MQ đang nhận dữ liệu'
        chargers=[v for v in self.cfg['ids'] if v.startswith('CHG')]
        if not chargers or now-self.sent<2:
            return
        total=0
        for key in chargers:
            stamp,row=self.rows.get(key,(-100,{}))
            if now-stamp>=15 or row.get('charge_power',-1)<0:
                return
            total+=row['charge_power']
        if nvt.connected and nvt.client.publish('nvt/solar',json.dumps({'watts':total}),qos=1).rc==0:
            self.sent=now

    def snapshot(self,now):
        rows=[dict(id=k,age=int((now-t)*1000),payload=v) for k,(t,v) in self.rows.items() if now-t<15]
        return dict(rows=rows,note=self.note if rows or self.note!='MQ đang nhận dữ liệu' else 'MQ mất dữ liệu')

    async def run(self,http,nvt):
        delay=1
        while True:
            try:
                cfg=solar_cfg(session())
                if cfg!=self.cfg:
                    self.reset(cfg)
                    delay=1
                if not cfg.get('ids') or not cfg.get('cookie'):
                    await asyncio.sleep(2)
                    continue
                async with http.ws_connect(CLOUD.replace('https:','wss:')+'/solar',
                                           headers=headers(cfg['cookie']),heartbeat=20) as ws:
                    self.note='MQ · Chờ bản tin'
                    while True:
                        msg=await asyncio.wait_for(ws.receive(),25)
                        if cfg!=solar_cfg(session()) or msg.type!=WSMsgType.TEXT:
                            break
                        data=json.loads(msg.data)
                        self.accept(data,nvt,time.monotonic())
                        if self.snapshot(time.monotonic())['rows']:
                            delay=1
            except Exception as exc:
                self.note='MQ mất kết nối · Đang thử lại'
                print('MQ:',type(exc).__name__,flush=True)
            for _ in range(delay):
                await asyncio.sleep(1)
                try:
                    changed=self.cfg!=solar_cfg(session())
                except (OSError,ValueError):
                    break
                if changed:
                    break
            delay=min(30,delay*2)


LAN_UNIT="""[Unit]
Wants=nvt-wifi.service
[Service]
ExecStart=
ExecStart=/usr/bin/python3 /opt/nvt/lan.py serve
NotifyAccess=main
WatchdogSec=60s
WatchdogSignal=SIGKILL
LogRateLimitIntervalSec=60s
LogRateLimitBurst=20
"""
WIFI_UNIT="""[Unit]
Description=NVT wlan0 reconnect
PartOf=nvt.service
After=network.target
[Service]
ExecStart=/usr/bin/python3 -I /opt/nvt/wifi_guard.py
Restart=on-failure
RestartSec=30
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
CapabilityBoundingSet=
RestrictAddressFamilies=AF_UNIX
"""
WIFI_SCRIPT="""import subprocess,time
from pathlib import Path

def run(*args):
    try:
        return subprocess.run(['wpa_cli','-i','wlan0',*args],capture_output=True,
                              text=True,timeout=4,check=True).stdout.splitlines()
    except (OSError,subprocess.SubprocessError,UnicodeError):
        return []

def disconnected():
    try:
        return Path('/sys/class/net/wlan0/carrier').read_text().strip()=='0'
    except OSError:
        return False

def check(count):
    if not disconnected():
        return 0
    if count<3:
        return count+1
    if 'wpa_state=DISCONNECTED' in run('status') and disconnected():
        run('reconnect')
    return 0

if __name__=='__main__':
    count=0
    while True:
        count=check(count)
        time.sleep(15)
"""
WIFI_PATH=Path('/etc/systemd/system/nvt-wifi.service')


def heartbeat():
    import socket
    path=os.getenv('NOTIFY_SOCKET')
    if path:
        with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as sock:
            sock.settimeout(.5)
            sock.sendto(b'WATCHDOG=1',('\0'+path[1:]) if path.startswith('@') else path)


def wireless():
    try:
        up=Path('/sys/class/net/wlan0/carrier').read_text().strip()=='1'
    except OSError:
        return None,None
    if up:
        try:
            for row in Path('/proc/net/wireless').read_text().splitlines():
                fields=row.split()
                if fields and fields[0]=='wlan0:':
                    signal=int(float(fields[3]))
                    if -120<=signal<0:
                        return up,signal
        except (OSError,ValueError,IndexError):
            pass
    return up,None


START_UNITS=('nvt','nvt-admin','nvt-camera','mosquitto','nvt-dashboard','nvt-wifi')

def startup_report():
    import subprocess
    try:
        result=subprocess.run(['systemctl','show','--no-pager','-p',
            'Id,UnitFileState,ActiveState,NRestarts,Wants',*[u+'.service' for u in START_UNITS]],
            capture_output=True,text=True,timeout=4,check=True)
    except (OSError,subprocess.SubprocessError):
        return []
    units={}
    for block in result.stdout.strip().split('\n\n'):
        fields=dict(line.split('=',1) for line in block.splitlines() if '=' in line)
        units[fields.get('Id','')]=fields
    rows=[]
    for name in START_UNITS:
        u=units.get(name+'.service',{})
        enabled=u.get('UnitFileState')=='enabled'
        if name=='nvt-wifi':
            main=units.get('nvt.service',{})
            enabled=enabled or (main.get('UnitFileState')=='enabled' and
                'nvt-wifi.service' in main.get('Wants','').split() and u.get('UnitFileState')=='static')
        retries=u.get('NRestarts','')
        rows.append(dict(name=name,active=u.get('ActiveState','unknown'),auto=enabled,
                         retries=int(retries) if retries.isdigit() else None))
    return rows


def read_journal(path):
    try:
        doc=json.loads(path.read_bytes())
        if not isinstance(doc,list):
            return []
        return [item for item in doc[:64] if isinstance(item,list) and len(item)==3
                and type(item[0]) is int and isinstance(item[1],str) and type(item[2]) is bool]
    except (OSError,ValueError):
        return []


def write_journal(path,rows):
    import tempfile
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
            temp=Path(f.name)
            f.write(json.dumps(rows,ensure_ascii=False).encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,path)
        return True
    except OSError:
        if temp:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
        return False


class Monitor:
    def __init__(self):
        self.states={}
        self.events=[]
        self.wifi=(None,None)
        self.path=SESSION.parent/'incidents.json'
        self.archive=[]
        self.revision=0
        self.written=0
        self.disk_ok=None
        self.units=[]

    def add(self,row):
        self.archive.insert(0,row)
        del self.archive[64:]
        self.revision+=1

    async def flush(self):
        if self.written!=self.revision:
            rev=self.revision
            self.disk_ok=await asyncio.to_thread(write_journal,self.path,list(self.archive))
            if self.disk_ok:
                self.written=rev

    async def maintain(self):
        while True:
            await self.flush()
            self.units=await asyncio.to_thread(startup_report)
            await asyncio.sleep(60)

    def track(self,name,ok):
        if ok is None:
            self.states.pop(name,None)
            return
        prior=self.states.get(name)
        self.states[name]=ok
        if prior!=ok and (prior is not None or not ok):
            self.events.insert(0,[int(time.time()),name,ok])
            self.add(self.events[0])
            del self.events[32:]

    async def watch(self,nvt,solar,task):
        start=time.monotonic()
        while True:
            if task.done():
                return  # Stop notifying systemd if the collector dies.
            heartbeat()
            self.wifi=wireless()
            self.track('Wi-Fi',self.wifi[0])
            self.track('Lưu lịch sử Solar',getattr(nvt,'history_ok',None))
            self.track('MQTT',getattr(nvt,'connected',None))
            if hasattr(nvt,'preview'):
                cam=nvt.preview.stats()
                self.track('Camera',bool(cam['fps_5s']) if cam['active'] else None)
            if time.monotonic()-start>=20:
                self.track('MQ Solar',bool(solar.snapshot(time.monotonic())['rows']) if solar.cfg.get('ids') else None)
            await asyncio.sleep(5)


def health(nvt,solar,started,gateway):
    import shutil
    now=time.monotonic()
    def number(path,key='',scale=1):
        try:
            for line in Path(path).read_text().splitlines():
                if line.startswith(key):
                    return round(float(line[len(key):].split()[0])/scale,1)
        except (OSError,ValueError,IndexError):
            pass
    disk=shutil.disk_usage('/')
    snap=solar.snapshot(now)
    ids=solar.cfg.get('ids',[])
    def count(prefix):
        return [sum(r['id'].startswith(prefix) for r in snap['rows']),
                sum(k.startswith(prefix) for k in ids)]
    sample=nvt.sample
    return dict(uptime=number('/proc/uptime'),service=int(now-started),
        temp=number('/sys/class/thermal/thermal_zone0/temp',scale=1000),
        ram=number('/proc/meminfo','MemAvailable:',1024),
        free=round(disk.free/2**30,2),disk_pct=round(100*disk.free/disk.total,1),
        mqtt=nvt.connected,ring=nvt.ring or None,
        solar_age=max(0,int(time.time()-sample[0])) if sample else None,
        chg=count('CHG'),inv=count('GTIL'),solar=snap['note'] if ids else 'Chưa cấu hình',
        gateway_age=int(now-gateway[0]) if gateway[0] is not None else None,
        gateway_status=gateway[1],camera=nvt.preview.stats())


HEALTH="""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TX3 · Trạng thái máy chủ</title><style>
body{margin:5vh auto;padding:0 5%;max-width:880px;background:#091725;color:#eff7ff;font:16px -apple-system,sans-serif}
a,b{color:#70e4cf}a{float:right}h1{font-size:28px;margin:25px 0 5px}
p,small{color:#acc4d9}main{display:grid;grid-template-columns:1fr 1fr;grid-gap:14px;margin:24px 0}
section{padding:19px;background:#142d41;border-radius:16px;line-height:1.6}strong{display:block;font-size:21px;margin:5px 0}
.warn strong,#err{color:#ffca76}@media(max-width:580px){main{grid-template-columns:1fr}}
</style><a href="/dashboard">Dashboard ↗</a><a href="/admin" style="margin-right:18px">Quản trị</a><b>NVT / TX3 MINI</b>
<h1>Trạng thái máy chủ</h1><small id="stamp">Đang đọc dữ liệu…</small>
<div id="err" role="alert"></div><main id="cards"></main><section><b>Khởi động cùng TX3</b><div id="units"></div><p>Kiểm tra mỗi phút · Số lần systemd tự khởi động lại trong phiên này</p></section>
<section style="margin-top:14px"><b>Nhật ký gần nhất · 64 sự kiện</b><div id="eventsNote"></div><div id="events" style="max-height:280px;overflow:auto"></div></section>
<p>Gateway ghi nhận các lần Dashboard đọc trạng thái. Khi iPad ngủ, số giây có thể tăng.</p>
<script>
function el(k){return document.getElementById(k)}
function fmt(x,u){return x==null?'—':x+u}
function duration(t){return t==null?'—':Math.floor(t/3600)+' giờ '+Math.floor(t/60)%60+' phút'}
function show(s){
 var c=s.camera,g=s.gateway_age,m=el('cards');m.textContent='';
 function card(label,value,detail,warn){
  var n=document.createElement('section');n.className=warn?'warn':'';
  ['small','strong','span'].forEach(function(tag,i){var a=document.createElement(tag);a.textContent=[label,value,detail][i];n.appendChild(a)});m.appendChild(n)
 }
 card('TX3 · Thời gian chạy',duration(s.uptime),'Dịch vụ NVT · '+duration(s.service),false)
 card('Nhiệt độ · RAM khả dụng',fmt(s.temp,' °C')+' · '+fmt(s.ram,' MiB'),'Ổ hệ thống còn '+s.free+' GiB ('+s.disk_pct+'%)',s.disk_pct<10||s.temp>=80)
 card('MQ Solar',s.solar,'Trong 15 giây · MPPT '+s.chg.join('/')+' · Inverter '+s.inv.join('/'),s.chg[0]<s.chg[1])
 card('MQTT · Chuông cửa',s.mqtt?'Đã kết nối':'Mất kết nối','Chuông gần nhất · '+(s.ring?new Date(s.ring*1000).toLocaleString():'Chưa ghi nhận'),!s.mqtt)
 card('Công suất tổng qua MQTT',s.solar_age==null?'Chưa có mẫu':s.solar_age+' giây trước','Cần đủ dữ liệu từ các MPPT',s.solar_age==null||s.solar_age>=15)
 card('Gateway · Lần đọc thành công',g==null?'Chưa ghi nhận':g+' giây trước','Lần hỏi gần nhất · '+(s.gateway_status||'Chưa hỏi'),!!s.gateway_status&&s.gateway_status!=='HTTP 200')
 card('Camera · Xem nhanh',c.active?c.fps_5s+' fps':'Đang nghỉ',c.active?'Tuổi ảnh · '+fmt(c.jpeg_age_ms,' ms'):'Mở camera để đo tốc độ',c.active&&!c.fps_5s)
 card('Wi-Fi · wlan0',s.wifi[0]==null?'Không đọc được':s.wifi[0]?'Đã kết nối':'Mất liên kết',s.wifi[1]==null?'Chưa có số đo tín hiệu':s.wifi[1]+' dBm',s.wifi[0]===false)
 card('Watchdog · NVT',s.watchdog?'Đã cấu hình':'Chưa bật','Giới hạn 60 giây',!s.watchdog)
 card('Lưu lịch sử Solar',s.history_ok==null?'Chờ kiểm tra':s.history_ok?'Có thể ghi':'Lỗi ghi · Thử lại sau 15 giây',s.history_last?'Mẫu đã lưu · '+new Date(s.history_last*1000).toLocaleString():'Chưa lưu mẫu',s.history_ok===false)
 el('units').textContent=s.units.length?'':'Chưa đọc được cấu hình systemd';
 s.units.forEach(function(u){
  var row=document.createElement('div');row.style.padding='7px 0';
  var running=u.active==='active';
  row.style.color=running&&u.auto?'#a3efdc':'#ffca76';
  row.textContent=u.name+' · '+(running?'Đang chạy':u.active)+' · '+(u.auto?(u.name==='nvt-wifi'?'Theo NVT':'Tự khởi động'):'Kiểm tra tự khởi động')+' · '+fmt(u.retries,' lần');
  el('units').appendChild(row)
 })
 el('eventsNote').textContent=s.journal_ok===false?'Lỗi lưu nhật ký · Chỉ còn trong RAM':'Ghi thay đổi mỗi phút';
 var events=el('events'),pos=events.scrollTop;
 events.textContent=s.journal.length?'':'Chưa có sự kiện';
 s.journal.forEach(function(e){var row=document.createElement('div');row.textContent=new Date(e[0]*1000).toLocaleString()+' · '+e[1]+(e[1]==='Khởi động dịch vụ NVT'?'':e[2]?' · Đã phục hồi':' · Gián đoạn');events.appendChild(row)})
 events.scrollTop=pos;
 el('stamp').textContent='v1.1.2 · Cập nhật lúc '+new Date().toLocaleTimeString();el('err').textContent=''
}
var busy=false;
function read(){
 if(document.hidden||busy)return;
 busy=true;var x=new XMLHttpRequest();x.open('GET','/api/health');x.timeout=4500;
 x.onloadend=function(){busy=false;try{if(x.status!==200)throw Error();show(JSON.parse(x.responseText))}
 catch(e){el('err').textContent='Không đọc được TX3. Dữ liệu dưới đây có thể đã cũ.'}};x.send()
}
read();setInterval(read,5000);document.addEventListener('visibilitychange',read)
</script></html>"""


def application(nvt,ip,html):
    started=time.monotonic()
    gateway=[None,None]
    monitor=Monitor()
    solar=Solar()
    app=web.Application(client_max_size=2**20)
    origin='http://'+ip+':8080'
    common={'Cache-Control':'no-store','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'}
    async def startup(app):
        nonlocal client
        async with ClientSession(timeout=ClientTimeout(total=25),cookie_jar=DummyCookieJar()) as client:
            if os.getenv('STATE_DIRECTORY'):
                monitor.archive=await asyncio.to_thread(read_journal,monitor.path)
                monitor.add([int(time.time()),'Khởi động dịch vụ NVT',True])
                maintenance=asyncio.create_task(monitor.maintain())
            else:
                maintenance=None
            task=asyncio.create_task(solar.run(client,nvt))
            watcher=asyncio.create_task(monitor.watch(nvt,solar,task))
            try:
                yield
            finally:
                if maintenance:
                    maintenance.cancel()
                    await asyncio.gather(maintenance,return_exceptions=True)
                    await monitor.flush()
                watcher.cancel()
                task.cancel()
                await asyncio.gather(task,watcher,return_exceptions=True)
    client=None
    app.cleanup_ctx.append(startup)

    async def handle(req):
        auth=req.headers.get('Authorization','')
        path=req.path
        if path.startswith('/lan/') or path.startswith('/dashboard'):
            if req.headers.get('Host')!=origin[7:] or req.headers.get('Origin',origin)!=origin:
                raise web.HTTPForbidden()
        if not hmac.compare_digest(auth.encode(),nvt.token):
            raise web.HTTPUnauthorized(headers={'WWW-Authenticate':'Basic realm="NVT"'})
        if path=='/admin' and req.method=='GET':
            raise web.HTTPFound(location='https://'+ip+':8445/admin')
        if path in ('/health','/api/health') and req.method=='GET':
            if path=='/health':
                return web.Response(text=HEALTH,content_type='text/html',headers=common)
            report=health(nvt,solar,started,gateway)
            report.update(units=monitor.units,journal=monitor.archive,journal_ok=monitor.disk_ok,
                          history_ok=getattr(nvt,'history_ok',None),history_last=getattr(nvt,'history_last',None))
            report.update(wifi=monitor.wifi,events=monitor.events,watchdog=bool(os.getenv('WATCHDOG_USEC')))
            return web.json_response(report,headers=common)
        if path in mq_house.IMAGES and req.method in ('GET','HEAD'):
            return mq_house.image_response(ROOT,path)
        if path in ('/dashboard','/dashboard/'):
            return web.Response(text=html,content_type='text/html',headers=common)
        if path.startswith('/lan/'):
            cfg=session()
            permission=access(cfg,req.remote)
            if permission is None:
                return web.json_response(dict(error='ip' if cfg.get('cookie') else 'unpaired',
                                               ip=req.remote),status=401,headers=common)
            route=path[4:]
            h=headers(cfg['cookie'])
            if req.headers.get('X-MQ')!='1':
                raise web.HTTPForbidden()
            if req.method=='GET' and route=='/solar':
                if solar_cfg(cfg)!=solar.cfg:
                    return web.json_response(dict(rows=[],note='Đang đổi phiên MQ'),headers=common)
                return web.json_response(solar.snapshot(time.monotonic()),headers=common)
            if req.method=='GET' and route=='/state':
                try:
                    async with client.get(CLOUD+route,headers=h,allow_redirects=False) as r:
                        if r.status!=200:
                            monitor.track('Gateway',False)
                            gateway[1]="HTTP "+str(r.status)
                            return web.json_response({},status=r.status,headers=common)
                        data=await r.json(content_type=None)
                        monitor.track('Gateway',True)
                        gateway[:]=[time.monotonic(),"HTTP 200"]
                        latest=session()
                        permission=access(latest,req.remote)
                        if permission is None:
                            return web.json_response(dict(error='ip',ip=req.remote),status=401,headers=common)
                        if latest.get('cookie')!=cfg.get('cookie'):
                            return web.json_response({},status=409,headers=common)
                        data['lanControl']=permission
                        return web.json_response(data,headers=common)
                except (asyncio.TimeoutError,OSError,ValueError,ClientError):
                    monitor.track('Gateway',False)
                    gateway[1]="Lỗi kết nối hoặc dữ liệu"
                    return web.json_response({},status=502,headers=common)
            if req.method!='POST' or req.headers.get('Origin')!=origin:
                raise web.HTTPForbidden()
            if route not in ('/prefs','/sync','/command'):
                raise web.HTTPForbidden()
            data=await req.read()
            if not permission:
                if route!='/prefs':
                    raise web.HTTPForbidden()
                try:
                    if json.loads(data)!={'action':'read'}:
                        raise web.HTTPForbidden()
                except (ValueError,RecursionError):
                    raise web.HTTPForbidden()
                data=b'{"action":"read"}'
            if session()!=cfg:
                raise web.HTTPForbidden()
            async with client.post(CLOUD+route,headers=h,data=data,allow_redirects=False) as r:
                return web.Response(body=await r.read(),status=r.status,content_type='application/json',headers=common)
        if req.method=='POST' and path in ('/api/solar','/api/doorbell'):
            role=access(session(),req.remote)
            if role is False or (role is None and req.remote!=ip):
                raise web.HTTPForbidden()
        if req.content_length and req.content_length>4096:
            raise web.HTTPRequestEntityTooLarge(max_size=4096,actual_size=req.content_length)
        data=await req.read()
        env={'PATH_INFO':path,'REQUEST_METHOD':req.method,'HTTP_AUTHORIZATION':auth,
             'CONTENT_LENGTH':str(len(data)),'wsgi.input':io.BytesIO(data)}
        result={}
        def start(status,headers):
            result.update(status=int(status[:3]),headers=headers)
        body=await asyncio.to_thread(nvt.app,env,start)
        if isinstance(body,list):
            return web.Response(body=b''.join(body),**result)
        response=web.StreamResponse(**result)
        try:
            await response.prepare(req)
            while True:
                chunk=await asyncio.to_thread(next,body,None)
                if chunk is None:
                    break
                await response.write(chunk)
        finally:
            body.close()
        return response
    app.router.add_route('*','/{path:.*}',handle)
    return app


def install_lan(uuid):
    import install
    install.check(uuid)
    if not (ROOT/'dashboard.py').is_file():
        sys.exit('Cần cài Dashboard HTTPS trước')
    page((ROOT/'dashboard.html').read_text())
    mq_house.install_images(ROOT,CLOUD,install.write)
    unit=Path('/etc/systemd/system/nvt.service.d')
    unit.mkdir(exist_ok=True)
    override=unit/'90-lan.conf'
    dest=ROOT/'lan.py'
    helper=ROOT/'wifi_guard.py'
    old={p:p.read_bytes() if p.exists() else None for p in [override,dest,helper,WIFI_PATH]}
    try:
        install.write(dest,Path(__file__).read_bytes(),0o644)
        install.write(helper,WIFI_SCRIPT,0o644)
        install.write(WIFI_PATH,WIFI_UNIT,0o644)
        install.write(override,LAN_UNIT,0o644)
        install.run('systemctl','daemon-reload')
        install.run('systemctl','restart','nvt')
        time.sleep(4)
        install.run('systemctl','is-active','nvt')
        ip=json.loads((ROOT/'nvt.json').read_text())['ip']
        import http.client
        conn=http.client.HTTPConnection(ip,8080,timeout=5)
        conn.request('GET','/dashboard')
        if conn.getresponse().status!=401:
            raise RuntimeError('Dashboard chưa sẵn sàng')
        print('http://'+ip+':8080/dashboard')
    except BaseException:
        if old[WIFI_PATH] is None and WIFI_PATH.exists():
            os.spawnlp(os.P_WAIT,'systemctl','systemctl','stop','nvt-wifi.service')
        for p,content in old.items():
            if content is None:
                p.unlink(missing_ok=True)
            else:
                install.write(p,content,0o644)
        install.run('systemctl','daemon-reload')
        install.run('systemctl','restart','nvt')
        raise


if __name__=='__main__':
    import uuid
    if sys.argv[1:]==['serve']:
        import server
        cfg=json.loads((Path(os.environ['CREDENTIALS_DIRECTORY'])/'config').read_text())
        server.token=b'Basic '+base64.b64encode(('admin:'+cfg['password']).encode())
        server.init()
        server.client=server.mqtt_start()
        html=page((ROOT/'dashboard.html').read_text())
        web.run_app(application(server,cfg['ip'],html),host=cfg['ip'],port=8080,access_log=None)
    elif os.geteuid():
        sys.exit('Cần sudo')
    elif len(sys.argv)==3 and sys.argv[1]=='setup':
        try:
            current=session()
            if not current.get('cookie'):
                asyncio.run(pair(sys.argv[2],False))
            elif current.get('ip')!=sys.argv[2]:
                sys.exit('IP hiện tại khác phiên đã lưu. Kiểm tra bằng lan.py status')
            else:
                print('Giữ phiên Gateway hiện có.')
            if not session().get('ids'):
                asyncio.run(setup_mq())
            else:
                print('MQ đã cấu hình. Dùng lan.py mq để thay đổi.')
        except KeyboardInterrupt:
            sys.exit('Đã hủy')
    elif sys.argv[1:]==['mq']:
        try:
            asyncio.run(setup_mq())
        except KeyboardInterrupt:
            sys.exit('Đã hủy')
    elif sys.argv[1:]==['status']:
        cfg=session()
        print('Gateway đã lưu cho '+cfg['ip'] if cfg else 'Chưa ghép Gateway')
        print('Thiết bị MQ đã lưu:',len(cfg.get('ids',[])))
    elif len(sys.argv)==3 and sys.argv[1]=='install':
        install_lan(str(uuid.UUID(sys.argv[2])))
    elif len(sys.argv)==3 and sys.argv[1] in ('pair','pair-control'):
        try:
            asyncio.run(pair(sys.argv[2],sys.argv[1]=='pair-control'))
        except KeyboardInterrupt:
            sys.exit('Đã hủy ghép Gateway.')
    elif sys.argv[1:]==['remove']:
        import install
        if WIFI_PATH.exists():
            install.run('systemctl','stop','nvt-wifi.service')
            WIFI_PATH.unlink()
            (ROOT/'wifi_guard.py').unlink(missing_ok=True)
        Path('/etc/systemd/system/nvt.service.d/90-lan.conf').unlink(missing_ok=True)
        SESSION.unlink(missing_ok=True)
        install.run('systemctl','daemon-reload')
        install.run('systemctl','restart','nvt')
    else:
        sys.exit('install UUID | pair IP | pair-control IP | remove')

