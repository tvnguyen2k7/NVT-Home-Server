"""TX3 administration, separate HTTPS listener. No shell or user-defined paths."""
import asyncio, base64, hashlib, hmac, ipaddress, json, os, re, secrets
import ssl, subprocess, sys, tempfile, time, uuid
from pathlib import Path
from urllib.parse import urlsplit
from aiohttp import BasicAuth, web, ClientSession, ClientTimeout, DummyCookieJar

ROOT=Path('/opt/nvt')
STATE=Path('/var/lib/private/nvt')
SESSION=STATE/'lan-session.json'
CAM=ROOT/'nvt-camera.json'
LAN=ROOT/'lan.py'
AUTH=ROOT/'admin.auth'
UNIT=Path('/etc/systemd/system/nvt-admin.service')
SERVICES=('nvt','nvt-camera','mosquitto','nvt-wifi','nvt-dashboard')
REPO='tvnguyen2k7/NVT-Home-Server'
HEAD={'Cache-Control':'no-store','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer',
      'X-Content-Type-Options':'nosniff'}
SERVICE="""[Unit]
Description=NVT local HTTPS administration
After=network-online.target nvt.service
Wants=nvt.service
[Service]
ExecStart=/usr/bin/python3 -I /opt/nvt/admin.py serve
Restart=on-failure
RestartSec=10
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectHome=yes
ProtectSystem=strict
ReadWritePaths=/opt/nvt /var/lib/private/nvt
ReadOnlyPaths=/opt/nvt/admin.py /opt/nvt/dashboard.key
ProtectKernelTunables=yes
ProtectControlGroups=yes
CapabilityBoundingSet=CAP_DAC_OVERRIDE CAP_CHOWN
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
UMask=0077
[Install]
WantedBy=multi-user.target
"""

def read(path):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as f:
        return f.read(131072)

def obj(path):
    return json.loads(read(path))

def write(path,data,mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.fchmod(f.fileno(),mode)
            if path in (SESSION,STATE/'members.json'):
                st=STATE.stat()
                os.fchown(f.fileno(),st.st_uid,st.st_gid)
            os.replace(f.name,path)
        finally:
            Path(f.name).unlink(missing_ok=True)

def key(password,salt):
    if not isinstance(password,str) or not 8<=len(password)<=128:
        raise ValueError
    return hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000,32)

def crypt(password,data,decode=False):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    magic=b'NVT9'
    if decode:
        if not data.startswith(magic) or len(data)>65536:
            raise ValueError
        return AESGCM(key(password,data[4:20])).decrypt(data[20:32],data[32:],magic)
    salt,iv=os.urandom(16),os.urandom(12)
    return magic+salt+iv+AESGCM(key(password,salt)).encrypt(iv,data,magic)

def private(ip):
    return any(ipaddress.IPv4Address(ip) in ipaddress.ip_network(net)
               for net in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))

ARCHIVE=ROOT/'archive'
WORKER='https://mq-dashboard-ipad.tvnguyen2k7.workers.dev'
CAMERAS=('c1c','cam2','cam3','cam4')

def cameras():
    return {k:v['source'] for k,v in obj(CAM)['paths'].items() if k in CAMERAS}

def camera_config(paths):
    if 'c1c' not in paths or set(paths)-set(CAMERAS):
        raise ValueError
    cam=obj(CAM)
    for k in CAMERAS:
        if k not in paths:
            cam['paths'].pop(k,None)
            continue
        validate(dict(session=None,source=paths[k]))
        cam['paths'].setdefault(k,dict(rtspTransport='tcp',sourceOnDemand=True))['source']=paths[k]
    users=[u for u in cam['authInternalUsers'] if u['user']=='admin']
    if len(users)!=1:
        raise ValueError
    u=users[0]
    u['permissions']=[a for a in u['permissions'] if a.get('path') not in CAMERAS or a.get('action')!='read']
    u['permissions'] += [dict(action='read',path=k) for k in paths]
    return json.dumps(cam).encode()

def archives():
    return sorted([p.name for p in ARCHIVE.glob('*.nvt') if re.fullmatch(r'[0-9]{10}\.nvt',p.name)],reverse=True)

def archive(force=False):
    ARCHIVE.mkdir(mode=0o700,exist_ok=True)
    now=int(time.time())
    files=archives()
    if files and not (ARCHIVE/'local.key').exists():
        raise ValueError
    if files and not force and 0<=now-int(files[0][:10])<86400:
        return
    data=snapshot()
    validate(data)
    if force and files and local_data(files[0])==data:
        return
    k=ARCHIVE/'local.key'
    if not k.exists():
        if files:
            raise ValueError
        write(k,secrets.token_hex(32).encode())
    while (ARCHIVE/(str(now)+'.nvt')).exists():
        now+=1
    write(ARCHIVE/(str(now)+'.nvt'),crypt(read(k).decode(),json.dumps(data).encode()))
    for old in archives()[7:]:
        (ARCHIVE/old).unlink()

def local_data(name):
    if name not in archives():
        raise ValueError
    data=json.loads(crypt(read(ARCHIVE/'local.key').decode(),read(ARCHIVE/name),True))
    validate(data)
    return data

def metrics(prev):
    vals=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    total,idle=sum(vals),sum(vals[3:5])
    cpu=None
    if prev and total>prev[0]:
        cpu=max(0,min(100,round(100*(1-(idle-prev[1])/(total-prev[0])),1)))
    mem={k:int(v.split()[0]) for k,v in (line.split(':') for line in Path('/proc/meminfo').read_text().splitlines())}
    ram=round(100*(1-mem['MemAvailable']/mem['MemTotal']),1)
    try:
        temp=round(int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000,1)
    except (OSError,ValueError):
        temp=None
    return (total,idle),[int(time.time()),cpu,ram,temp]

def service_status():
    try:
        out=subprocess.run(['systemctl','is-active',*SERVICES],capture_output=True,text=True,timeout=4)
        return dict(zip(SERVICES,out.stdout.splitlines()))
    except (OSError,subprocess.TimeoutExpired):
        return {}

def check_clients(clients,primary):
    if not isinstance(clients,dict) or len(clients)>16 or primary in clients:
        raise ValueError
    for address,role in clients.items():
        if not private(address) or role not in ('view','control'):
            raise ValueError


def update_access(request,server_ip):
    cfg=obj(SESSION)
    address=request['address']
    role=request['role']
    if (not cfg.get('cookie') or not isinstance(address,str) or
        not private(address) or address in (cfg['ip'],server_ip)):
        raise ValueError
    clients=dict(cfg.get('clients',{}))
    if request.get('previous')!=clients.get(address):
        raise ValueError
    if role=='remove':
        del clients[address]
    else:
        clients[address]=role
    check_clients(clients,cfg['ip'])
    archive(True)
    if cfg!=obj(SESSION):
        raise ValueError
    write(SESSION,json.dumps(dict(cfg,clients=clients)).encode())
    return clients


async def configure(d):
    from http.cookies import SimpleCookie
    old=obj(SESSION) if SESSION.exists() else {}
    ip=d['ipad']
    if not isinstance(ip,str) or not private(ip) or type(d['control']) is not bool:
        raise ValueError
    clients=old.get('clients',{})
    check_clients(clients,ip)
    sid=old.get('cookie','')
    gateway,token=[re.sub(r'^Bearer\s+','',d.get(k,'').strip(),flags=re.I) for k in ('gateway','mq')]
    ids=re.split(r'[,;\s]+',d.get('ids','').strip()) if d.get('ids','').strip() else []
    if len(ids)!=len(set(ids)) or len(ids)>100 or not all(re.fullmatch(r'(CHG|GTIL)[a-zA-Z0-9_-]+',v) for v in ids):
        raise ValueError
    if gateway and old.get('ids') and not token:
        raise ValueError
    async with ClientSession(timeout=ClientTimeout(total=24),cookie_jar=DummyCookieJar()) as client:
        async def call(path,body=None):
            nonlocal sid
            h={'X-MQ':'1','Origin':WORKER,'Referer':WORKER+'/','Cookie':sid,'Content-Type':'text/plain;charset=UTF-8'}
            async with client.request('POST' if body else 'GET',WORKER+path,headers=h,
                    data=json.dumps(body) if body else None,allow_redirects=False) as r:
                if r.status!=200:
                    raise ValueError
                if r.cookies:
                    jar=SimpleCookie()
                    jar.load(sid)
                    jar.update(r.cookies)
                    sid='; '.join(k+'='+v.coded_value for k,v in jar.items() if v['max-age']!='0')
                if not body:
                    return await r.json(content_type=None)
        if gateway:
            sid=''
            await call('/pair',dict(code=gateway))
        if not sid:
            raise ValueError
        if token:
            if not ids:
                raise ValueError
            await call('/mq-config',dict(key=token,ids=','.join(ids)))
        elif ids!=old.get('ids',[]):
            raise ValueError
        state=await call('/state')
        if not isinstance(state.get('devices'),list) or ids and (not state.get('solarEnabled') or set(state.get('mqIds') or [])!=set(ids)):
            raise ValueError
    cfg=dict(ip=ip,cookie=sid,control=d['control'],ids=ids,clients=clients)
    validate(dict(session=cfg,source=snapshot()['source']))
    if old!=(obj(SESSION) if SESSION.exists() else {}):
        raise ValueError
    write(SESSION,json.dumps(cfg).encode())

def snapshot():
    return dict(cameras=cameras(),session=obj(SESSION) if SESSION.exists() else None,
                source=obj(CAM)['paths']['c1c']['source'])

def validate(d):
    s=d['session']
    if s is not None:
        check_clients(s.get('clients',{}),s['ip'])
        if (not private(s['ip']) or type(s['control']) is not bool or
            not re.fullmatch(r'[ -~]{1,16384}',s['cookie']) or
            set(s)-{'ip','control','ids','cookie','clients'} or not isinstance(s.get('ids',[]),list)
            or not all(re.fullmatch(r'(CHG|GTIL)[A-Za-z0-9_-]+',v) for v in s.get('ids',[]))):
            raise ValueError
    if not isinstance(d['source'],str) or any(ord(c)<33 for c in d['source']):
        raise ValueError
    u=urlsplit(d['source'])
    if u.port==0:
        raise ValueError
    if u.scheme!='rtsp' or not private(u.hostname) or len(d['source'])>2048:
        raise ValueError

def ctl(*args):
    subprocess.run(['systemctl',*args],check=True,timeout=45,stdout=subprocess.DEVNULL)

def restart(name):
    if name not in SERVICES:
        raise ValueError
    ctl('restart',name+'.service')
    time.sleep(3)
    ctl('is-active','--quiet',name+'.service')

def install_changes(changes,services,ip):
    old={p:read(p) if p.exists() else None for p in changes}
    try:
        for p,data in changes.items():
            if data is None:
                p.unlink(missing_ok=True)
            else:
                write(p,data,0o644 if p.suffix=='.py' else 0o600)
        for name in services:
            restart(name)
        if 'nvt' in services:
            import http.client
            with_http=http.client.HTTPConnection(ip,8080,timeout=5)
            try:
                with_http.request('GET','/dashboard')
                if with_http.getresponse().status!=401:
                    raise ValueError
            finally:
                with_http.close()
    except Exception:
        for p,data in old.items():
            if data is None:
                p.unlink(missing_ok=True)
            else:
                write(p,data,0o644 if p.suffix=='.py' else 0o600)
        for name in services:
            ctl('restart',name+'.service')
        raise

def restore(d,ip):
    validate(d)
    paths=d.get('cameras',dict(cameras(),c1c=d['source']))
    config=camera_config(paths)
    install_changes({CAM:config,SESSION:json.dumps(d['session']).encode()
                     if d['session'] is not None else None},['nvt-camera','nvt'],ip)

def version(data):
    return tuple(map(int,re.search(r"'v1[.]0[.]1 · Camera','v(\d+)[.](\d+)[.](\d+) · Camera'",data.decode()).groups()))

async def fetch(url):
    async with ClientSession(timeout=ClientTimeout(total=18)) as http:
        async with http.get(url,allow_redirects=False) as r:
            if r.status!=200:
                raise ValueError
            data=await r.read()
            if len(data)>131072:
                raise ValueError
            return data

async def runtime_files(sha,code):
    # Only application modules executed by the unprivileged dashboard services.
    files={LAN:code}
    for name in ('server.py','dashboard.py','mq_house.py'):
        data=await fetch('https://raw.githubusercontent.com/'+REPO+'/'+sha+'/'+name)
        compile(data,name,'exec')
        files[ROOT/name]=data
    return files

async def latest():
    sha=json.loads(await fetch('https://api.github.com/repos/'+REPO+'/git/ref/heads/main'))['object']['sha']
    if not re.fullmatch('[a-f0-9]{40}',sha):
        raise ValueError
    code=await fetch('https://raw.githubusercontent.com/'+REPO+'/'+sha+'/lan.py')
    compile(code,'lan.py','exec')
    return sha,code

def tag(code):
    return '.'.join(map(str,version(code)))

async def overview(ip,password):
    auth='Basic '+base64.b64encode(('admin:'+password).encode()).decode()
    h={}
    try:
        async with ClientSession(timeout=ClientTimeout(total=4)) as http:
            async with http.get('http://'+ip+':8080/api/health',headers={'Authorization':auth},allow_redirects=False) as r:
                h=await r.json()
    except Exception:
        pass
    s=obj(SESSION) if SESSION.exists() else {}
    return dict(health=h,ipad=s.get('ip'),control=s.get('control'),version=tag(read(LAN)))

# Fixed catalogue. No package name, path or command is accepted from a form.
CATALOG={
 'vnstat':('vnStat','Thống kê lưu lượng mạng',None),
 'smartmontools':('SMART','Theo dõi sức khỏe ổ đĩa tương thích',None),
 'nodered':('Node-RED','Tạo luồng tự động hóa',1880),
 'tailscaled':('Tailscale','Mạng riêng từ xa',None),
 'smbd':('Samba','Chia sẻ tệp trong LAN',None),
 'go2rtc':('go2rtc','Phân phối video camera',1984),
 'grafana-server':('Grafana','Biểu đồ dữ liệu',3000),
 'zigbee2mqtt':('Zigbee2MQTT','Kết nối Zigbee',None),
 'AdGuardHome':('AdGuard Home','Lọc DNS',None)}
PACKAGES=('vnstat','smartmontools')
def addon_units():
    for name in CATALOG:
        for verb,cmd in [('auto','enable'),('manual','disable')]:
            yield name,verb,'/usr/bin/systemctl '+cmd+' '+name+'.service'
        if name in PACKAGES:
            yield name,'install','/usr/bin/apt-get -y --no-remove --no-install-recommends install '+name
            yield name,'update','/usr/bin/apt-get -y --no-remove --only-upgrade install '+name
            yield name,'remove','/usr/bin/dpkg --remove '+name

def job(name,verb):
    return 'nvt-tool-'+name+'-'+verb+'.service'

def setup_addons(install):
    for name,verb,cmd in addon_units():
        install.write(Path('/etc/systemd/system')/job(name,verb),
            '[Unit]\nDescription=NVT '+name+' '+verb+'\n[Service]\nType=oneshot\nTimeoutStartSec=infinity\nEnvironment=DEBIAN_FRONTEND=noninteractive\nExecStart='+cmd+'\n',0o644)

def catalogue():
    rows=[]
    units={}
    try:
        raw=subprocess.run(['systemctl','show','--no-pager','-p',
            'Id,Names,LoadState,ActiveState,UnitFileState,MemoryCurrent,CPUUsageNSec,ActiveEnterTimestampMonotonic',
            *[k+'.service' for k in CATALOG]],capture_output=True,text=True,timeout=4)
        for block in raw.stdout.strip().split('\n\n'):
            fields=dict(x.split('=',1) for x in block.splitlines() if '=' in x)
            for alias in [fields.get('Id','')]+fields.get('Names','').split():
                units[alias]=fields
    except (OSError,subprocess.TimeoutExpired):
        pass
    for name,(title,desc,port) in CATALOG.items():
        info=units.get(name+'.service',{})
        available=info.get('LoadState')=='loaded'
        verbs=['start','stop','restart','manual' if info.get('UnitFileState')=='enabled' else 'auto'] if available else []
        if name in PACKAGES and (available or info.get('LoadState')=='not-found'):
            verbs+=['update','remove'] if available else ['install']
        def metric(k):
            v=info.get(k,'')
            return int(v) if v.isdecimal() and int(v)<2**63 else None
        mem=metric('MemoryCurrent')
        cpu=metric('CPUUsageNSec')
        since=metric('ActiveEnterTimestampMonotonic')
        elapsed=time.monotonic()-(since or 0)/1e6
        rows.append(dict(id=name,title=title,desc=desc,port=port,ops=verbs,
            state=info.get('ActiveState') if available else ('missing' if info.get('LoadState')=='not-found' else 'unknown'),
            auto=info.get('UnitFileState')=='enabled',ram=round(mem/1048576,1) if mem is not None else None,
            cpu=round(cpu/1e7/elapsed,2) if cpu is not None and since and elapsed>1 and info.get('ActiveState')=='active' else None))
    return rows

def tool_action(name,verb):
    if name not in CATALOG or verb not in next(x['ops'] for x in catalogue() if x['id']==name):
        raise ValueError
    if verb in ('start','stop','restart'):
        ctl(verb,name+'.service')
    else:
        subprocess.run(['systemctl','start',job(name,verb)],check=True,timeout=1200,stdout=subprocess.DEVNULL)

def channels(state,settings):
    result={}
    for d in state['devices']:
        src=state.get('sources',{}).get(d['platform'],{})
        fresh=d.get('online') and src.get('ok') and all(0<=state['now']-t<35000 for t in (src.get('time',0),d.get('time',0)))
        for c in d.get('caps',[]):
            k=d['platform']+':'+d['id']+'/'+str(c['id'])
            title=str(d.get('name') or d['id'])+' · '+str(c.get('name') or c['id'])
            if c.get('type')!='bool' or k in (settings.get('gate'),settings.get('roller')) or re.search(r'cổng|cong\b|cửa|cua\b|khóa|khoá|gate|door|lock|roller',title,re.I):
                continue
            result[k]=dict(title=title,ready=bool(fresh),value=c.get('value'),
                command=dict(platform=d['platform'],deviceId=d['id'],capability=c['id'],gate=False))
    return result

async def gateway(cookie,path,data=None):
    h={'X-MQ':'1','Origin':WORKER,'Referer':WORKER+'/','Cookie':cookie,'Content-Type':'text/plain;charset=UTF-8'}
    async with ClientSession(timeout=ClientTimeout(total=8),cookie_jar=DummyCookieJar()) as client:
        async with client.request('POST' if data else 'GET',WORKER+path,headers=h,
                data=json.dumps(data) if data else None,allow_redirects=False) as r:
            if not 200<=r.status<300:
                raise ValueError
            if path!='/command':
                return await r.json(content_type=None)

async def switches(cookie):
    prefs=await gateway(cookie,'/prefs',{'action':'read'})
    return channels(await gateway(cookie,'/state'),prefs.get('settings') or {})

def valid_steps(r):
    for field,limit in [('extra',5),('guards',6)]:
        items=r.get(field,[])
        if not isinstance(items,list) or len(items)>limit:
            return False
        for step in items:
            if (not isinstance(step,dict) or not isinstance(step.get('target'),str) or
                not 1<=len(step['target'])<=300 or type(step.get('on')) is not bool or
                set(step)!=({'target','on','delay'} if field=='extra' else {'target','on'})):
                return False
            if field=='extra' and (type(step['delay']) is not int or not 0<=step['delay']<=3600):
                return False
    return r.get('match','all') in ('all','any')

def rule_channels(r):
    return [r['target']]+[v['target'] for v in r.get('extra',[])+r.get('guards',[])]

def guards_ok(r,choices):
    checks=[]
    for step in r.get('guards',[]):
        k=step['target']
        ch=choices[k]
        if not ch['ready'] or type(ch['value']) is not bool or ch['title']!=r['labels'][k]:
            return False
        checks.append(ch['value'] is step['on'])
    return not checks or (all(checks) if r['match']=='all' else any(checks))

def valid_rule(r):
    return (isinstance(r,dict) and valid_steps(r) and isinstance(r.get('name'),str) and 1<=len(r['name'].strip())<=60
        and r.get('when') in ('time','bell','above','below')
        and isinstance(r.get('at'),str) and bool(re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',r['at']))
        and isinstance(r.get('days'),list) and 1<=len(r['days'])<=7
        and all(type(v) is int and 0<=v<=6 for v in r['days'])
        and type(r.get('watts')) is int and 0<=r['watts']<=100000
        and type(r.get('on')) is bool and isinstance(r.get('target'),str) and 0<len(r['target'])<=300)

def due(r,st,s,now):
    clock=time.gmtime(now+7*3600)
    if clock.tm_wday not in r['days']:
        st.clear()
        return False
    kind=r['when']
    if kind=='time':
        return time.strftime('%H:%M',clock)==r['at'] and int(r.get('last',0))//60!=int(now)//60
    if kind=='bell':
        ring=s.get('ring') or 0
        return ring>max(r['armed'],r.get('last',0)) and 0<=now-ring<10
    if s.get('age') is None or not 0<=s['age']<15 or type(s.get('watts')) not in (int,float):
        st.clear()
        return False
    match=s['watts']>r['watts'] if kind=='above' else s['watts']<r['watts']
    if not match:
        st.clear()
        return False
    st.setdefault('since',now)
    if now-st['since']>=30 and not st.get('fired') and now-r.get('last',0)>=300:
        st['fired']=True
        return True
    return False

class Scenes:
    def __init__(self):
        self.path=ROOT/'scenes.json'
        self.invalid=False
        try:
            self.rules=obj(self.path) if self.path.exists() else {}
            if not isinstance(self.rules,dict) or not all(valid_rule(r) and r.get('id')==i and type(r.get('enabled')) is bool for i,r in self.rules.items()):
                raise ValueError
        except (OSError,ValueError):
            self.invalid=True
            self.rules={}
        self.memory={}
        self.running={}
        for r in self.rules.values():
            if r.get('result') in ('Đang chạy chuỗi','Đang kiểm tra'):
                r['result']='Đã dừng khi khởi động lại'
        self.lock=asyncio.Lock()
        self.error=''
        self.job=None
        self.message=''

    def save(self,rules):
        if self.invalid:
            raise ValueError
        payload=json.dumps(rules,ensure_ascii=False).encode()
        if len(payload)>100000:
            raise ValueError
        write(self.path,payload)
        self.rules=rules

    async def manage(self,d):
        async with self.lock:
            op=d['op']
            if op=='devices':
                choices=await switches(obj(SESSION)['cookie'])
                return dict(options={k:v['title'] for k,v in choices.items()})
            rules=self.rules.copy()
            i=d.get('id','')
            if op=='save':
                r=d['rule']
                if not valid_rule(r) or (i and i not in rules) or (not i and len(rules)>=32):
                    raise ValueError
                i=i or uuid.uuid4().hex
                rules[i]={k:r[k] for k in ('name','when','at','watts','target','on','days')}
                rules[i].update(enabled=False,id=i,extra=r.get('extra',[]),guards=r.get('guards',[]),match=r.get('match','all'))
            elif op=='delete':
                del rules[i]
            elif op=='toggle':
                r=rules[i]
                if d.get('enabled') is not (not r['enabled']):
                    raise ValueError
                if not r['enabled']:
                    cookie=obj(SESSION)['cookie']
                    choices=await switches(cookie)
                    labels={k:choices[k]['title'] for k in rule_channels(r)}
                    option=choices[r['target']]
                    if not all(choices[k]['ready'] and type(choices[k]['value']) is bool for k in labels) or cookie!=obj(SESSION)['cookie']:
                        raise ValueError
                    rules[i]=dict(r,labels=labels,enabled=True,armed=time.time(),account=hashlib.sha256(cookie.encode()).hexdigest(),label=option['title'])
                else:
                    rules[i]=dict(r,enabled=False)
                    if r.get('result')=='Đang chạy chuỗi':
                        rules[i]['result']='Đã tạm dừng'
            else:
                raise ValueError
            self.save(rules)
            task=self.running.pop(i,None)
            if task and not task.done():
                task.cancel()
            self.memory.pop(i,None)
            return self.view()

    def view(self):
        return dict(rules=[{k:v for k,v in r.items() if k!='account'} for r in self.rules.values()],
            warning="Kiểm tra /opt/nvt/scenes.json" if self.invalid else self.error,toolMessage=self.message)

    async def follow(self,r,cookie):
        i=r['id']
        for n,step in enumerate(r['extra'],2):
            await asyncio.sleep(step['delay'])
            async with self.lock:
                if self.rules.get(i,{}).get('run')!=r['run'] or not self.rules[i]['enabled']:
                    return
                try:
                    if obj(SESSION)['cookie']!=cookie:
                        raise ValueError
                    k=step['target']
                    ch=(await switches(cookie))[k]
                    if (not ch['ready'] or ch['title']!=r['labels'][k] or
                        type(ch['value']) is not bool or obj(SESSION)['cookie']!=cookie):
                        raise ValueError
                    if ch['value'] is not step['on']:
                        await gateway(cookie,'/command',dict(ch['command'],value=step['on']))
                except Exception:
                    self.save({**self.rules,i:dict(self.rules[i],result=f'Dừng tại bước {n} · kiểm tra Gateway và thiết bị')})
                    return
        async with self.lock:
            if self.rules.get(i,{}).get('run')==r['run'] and self.rules[i]['enabled']:
                self.save({**self.rules,i:dict(self.rules[i],result='Đã xử lý '+str(len(r['extra'])+1)+' bước')})

    async def tick(self,ip,password):
        active=[r for r in self.rules.values() if r['enabled']]
        if not active:
            self.error=''
            return
        self.error=''
        s={}
        if any(r['when']!='time' for r in active):
            try:
                async with ClientSession(timeout=ClientTimeout(total=3)) as client:
                    async with client.get('http://'+ip+':8080/api/status',auth=BasicAuth('admin',password),allow_redirects=False) as resp:
                        s=await resp.json(content_type=None)
                        if resp.status!=200 or 'ring' not in s:
                            raise ValueError
                self.error=''
            except Exception:
                self.error='Không đọc được chuông hoặc công suất'
                s={}
        for r in active:
            i=r['id']
            async with self.lock:
                if i in self.running and not self.running[i].done():
                    continue
                if self.rules.get(i)!=r or not due(r,self.memory.setdefault(i,{}),s,time.time()):
                    continue
                r=dict(r,last=int(time.time()),run=secrets.token_hex(8),result='Đang kiểm tra')
                self.save({**self.rules,i:r})
                try:
                    cookie=obj(SESSION)['cookie']
                    if hashlib.sha256(cookie.encode()).hexdigest()!=r['account']:
                        raise ValueError
                    choices=await switches(cookie)
                    if not guards_ok(r,choices):
                        self.save({**self.rules,i:dict(r,result='Bỏ qua · điều kiện chưa đạt hoặc dữ liệu cũ')})
                        continue
                    ch=choices[r['target']]
                    if not ch['ready'] or type(ch['value']) is not bool or ch['title']!=r['label'] or obj(SESSION)['cookie']!=cookie:
                        raise ValueError
                    if ch['value'] is r['on']:
                        result='Đã đúng trạng thái'
                    else:
                        await gateway(cookie,'/command',dict(ch['command'],value=r['on']))
                        result='Đã gửi lệnh'
                    if r.get('extra'):
                        result='Đang chạy chuỗi'
                        self.running[i]=asyncio.create_task(self.follow(r,cookie))
                except Exception:
                    result='Chưa xác nhận · kiểm tra Gateway và kênh'
                self.save({**self.rules,i:dict(r,result=result)})

    async def loop(self,ip,get_password):
        while True:
            try:
                await self.tick(ip,get_password())
            except Exception:
                self.error='Lỗi xử lý ngữ cảnh'
            await asyncio.sleep(3)

    async def tool(self,name,verb):
        self.message='Đang xử lý '+CATALOG[name][0]
        try:
            await asyncio.to_thread(tool_action,name,verb)
            self.message='Đã xử lý '+CATALOG[name][0]
        except Exception:
            self.message='Kiểm tra trạng thái và nhật ký systemd của '+CATALOG[name][0]


def members():
    path=STATE/'members.json'
    return obj(path) if path.exists() else {'users':{},'host':''}

def account_view():
    db=members()
    rows=[]
    for username,user in db['users'].items():
        rows.append(dict(name=username,**{k:user[k] for k in ('edit','camera','scope','allowed')}))
    devices=[]
    for path in STATE.glob('login-*.json'):
        try:
            entry=obj(path)
            user=db['users'].get(entry['name'])
            if user and entry['epoch']==user['epoch'] and entry['expires']>time.time():
                devices.append(dict(id=entry['id'],name=entry['name'],label=entry['label'],expires=entry['expires']))
        except (OSError,ValueError,KeyError,TypeError):
            continue
    return dict(users=rows,host=db['host'],sessions=devices)

def manage_account(d,secret,webpassword):
    db=members()
    op=d['op']
    users=db['users']
    if op=='host':
        host=d['host'].strip().lower()
        if host and (len(host)>253 or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?[.])+[a-z]{2,63}',host)):
            raise ValueError('Cần tên miền, không kèm đường dẫn.')
        db['host']=host
    elif op=='kick':
        for path in STATE.glob('login-*.json'):
            try:
                if obj(path)['id']==d['id']:
                    path.unlink(missing_ok=True)
                    break
            except (OSError,ValueError,KeyError):
                continue
        return account_view()
    else:
        name=d['name'].strip().lower()
        if not re.fullmatch('[a-z0-9][a-z0-9_.-]{2,31}',name):
            raise ValueError('Tên đăng nhập cần 3–32 ký tự.')
        if op=='delete':
            del users[name]
        elif op=='kickAll':
            users[name]['epoch']=secrets.token_hex(16)
        elif op in ('create','edit'):
            if (op=='edit')!=(name in users) or (op=='create' and len(users)>=24):
                raise ValueError('Kiểm tra tên tài khoản và giới hạn 24 người.')
            u=users.get(name,{'uid':secrets.token_hex(16)})
            pw=d.get('new','')
            if pw or op=='create':
                if not isinstance(pw,str) or not 8<=len(pw)<=128 or not pw.strip() or pw!=d.get('confirm') or pw==webpassword or hmac.compare_digest(key(pw,secret[:16]),secret[16:]):
                    raise ValueError('Nhập trùng hai lần, từ 8–128 ký tự, khác mật khẩu hệ thống.')
                salt=os.urandom(16)
                u['auth']=(salt+key(pw,salt)).hex()
            if (d['scope'] not in ('view','select','all') or type(d['edit']) is not bool or type(d['camera']) is not bool or
                not isinstance(d['allowed'],list) or len(d['allowed'])>128 or
                not all(isinstance(k,str) and re.fullmatch('[0-9a-f]{64}',k) for k in d['allowed'])):
                raise ValueError('Kiểm tra quyền thiết bị.')
            if d['scope']=='select' and not d['allowed']:
                raise ValueError('Chọn kênh được điều khiển.')
            u.update(epoch=secrets.token_hex(16),edit=d['edit'],camera=d['camera'],scope=d['scope'],
                     allowed=d['allowed'] if d['scope']=='select' else [])
            users[name]=u
        else:
            raise ValueError
    data=json.dumps(db).encode()
    if len(data)>125000:
        raise ValueError('Danh sách quyền quá dài.')
    write(STATE/'members.json',data)
    return account_view()

async def account_channels():
    data=await gateway(obj(SESSION)['cookie'],'/state')
    options={}
    for device in data['devices']:
        for cap in device['caps']:
            fields=[device['platform'],device['id'],cap['id']]
            code=hashlib.sha256(json.dumps(fields).encode()).hexdigest()
            options[code]=str(device.get('name') or device['id'])+' · '+str(cap.get('name') or cap['id'])+' ('+device['platform']+')'
    return options


def app(ip,password,secret):
    scenes=Scenes()
    site=web.Application(client_max_size=100000)
    host=ip+':8445'
    lock=asyncio.Lock()
    failures=[]
    candidate=None
    history=[]
    health={'error':False}
    tickets={}
    async def lifetime(app):
        ready=asyncio.Event()
        async def sample():
            prev=None
            while True:
                try:
                    prev,point=metrics(prev)
                    history.append(point)
                    del history[:-1440]
                    async with lock:
                        await asyncio.to_thread(archive)
                    health['error']=False
                except Exception as exc:
                    health['error']=True
                    print('Monitor:',type(exc).__name__,flush=True)
                ready.set()
                await asyncio.sleep(60 if prev else 120)
        task=asyncio.create_task(sample())
        await ready.wait()
        engine=asyncio.create_task(scenes.loop(ip,lambda:password))
        try:
            yield
        finally:
            engine.cancel()
            await asyncio.gather(engine,return_exceptions=True)
            for job in scenes.running.values():
                job.cancel()
            await asyncio.gather(*scenes.running.values(),return_exceptions=True)
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
    site.cleanup_ctx.append(lifetime)
    async def handle(req):
        nonlocal candidate,secret,password
        if req.host!=host:
            raise web.HTTPForbidden()
        if req.method=='GET':
            nonce=secrets.token_urlsafe(20)
            return web.Response(text=HTML.replace('NONCE',nonce),content_type='text/html',
                headers={**HEAD,'Content-Security-Policy':"default-src 'none'; connect-src 'self'; style-src 'unsafe-inline'; script-src 'nonce-"+nonce+"'; frame-ancestors 'none'; base-uri 'none'"})
        if req.headers.get('Origin')!='https://'+host or req.content_type!='application/json':
            raise web.HTTPForbidden()
        def reply(status=200,**data):
            return web.json_response(data,status=status,headers=HEAD)
        if lock.locked():
            return reply(409,error='Máy chủ đang bận, thử lại sau.')
        async with lock:
            now=time.monotonic()
            failures[:]=[t for t in failures if now-t<60]
            if len(failures)>=6:
                return reply(429,error='Chờ 60 giây rồi thử lại.')
            try:
                d=await req.json()
                tickets_copy=[k for k,v in tickets.items() if v<now]
                for k in tickets_copy:
                    del tickets[k]
                valid=(d.get('action')=='status' and d.get('ticket') in tickets) or hmac.compare_digest(await asyncio.to_thread(key,d['password'],secret[:16]),secret[16:])
            except Exception:
                valid=False
            if not valid:
                failures.append(now)
                return reply(401,error='Sai mật khẩu quản trị.')
            action=d.get('action')
            try:
                if action=='account':
                    if d['op']=='channels':
                        return reply(caps=await account_channels())
                    try:
                        return reply(accounts=await asyncio.to_thread(manage_account,d,secret,password))
                    except ValueError as err:
                        return reply(400,error=str(err) or 'Kiểm tra thông tin tài khoản.')
                if action=='scene':
                    try:
                        return reply(**await scenes.manage(d))
                    except Exception:
                        return reply(400,error='Kiểm tra phiên Gateway, kênh đang online và thông tin ngữ cảnh. Làm mới nếu đã sửa ở máy khác.')
                if action=='tool':
                    if scenes.job and not scenes.job.done():
                        return reply(409,error='Đang xử lý tiện ích khác.')
                    if d['id'] not in CATALOG or d['op'] not in ('install','update','remove','start','stop','restart','manual','auto'):
                        raise ValueError
                    scenes.job=asyncio.create_task(scenes.tool(d['id'],d['op']))
                    return reply(queued=True)
                if action=='passwd':
                    kind=d.get('kind')
                    try:
                        result=await asyncio.to_thread(apply_password,kind,d.get('new'),d.get('confirm'),True)
                    except PasswordError as err:
                        return reply(400,error=str(err))
                    if kind=='admin':
                        secret=result
                    else:
                        password=d['new']
                    tickets.clear()
                    return reply(done=True)
                if action=='status':
                    ticket=d.get('ticket')
                    if ticket not in tickets or not ticket:
                        ticket=secrets.token_urlsafe(32)
                        tickets[ticket]=now+310
                    cfg=obj(SESSION) if SESSION.exists() else {}
                    return reply(accounts=await asyncio.to_thread(account_view),**await overview(ip,password),**scenes.view(),tools=await asyncio.to_thread(catalogue),services=await asyncio.to_thread(service_status),
                        history=history,archives=archives(),archiveError=health['error'],ticket=ticket,
                        ids=cfg.get('ids',[]),cameras=list(cameras()),caller=req.remote,
                        clients=cfg.get('clients',{}),paired=bool(cfg.get('cookie')))
                if action=='access':
                    try:
                        clients=await asyncio.to_thread(update_access,d,ip)
                    except (ValueError,KeyError,FileNotFoundError):
                        return reply(400,error='Kiểm tra IP nội bộ, tránh IP iPad chính và TX3. Làm mới nếu quyền đã đổi.')
                    return reply(done=True,clients=clients)
                if action=='configure':
                    await asyncio.to_thread(archive,True)
                    await configure(d)
                elif action=='camera':
                    paths=cameras()
                    name=d['camera']
                    if name not in CAMERAS:
                        raise ValueError
                    if d.get('remove') and name!='c1c':
                        del paths[name]
                    else:
                        paths[name]=d['source']
                    config=camera_config(paths)
                    await asyncio.to_thread(archive,True)
                    services=['nvt-camera','nvt'] if name=='c1c' else ['nvt-camera']
                    await asyncio.to_thread(install_changes,{CAM:config},services,ip)
                elif action=='local':
                    data=await asyncio.to_thread(local_data,d['name'])
                    await asyncio.to_thread(archive,True)
                    await asyncio.to_thread(restore,data,ip)
                elif action=='restart':
                    await asyncio.to_thread(restart,d['name'])
                elif action=='backup':
                    data=snapshot()
                    validate(data)
                    blob=await asyncio.to_thread(crypt,d['passphrase'],json.dumps(data).encode())
                    return web.Response(body=blob,content_type='application/octet-stream',headers=HEAD)
                elif action=='restore':
                    encrypted=base64.b64decode(d['data'],validate=True)
                    raw=await asyncio.to_thread(crypt,d['passphrase'],encrypted,True)
                    data=json.loads(raw)
                    validate(data)
                    await asyncio.to_thread(archive,True)
                    await asyncio.to_thread(restore,data,ip)
                elif action=='check':
                    candidate=None
                    sha,code=await latest()
                    newer=version(code)>version(read(LAN))
                    if newer:
                        candidate=(sha,code)
                    return reply(newer=newer,sha=sha,version=tag(code))
                elif action=='update':
                    if not candidate or candidate[0]!=d['sha'] or version(candidate[1])<=version(read(LAN)):
                        return reply(409,error='Vui lòng kiểm tra lại phiên bản.')
                    code=candidate[1]
                    candidate=None
                    files=await runtime_files(d['sha'],code)
                    services=['nvt']
                    if files[ROOT/'dashboard.py']!=read(ROOT/'dashboard.py'):
                        services.insert(0,'nvt-dashboard')
                    await asyncio.to_thread(install_changes,files,services,ip)
                else:
                    raise ValueError
                return reply(done=True)
            except Exception as exc:
                print('Admin error',type(exc).__name__,flush=True)
                return reply(400,error='Thao tác chưa hoàn tất. Kiểm tra tệp, mật khẩu, dịch vụ hoặc kết nối.')
    site.router.add_get('/admin',handle,allow_head=False)
    site.router.add_post('/admin',handle)
    return site

HTML="""<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NVT · Quản trị TX3</title><style>
*{box-sizing:border-box}body{background:#091622;color:#eff8ff;font:16px/1.5 -apple-system,Segoe UI,sans-serif;margin:auto;padding:32px 5%;max-width:1120px}
small,b{color:#78e7d2}small{letter-spacing:2px}h1{margin:6px 0 18px;font-size:30px}h2{font-size:19px;margin:0 0 12px}
p{color:#b6cddd;font-size:15px}main{display:grid;grid-template-columns:1fr 1fr;gap:16px}
section{padding:20px;border-radius:18px;background:#142c40;min-width:0;border:1px solid #264156}
input,button{max-width:100%;border:0;border-radius:10px;padding:12px;margin:5px 4px 5px 0;font:inherit}
input{background:#081c2d;color:white;border:1px solid #3b6078;width:100%}button{background:#78e7d2;color:#062330;font-weight:600;cursor:pointer}
button.alt{background:#254c64;color:white}button:disabled{opacity:.45}#login{max-width:440px}#note{position:sticky;top:0;background:#091622;color:#ffce87;padding:10px 0;z-index:3}
#stats{font-size:19px;white-space:pre-line}#events{max-height:230px;overflow:auto;white-space:pre-line}
[hidden]{display:none!important}@media(max-width:720px){main{display:block}section{margin-bottom:14px}}
body{background:radial-gradient(ellipse at 8% 0,#153a48,transparent 48%),radial-gradient(ellipse at 96% 20%,#1b304b,transparent 55%),#071521;background-attachment:fixed;max-width:1250px}
section{background:rgba(20,43,62,.76);border:1px solid #ffffff20;box-shadow:0 12px 36px #0002;backdrop-filter:blur(14px);-webkit-backdrop-filter:blur(14px)}
#note{background:#0b1f30ed;padding:8px 14px;border-radius:12px;margin:12px 0}#note:empty{display:none}
.wide{grid-column:1/-1}.metrics{display:flex;flex-wrap:wrap;margin:0 -6px}.metric{flex:1;min-width:180px;padding:14px;margin:6px;border-radius:14px;background:#06182794}.metric strong{display:block;font-size:26px}.metric canvas{width:100%;height:85px;display:block}
label{display:block;font-size:14px;color:#bdd3e1;margin-top:9px}input[type=checkbox]{width:auto}
#services button{display:block;width:100%;text-align:left;margin:7px 0}#services span{float:right;color:#f7bd76}#services span.good{color:#72edd6}#services span.bad{color:#ff9499}
select{width:100%;padding:12px;border-radius:10px;border:1px solid #3b6078;background:#091d2b;color:#fff;font:inherit}
a{color:#88ead8;display:inline-block;margin:0 16px 6px 0}button:hover{filter:brightness(1.14)}button:active{transform:scale(.98)}
#aclRows>div{display:flex;align-items:center;flex-wrap:wrap;gap:8px;padding:10px 0;border-bottom:1px solid #ffffff1c}
#aclRows b{flex:1;min-width:145px}#aclRows button{font-size:14px;padding:8px 12px}
#aclRows .remove{color:#ffbda8;background:#492e38}
#aclRows span{min-width:120px}#aclEntry{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
#aclEntry input,#aclEntry select{flex:1;min-width:150px;width:auto}
.form115{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:12px;margin-top:14px}
#days115{display:flex;flex-wrap:wrap;gap:12px;margin-top:16px}#days115 input{width:auto}
.card115{background:#091c2b;border:1px solid #284758;border-radius:14px;padding:14px;margin:6px 0;overflow-wrap:anywhere}
.card115 button{font-size:14px;padding:10px}.card115 a,summary{cursor:pointer;color:#78e7d2}
</style><small>NVT HOME SERVER &nbsp; / &nbsp; TX3 MINI &nbsp; / &nbsp; ADMIN 2.3.0</small><h1>Quản trị máy chủ</h1>
<section id="login"><label>Mật khẩu quản trị HTTPS<input id="pw" type="password" autocomplete="current-password"></label><button id="enter">Đăng nhập</button></section>
<div id="note" role="status"></div>
<main id="panel" hidden>
<section class="wide"><h2>Hiệu năng · 24 giờ qua</h2><div class="metrics"><div class="metric">CPU<strong id="cpuVal"></strong><canvas width="560" height="170" id="cpu"></canvas></div><div class="metric">RAM đã dùng<strong id="ramVal"></strong><canvas width="560" height="170" id="ram"></canvas></div><div class="metric">Nhiệt độ<strong id="tempVal"></strong><canvas width="560" height="170" id="temp"></canvas></div></div><p id="stamp">Mẫu mỗi phút · Lưu trong RAM</p></section><section><h2>Tổng quan <b id="ver"></b></h2><div id="stats"></div><p id="devices"></p>
<button id="refresh">Làm mới</button><button class="alt" id="exit">Đăng xuất</button></section>
<section><h2>Dịch vụ</h2><p>Chọn dịch vụ cần khởi động lại. Kết nối liên quan sẽ gián đoạn ngắn.</p>
<div id="services"></div></section>
<section class="wide"><h2>Tài khoản Dashboard</h2>
<p><a id="url22" target="_blank" rel="noopener">Mở Dashboard HTTPS ↗</a> · Chỉ áp dụng trên cổng 8446. Quyền iPad cũ và mật khẩu Admin độc lập.</p>
<div id="users22"></div><details id="form22"><summary>Thêm hoặc sửa tài khoản</summary>
<div class="form115">
<label>Tên đăng nhập<input id="name22" autocomplete="off" maxlength="32" placeholder="3–32 ký tự a-z, 0-9, dấu chấm, gạch"></label>
<label>Mật khẩu mới<input id="pass22" type="password" autocomplete="new-password" maxlength="128" placeholder="8–128 ký tự"></label>
<label>Xác nhận<input id="again22" type="password" autocomplete="new-password" maxlength="128"></label>
<label>Điều khiển thiết bị<select id="scope22"><option value="view">Chỉ xem</option><option value="select">Theo kênh</option><option value="all">Tất cả, gồm cả cổng</option></select></label>
<label><input type="checkbox" id="cam22" style="width:auto"> Xem camera và chuông</label>
<label><input type="checkbox" id="ed22" style="width:auto"> Sửa và lưu giao diện riêng</label></div>
<p>Tất cả tài khoản xem được trạng thái thiết bị và điện mặt trời. Khi sửa, để trống mật khẩu để giữ nguyên. Lưu quyền sẽ đăng xuất tài khoản trên mọi máy.</p>
<div id="choose22" hidden><button id="fetch22">Tải kênh từ Gateway</button><div class="form115" id="caps22"></div></div>
<button id="save22">Lưu tài khoản</button><button class="alt" id="clear22">Hủy</button></details>
<h3>Phiên đăng nhập</h3><div id="sessions22"></div>
<details><summary>Truy cập qua Cloudflare Tunnel</summary>
<p>Chỉ khai báo tên miền sau khi đã bảo vệ bằng Cloudflare Access. Cài đặt này không tạo đường hầm. Để trống để tắt tên miền.</p>
<input id="host22" placeholder="home.example.com"><button id="remote22">Lưu tên miền</button></details></section>
<section class="wide"><h2>Ngữ cảnh tự động</h2>
<p>TX3 chạy theo giờ Việt Nam kể cả khi đóng trình duyệt. Mỗi ngữ cảnh điều khiển một kênh qua Gateway. Chỉ chọn công tắc an toàn để chạy tự động.</p>
<div id="sceneRows"></div><p id="sceneErr"></p>
<details id="builder"><summary>Thêm hoặc sửa ngữ cảnh</summary>
<div class="form115">
<label>Tên ngữ cảnh<input id="sceneName" maxlength="60" placeholder="Bật đèn sân buổi tối"></label>
<label>Khi<select id="trigger"><option value="time">Hằng ngày lúc</option><option value="bell">Có người bấm chuông</option><option value="above">Công suất mặt trời trên</option><option value="below">Công suất mặt trời dưới</option></select></label>
<label id="clockBox">Giờ Việt Nam<input type="time" id="clock115" value="18:00"></label>
<label hidden id="powerBox">Công suất (W)<input type="number" id="power115" min="0" max="100000" value="500"></label>
<label>Kênh thiết bị<select id="target115"></select></label>
<label>Thao tác<select id="on115"><option value="1">Bật</option><option value="0">Tắt</option></select></label>
</div>
<details><summary>Điều kiện bổ sung và chuỗi hành động</summary>
<p>Kiểm tra một lần ngay khi kích hoạt. Nếu có kênh mất kết nối, ngữ cảnh sẽ bỏ qua.</p>
<select id="mode23"><option value="all">Tất cả điều kiện (AND)</option><option value="any">Ít nhất một điều kiện (OR)</option></select>
<div id="guards23"></div><button id="addGuard23" class="alt">＋ Điều kiện</button>
<p>Thêm tối đa 5 bước sau hành động đầu tiên. Tạm dừng ngữ cảnh sẽ hủy các bước còn chờ. Không dùng cho tải cần tự ngắt an toàn.</p>
<div id="extra23"></div><button id="addStep23" class="alt">＋ Bước tiếp theo</button></details>
<div id="days115" aria-label="Ngày áp dụng"></div><p>Chọn Tải thiết bị để lấy kênh từ Gateway. Ngưỡng tính theo tổng công suất MPPT, không phải điện dư. Điều kiện phải duy trì 30 giây. Lưu xong cần kích hoạt riêng.</p>
<button id="fetch115" class="alt">Tải thiết bị</button><button id="save115">Lưu ngữ cảnh</button><button class="alt" id="reset115">Hủy</button></details></section>
<section class="wide"><h2>Kho tiện ích NVT</h2>
<p>vnStat và SMART dùng gói hệ điều hành. Các tiện ích cài riêng cần dịch vụ systemd tương ứng. CPU hiển thị trung bình từ khi khởi động dịch vụ. Đường dẫn web dùng cổng mặc định.</p>
<b id="toolNote"></b><div class="form115" id="store115"></div></section>
<section class="wide"><h2>Quyền truy cập Dashboard</h2>
<p id="who"></p><div id="aclRows"></div>
<p>Chỉ thêm IP của thiết bị tin cậy. Nên đặt IP cố định trên router. Quyền này áp dụng cho Gateway và MQ Solar trên Dashboard LAN.</p>
<div id="aclEntry"><input id="addr" aria-label="IPv4 thiết bị" placeholder="IPv4 thiết bị">
<select id="role" aria-label="Quyền"><option value="view">Chỉ xem</option><option value="control">Điều khiển</option></select>
<button id="addClient">Thêm thiết bị</button></div></section>
<section><h2>Gateway và MQ Solar</h2>
<p>Để trống token để giữ phiên. Nếu ghép Gateway mới, nhập lại token MQ và danh sách ID hiện có.</p>
<label>IPv4 iPad<input id="ipad"></label>
<label><input id="control" type="checkbox"> Cho phép điều khiển qua HTTP trong LAN</label>
<label>Gateway Token<input autocomplete="off" type="password" id="gw"></label>
<label>Device ID · CHG trước, GTIL sau<input id="ids"></label>
<label>MQ Solar API Token<input autocomplete="off" type="password" id="mq"></label>
<button id="savecfg">Kiểm tra và lưu</button></section>
<section><h2>Camera trong mạng nhà</h2><div id="links"></div>
<p>Chọn vị trí rồi nhập URL RTSP đầy đủ để thêm hoặc thay camera. Chuông cửa dùng C1C. Camera bổ sung xem qua HLS.</p>
<select id="cam"><option value="c1c">C1C · Camera cổng</option><option value="cam2">Camera 2</option><option value="cam3">Camera 3</option><option value="cam4">Camera 4</option></select>
<label>RTSP · IPv4 nội bộ<input id="source" type="password" autocomplete="off" placeholder="rtsp://…"></label>
<button id="savecam">Lưu camera</button><button id="deletecam" class="alt" disabled>Gỡ camera</button>
<h2 style="margin-top:24px">Bản sao trên TX3</h2>
<p id="archiveStatus"></p><select id="copies"></select><button class="alt" id="local">Khôi phục bản đã chọn</button></section>
<section><h2>Sao lưu và khôi phục</h2><p>Gồm nguồn RTSP, phiên Gateway, quyền iPad và ID Solar. Giữ mật khẩu sao lưu riêng để mở lại tệp.</p>
<label>Mật khẩu sao lưu · 8–128 ký tự<input type="password" autocomplete="new-password" id="pass"></label>
<button id="backup">Tải bản sao mã hóa</button><input type="file" id="file" accept=".nvt">
<button id="restore" class="alt">Khôi phục từ tệp</button></section>
<section><h2>Cập nhật ứng dụng NVT</h2><p id="info">Kiểm tra GitHub · Cập nhật Dashboard LAN, máy chủ, Dashboard HTTPS và ảnh MQ. Quản trị và hệ điều hành cập nhật riêng.</p>
<button id="check">Kiểm tra GitHub</button><button id="update" hidden>Cài phiên bản mới</button>
<h2 style="margin-top:22px">Nhật ký trong RAM</h2><div id="events"></div></section>
<section><h2>Đổi mật khẩu</h2>
<label>Tài khoản<select id="kind"><option value="admin">Quản trị HTTPS</option><option value="web">Dashboard và luồng camera NVT</option></select></label>
<p id="rules"></p>
<label>Mật khẩu Admin hiện tại<input id="currentPass" type="password" autocomplete="current-password" maxlength="128"></label>
<label>Mật khẩu mới<input id="newPass" type="password" autocomplete="new-password" maxlength="128"></label>
<label>Nhập lại mật khẩu mới<input id="confirmPass" type="password" autocomplete="new-password" maxlength="128"></label>
<button id="changePass">Đổi mật khẩu</button></section>
</main><script nonce="NONCE">
function el(id){return document.getElementById(id)}
var password='',sha='',expiry,busy=false
var edit115='',options115={},verbs115={install:'Cài đặt',remove:'Gỡ gói',update:'Cập nhật',start:'Chạy',stop:'Dừng',restart:'Khởi động lại',manual:'Tắt tự khởi động',auto:'Tự khởi động'};
function add115(parent,tag,text,click){
 var n=document.createElement(tag);n.textContent=text;
 if(click){n.onclick=click;n.className='alt'}
 parent.appendChild(n);return n
}
var weekdays=['T2','T3','T4','T5','T6','T7','CN'];
weekdays.forEach(function(day,i){
 var label=add115(el('days115'),'label',''),input=add115(label,'input','');
 input.type='checkbox';input.id='day115'+i;input.checked=true;add115(label,'span',day)
});
function pick115(key){
 var sel=el('target115');sel.textContent='';sel.add(new Option('Chọn kênh',''));
 Object.keys(options115).forEach(function(k){sel.add(new Option(options115[k],k))});
 sel.value=key||''
}
el('trigger').onchange=function(){
 el('clockBox').hidden=this.value!=='time';el('powerBox').hidden=['above','below'].indexOf(this.value)<0
};
var draft23={extra:[],guards:[]};
function rows23(){
 ['guards','extra'].forEach(function(group){
  var box=el(group+'23');box.textContent='';
  draft23[group].forEach(function(s,i){
   var line=add115(box,'div','');line.className='form115';
   var choice=add115(line,'select','');choice.add(new Option('Chọn kênh',''));
   Object.keys(options115).forEach(function(k){choice.add(new Option(options115[k],k))});
   if(s.target&&!options115[s.target])choice.add(new Option(s.target,s.target));
   choice.value=s.target;choice.onchange=function(){s.target=this.value};
   var sw=add115(line,'select','');sw.add(new Option('Bật','1'));sw.add(new Option('Tắt','0'));sw.value=s.on?'1':'0';sw.onchange=function(){s.on=this.value==='1'};
   if(group==='extra'){
    var label=add115(line,'label','Chờ sau bước trước (giây)');
    var delay=add115(label,'input','');delay.type='number';delay.min=0;delay.max=3600;delay.value=s.delay;delay.oninput=function(){s.delay=this.value===''?-1:Number(this.value)}
   }
   add115(line,'button','Bỏ',function(){draft23[group].splice(i,1);rows23()})
  })
 })
}
el('addGuard23').onclick=function(){if(draft23.guards.length<6){draft23.guards.push({target:'',on:true});rows23()}};
el('addStep23').onclick=function(){if(draft23.extra.length<5){draft23.extra.push({target:'',on:true,delay:5});rows23()}};
function editScene(r){
 draft23=JSON.parse(JSON.stringify({guards:r.guards||[],extra:r.extra||[]}));
 el('mode23').value=r.match||'all';rows23();
 weekdays.forEach(function(day,i){el('day115'+i).checked=!r.days||r.days.indexOf(i)>=0});
 edit115=r.id||'';el('sceneName').value=r.name||'';el('trigger').value=r.when||'time';el('trigger').onchange();
 el('clock115').value=r.at||'18:00';el('power115').value=r.watts==null?500:r.watts;el('on115').value=r.on===false?'0':'1';
 if(r.target&&!options115[r.target])options115[r.target]=r.label||r.target;
 pick115(r.target);el('builder').open=!!r.id;el('save115').textContent=r.id?'Lưu thay đổi':'Lưu ngữ cảnh'
}
el('reset115').onclick=function(){editScene({})};
el('fetch115').onclick=function(){run('scene',{op:'devices'})};
el('save115').onclick=function(){
 var target=el('target115').value,name=el('sceneName').value.trim(),when=el('trigger').value;
 var days=[];weekdays.forEach(function(day,i){if(el('day115'+i).checked)days.push(i)});
 if(!days.length){el('note').textContent='Chọn ít nhất một ngày.';return}
 if(!target||!name){el('note').textContent='Nhập tên và chọn kênh thiết bị.';return}
 run('scene',{id:edit115,op:'save',rule:{extra:draft23.extra,guards:draft23.guards,match:el('mode23').value,days:days,target:target,name:name,when:when,at:when==='time'?el('clock115').value:'18:00',watts:when==='above'||when==='below'?parseInt(el('power115').value,10):0,on:el('on115').value==='1'}})
};
function show115(d){
 if(d.options){options115=d.options;rows23();pick115(el('target115').value);return}
 if(d.rules){
 el('sceneErr').textContent=d.warning||'';var box=el('sceneRows');box.textContent='';
 if(!d.rules.length)add115(box,'p','Chưa có ngữ cảnh. Mở mục bên dưới để tạo.');
 d.rules.forEach(function(r){
 var row=add115(box,'div','');row.className='card115';
 var trigger={time:r.at,bell:'Chuông cửa',above:'Trên '+r.watts+' W',below:'Dưới '+r.watts+' W'}[r.when];
 add115(row,'b',r.name+' · '+(r.enabled?'Đang bật':'Đã tắt'));
 var summary=(r.days.length===7?'Hằng ngày':r.days.map(function(i){return weekdays[i]}).join(', '))+' · '+trigger+' → '+(r.on?'Bật ':'Tắt ')+(r.label||options115[r.target]||r.target);
 function describe(s){return (s.on?'Bật ':'Tắt ')+((r.labels||{})[s.target]||options115[s.target]||s.target)}
 if((r.guards||[]).length)summary+=' · Nếu '+r.guards.map(describe).join(r.match==='all'?' và ':' hoặc ');
 (r.extra||[]).forEach(function(step){summary+=' → '+step.delay+'s · '+describe(step)});
 add115(row,'p',summary);
 if(r.last)add115(row,'p',new Date(r.last*1000).toLocaleString()+' · '+r.result);
 add115(row,'button',r.enabled?'Tạm dừng':'Kích hoạt',function(){if(r.enabled||confirm('Kích hoạt '+summary+'? Chỉ dùng cho thiết bị an toàn.'))run('scene',{op:'toggle',id:r.id,enabled:!r.enabled})});
 add115(row,'button','Sửa',function(){editScene(r);el('sceneName').focus()});
 add115(row,'button','Xóa',function(){if(confirm('Xóa '+r.name+'?'))run('scene',{op:'delete',id:r.id})})
 });
 el('toolNote').textContent=d.toolMessage||''
 }
 if(!d.tools)return;
 var store=el('store115');store.textContent='';
 d.tools.forEach(function(t){
 var row=add115(store,'div','');row.className='card115';
 add115(row,'b',t.title);
 var state={active:'Đang chạy',failed:'Lỗi',inactive:'Đang dừng',unknown:'Chưa đọc được',missing:t.ops.length?'Chưa cài':'Cần cài riêng'}[t.state]||t.state;
 add115(row,'p',t.desc+' · '+state+(t.auto?' · Tự khởi động':'')+(t.ram==null?'':' · '+t.ram+' MiB')+(t.cpu==null?'':' · CPU '+t.cpu+'%'));
 t.ops.forEach(function(op){
 if((op==='start'&&t.state==='active')||(['stop','restart'].indexOf(op)>=0&&t.state!=='active'))return;
 add115(row,'button',verbs115[op],function(){if(confirm(verbs115[op]+' '+t.title+' trên TX3?'))run('tool',{id:t.id,op:op})})
 });
 if(t.port&&t.state==='active'){var link=add115(row,'a','Mở ↗');link.href='http://'+location.hostname+':'+t.port+'/';link.target='_blank';link.rel='noopener noreferrer'}
 })
}
function clearPass(){el('currentPass').value=el('newPass').value=el('confirmPass').value=''}
el('kind').onchange=function(){
 clearPass();
 el('rules').textContent=this.value==='admin'?'8–128 ký tự ASCII, có thể dùng dấu câu. Đổi xong cần đăng nhập lại.':'8–96 chữ cái không dấu hoặc chữ số. Dashboard và camera sẽ gián đoạn vài giây. Mật khẩu EZVIZ giữ nguyên.'
};
el('kind').onchange();
el('changePass').onclick=function(){
 if(!el('currentPass').value){el('note').textContent='Nhập lại mật khẩu Admin hiện tại.';return}
 run('passwd',{kind:el('kind').value,password:el('currentPass').value,new:el('newPass').value,confirm:el('confirmPass').value})
};
var allowed22=[];
el('url22').href='https://'+location.hostname+':8446/';
function accountForm22(u){
 el('name22').value=u?u.name:'';el('name22').disabled=!!u;el('pass22').value=el('again22').value='';
 el('cam22').checked=!!(u&&u.camera);el('ed22').checked=!!(u&&u.edit);
 el('scope22').value=u?u.scope:'view';allowed22=u?u.allowed.slice():[];
 el('caps22').textContent='';el('scope22').onchange();el('form22').open=!!u
}
function accounts22(data){
 if(!data)return;
 var list=el('users22'),sessions=el('sessions22');list.textContent=sessions.textContent='';
 if(!loaded)el('host22').value=data.host;
 data.users.forEach(function(u){
  var row=add115(list,'div','');row.className='card115';add115(row,'b',u.name);
  add115(row,'p',({view:'Chỉ xem',select:u.allowed.length+' kênh',all:'Tất cả thiết bị'})[u.scope]+(u.camera?' · Camera':'')+(u.edit?' · Sửa giao diện':''));
  add115(row,'button','Sửa',function(){accountForm22(u);el('form22').scrollIntoView()});
  add115(row,'button','Đăng xuất mọi máy',function(){if(confirm('Đăng xuất '+u.name+'?'))run('account',{op:'kickAll',name:u.name})});
  add115(row,'button','Xóa',function(){if(confirm('Xóa tài khoản '+u.name+'?'))run('account',{op:'delete',name:u.name})})
 });
 if(!data.sessions.length)add115(sessions,'p','Chưa có phiên đang hoạt động');
 data.sessions.forEach(function(s){var row=add115(sessions,'div','');add115(row,'span',s.name+' · '+s.label+' · đến '+new Date(s.expires*1000).toLocaleString()+' ');add115(row,'button','Thu hồi',function(){run('account',{op:'kick',id:s.id})})})
}
el('scope22').onchange=function(){el('choose22').hidden=this.value!=='select'};
el('clear22').onclick=function(){accountForm22(null)};
el('remote22').onclick=function(){run('account',{op:'host',host:el('host22').value})};
el('fetch22').onclick=function(){run('account',{op:'channels'})};
el('save22').onclick=function(){
 if(el('scope22').value==='all'&&!confirm('Cho phép điều khiển mọi thiết bị, kể cả cổng và cửa?'))return;
 run('account',{op:el('name22').disabled?'edit':'create',name:el('name22').value,new:el('pass22').value,confirm:el('again22').value,edit:el('ed22').checked,camera:el('cam22').checked,scope:el('scope22').value,allowed:allowed22})
};
function caps22(data){
 var box=el('caps22');box.textContent='';
 Object.keys(data).forEach(function(id){
  var row=add115(box,'label',''),b=add115(row,'input','');b.type='checkbox';b.style.width='auto';b.checked=allowed22.indexOf(id)>=0;
  b.onchange=function(){allowed22=allowed22.filter(function(k){return k!==id});if(b.checked)allowed22.push(id)};
  add115(row,'span',data[id])
 })
}
function logout(){accountForm22(null);el('users22').textContent=el('sessions22').textContent='';options115={};editScene({});el('sceneRows').textContent=el('store115').textContent='';clearPass();el('aclRows').textContent='';el('addr').value='';el('role').value='view';ticket='';loaded=false;['source','gw','mq','ids','ipad'].forEach(function(k){el(k).value=''}) ;password='';sha='';el('pw').value=el('pass').value=el('file').value='';el('panel').hidden=true;el('login').hidden=false;el('note').textContent='';el('update').hidden=true;clearTimeout(expiry)}
function draw(d){accounts22(d.accounts);show115(d);
 refreshView(d);el('stamp').textContent='Mẫu mỗi phút · Lưu trong RAM · Làm mới 15 giây · '+new Date().toLocaleTimeString();var h=d.health,c=h.camera||{};
 el('panel').hidden=false;el('login').hidden=true;el('pw').value='';
 el('ver').textContent='LAN v'+d.version;
 el('stats').textContent=h.service==null?'Chưa đọc được dịch vụ NVT':(h.temp==null?'—':h.temp+' °C')+' · '+h.ram+' MiB RAM trống · '+h.free+' GiB ổ trống';
 el('devices').textContent='iPad '+(d.ipad||'chưa ghép')+' · '+(d.control?'Cho phép điều khiển':'Chỉ xem')+' · '+(h.gateway_status||'Chưa có kết quả Gateway')+' · '+(h.solar||'MQ chưa rõ')+' · '+(c.active?c.fps_5s+' fps':'Camera nghỉ hoặc chưa rõ');
 el('events').textContent=(h.events||[]).map(function(e){return new Date(e[0]*1000).toLocaleString()+' · '+e[1]+(e[2]?' đã phục hồi':' gián đoạn')}).join('\\n')||'Chưa có sự kiện'
}
async function run(action,extra,auto){
 if(busy){if(!auto)el('note').textContent='Đang tải dữ liệu. Vui lòng thử lại.';return}
 if(action==='status'&&!password)password=el('pw').value;
 if(!password){el('note').textContent='Nhập mật khẩu quản trị.';return}
 busy=true;if(!auto){clearTimeout(expiry);el('note').textContent='Đang xử lý…'}
 try{
 var r=await fetch('/admin',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(Object.assign({password:auto?'':password,ticket:auto?ticket:'',action:action},extra||{}))});
 if(r.status===401)logout();
 if(!r.ok)throw Error((await r.json()).error||'Yêu cầu thất bại');
 if(!password)return;
 if(action==='backup'){
 var a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download='TX3-'+Date.now()+'.nvt';document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(a.href)},60000)
 }else{
 var d=await r.json();
 if(action==='account'){if(d.caps)caps22(d.caps);else{accounts22(d.accounts);if(['create','edit','delete'].indexOf(extra.op)>=0)accountForm22(null)}el('note').textContent='Đã cập nhật.';return}
 if(action==='tool'){el('toolNote').textContent=el('note').textContent='Đã tiếp nhận. Trạng thái cập nhật sau 15 giây.';return}
 if(action==='scene'){if(extra.op==='save'||extra.op==='delete')editScene({});show115(d);el('note').textContent=d.options?'Đã tải '+Object.keys(d.options).length+' kênh.':extra.op==='save'?'Đã lưu ở trạng thái tắt.':'Đã cập nhật ngữ cảnh.';return}
 if(action==='passwd'&&d.done){logout();el('note').textContent='Đã đổi mật khẩu. Vui lòng đăng nhập lại.';return}
 if(action==='status')draw(d);
 if(action==='access'){renderClients(d.clients);el('addr').value='';el('role').value='view'}
 if(d.done&&['configure','local','restore'].indexOf(action)>=0)loaded=false;
 if(action==='check'){sha=d.sha;el('info').textContent=(d.newer?'Có bản mới v':'GitHub v')+d.version+' · '+sha.slice(0,10);el('update').hidden=!d.newer}
 if(action==='update')el('update').hidden=true
 }
 if(!auto)el('note').textContent=action==='access'?'Đã lưu quyền. Tải lại Dashboard trên thiết bị vừa cấp quyền.':action==='status'?'Dữ liệu lúc '+new Date().toLocaleTimeString():'Đã hoàn tất. Nhấn Làm mới để xem trạng thái.'
 }catch(e){el('note').textContent=e.message}
 finally{busy=false;if(action==='account')el('pass22').value=el('again22').value='';if(action==='passwd')clearPass();if(!auto){if(action==='configure'){el('gw').value=el('mq').value=''}if(action==='camera')el('source').value='';if(action==='backup'||action==='restore')el('pass').value='';expiryAt=Date.now()+300000;expiry=setTimeout(logout,300000)}}
}
el('enter').onclick=el('refresh').onclick=function(){run('status')};
el('pw').onkeydown=function(e){if(e.key==='Enter')run('status')};
el('exit').onclick=logout;
window.addEventListener('pagehide',logout);
var names={'nvt':'Máy chủ NVT','nvt-camera':'Camera','mosquitto':'MQTT','nvt-wifi':'Giám sát Wi-Fi','nvt-dashboard':'Dashboard HTTPS'};
Object.keys(names).forEach(function(k){var b=document.createElement('button');b.className='alt';b.textContent=names[k];var dot=document.createElement('span');dot.id='svc-'+k;b.appendChild(dot);b.onclick=function(){if(confirm('Khởi động lại '+names[k]+'?'))run('restart',{name:k})};el('services').appendChild(b)});
el('check').onclick=function(){run('check')};
el('update').onclick=function(){if(confirm('Cài ứng dụng NVT '+sha.slice(0,10)+' và khởi động lại NVT?'))run('update',{sha:sha})};
el('backup').onclick=function(){if(Array.from(el('pass').value).length<8||Array.from(el('pass').value).length>128)return alert('Cần 8–128 ký tự');run('backup',{passphrase:el('pass').value})};
el('restore').onclick=function(){
 var f=el('file').files[0];if(!f||f.size>65536)return alert('Chọn tệp .nvt hợp lệ');
 if(!confirm('Thay thế phiên Gateway, quyền iPad, MQ và nguồn camera bằng bản sao đã chọn? NVT và camera sẽ khởi động lại.'))return;
 var reader=new FileReader();reader.onload=function(){run('restore',{passphrase:el('pass').value,data:reader.result.split(',')[1]})};reader.readAsDataURL(f)
}
var ticket='',loaded=false,expiryAt=0;
function chart(id,rows,index,color,unit){
 var a=el(id),ctx=a.getContext('2d'),w=a.width,h=a.height;
 ctx.clearRect(0,0,w,h);ctx.lineWidth=2;
 for(var i=0;i<4;i++){ctx.strokeStyle='#294659';ctx.beginPath();ctx.moveTo(0,6+i*(h-12)/3);ctx.lineTo(w,6+i*(h-12)/3);ctx.stroke()}
 var last=null,t=Date.now()/1000;ctx.fillStyle=ctx.strokeStyle=color;ctx.lineWidth=4;
 if(rows.length)t=rows[rows.length-1][0];
 rows.forEach(function(r){if(r[index]==null||r[0]<t-86400)return;
 var x=6+(w-12)*(1-(t-r[0])/86400),y=h-6-(h-12)*Math.min(100,Math.max(0,r[index]))/100;
 if(last&&r[0]-last[2]<150){ctx.beginPath();ctx.moveTo(last[0],last[1]);ctx.lineTo(x,y);ctx.stroke()}
 last=[x,y,r[0],r[index]]});
 if(last){ctx.beginPath();ctx.arc(last[0],last[1],6,0,2*Math.PI);ctx.fill()}
 el(id+'Val').textContent=last?last[3]+unit:'Đang đo'
}
var primaryIP='',primaryCan=false,clientIP='',roles={};
function changeAccess(address,role){
 if(!address||address===primaryIP)return alert('Nhập IP khác iPad chính.');
 var label=role==='remove'?'Thu hồi quyền của ':role==='control'?'Cho phép điều khiển thiết bị và cổng từ ':'Chỉ cho xem từ ';
 if(confirm(label+address+'?'))run('access',{address:address,role:role,previous:roles[address]||null})
}
function renderClients(list){
 roles=list;var box=el('aclRows');box.textContent='';
 function row(ip,role,main){
  var r=document.createElement('div'),title=document.createElement('b'),tag=document.createElement('span');
  title.textContent=ip+(main?' · iPad chính':ip===clientIP?' · Máy này':'');
  tag.textContent=role==='control'?'Điều khiển':'Chỉ xem';r.appendChild(title);r.appendChild(tag);
  function add(text,to,cls){var b=document.createElement('button');b.className=cls;b.textContent=text;b.onclick=function(){changeAccess(ip,to)};r.appendChild(b)}
  if(!main){add(role==='control'?'Chuyển sang chỉ xem':'Cho điều khiển',role==='control'?'view':'control','alt');add('Thu hồi','remove','remove')}
  box.appendChild(r)
 }
 if(primaryIP)row(primaryIP,primaryCan?'control':'view',true);
 Object.keys(list).forEach(function(ip){row(ip,list[ip],false)})
}
el('addClient').onclick=function(){var ip=el('addr').value.trim();if(roles[ip])return alert('IP đã có trong danh sách. Đổi quyền ở dòng tương ứng.');changeAccess(ip,el('role').value)};
function refreshView(d){
 primaryIP=d.ipad;primaryCan=d.control;clientIP=d.caller;
 el('who').textContent='IP đang truy cập Admin · '+clientIP;
 renderClients(d.clients);
 el('addClient').disabled=!d.paired;
 el('gw').placeholder=d.paired?'******** · Đã ghép':'Chưa ghép';
 el('mq').placeholder=d.paired&&d.ids.length?'******** · Đã cấu hình':'Chưa cấu hình';
 if(!loaded&&clientIP!==primaryIP&&!roles[clientIP])el('addr').value=clientIP;

 ticket=d.ticket;
 chart('cpu',d.history,1,'#70e7cf','%');chart('ram',d.history,2,'#81bafa','%');chart('temp',d.history,3,'#ffbe76',' °C');
 Object.keys(names).forEach(function(k){var v=d.services[k],node=el('svc-'+k);
 node.textContent=v==='active'?'● Đang chạy':v==='inactive'?'● Đã dừng':v==='failed'?'● Lỗi':v||'Chưa rõ';node.className=v==='active'?'good':v==='failed'||v==='inactive'?'bad':''});
 if(!loaded){el('ipad').value=d.ipad||'';el('ids').value=d.ids.join(', ');el('control').checked=d.control;loaded=true}
 var copies=el('copies'),before=copies.value;
 if(copies.dataset.items!==d.archives.join()){
 copies.textContent='';copies.dataset.items=d.archives.join();
 d.archives.forEach(function(k){var o=new Option(new Date(parseInt(k,10)*1000).toLocaleString(),k);copies.add(o)});
 if(d.archives.indexOf(before)>=0)copies.value=before}
 el('local').disabled=!copies.value;
 el('archiveStatus').textContent=d.archiveError?'Chưa sao lưu hoặc thu thập được số liệu. Kiểm tra nhật ký.':'Mỗi 24 giờ và trước khi đổi cấu hình · '+d.archives.length+'/7 bản. Tải bản riêng về máy để dự phòng hỏng thẻ.';
 el('links').textContent='';d.cameras.forEach(function(k){if(!/^(c1c|cam[234])$/.test(k))return;var a=document.createElement('a');a.href='http://'+location.hostname+':8888/'+k+'/';a.target='_blank';a.rel='noopener noreferrer';a.textContent=k.toUpperCase()+' ↗';el('links').appendChild(a)})
}
el('savecfg').onclick=function(){if(confirm('Xác minh và lưu cấu hình mới cho iPad?'))run('configure',{ipad:el('ipad').value.trim(),control:el('control').checked,gateway:el('gw').value,mq:el('mq').value,ids:el('ids').value})};
el('cam').onchange=function(){el('deletecam').disabled=this.value==='c1c';el('source').value=''};
function setCamera(remove){if(confirm((remove?'Gỡ ':'Thay nguồn ')+el('cam').value+' và khởi động lại dịch vụ camera?'))run('camera',{camera:el('cam').value,remove:remove,source:el('source').value.trim()})}
el('savecam').onclick=function(){setCamera(false)};el('deletecam').onclick=function(){setCamera(true)};
el('local').onclick=function(){if(confirm('Thay thế cấu hình iPad, Gateway, MQ và camera bằng bản đã chọn?'))run('local',{name:el('copies').value})};
setInterval(function(){if(password&&ticket&&!busy&&!document.hidden&&Date.now()<expiryAt)run('status',{},true)},15000);
</script></html>"""

def change_password(kind):
    import lan
    if kind=='admin':
        prompt='Mật khẩu Admin mới (8–128 ký tự ASCII): '
    elif kind=='web':
        prompt='Mật khẩu Dashboard và luồng camera (8–96 chữ hoặc số ASCII): '
    else:
        sys.exit('Chọn admin hoặc web.')
    pw=lan.masked_token(prompt)
    try:
        apply_password(kind,pw,lan.masked_token('Nhập lại mật khẩu mới: '))
    except PasswordError as err:
        sys.exit(str(err))
    print('Đã đổi mật khẩu. Đăng nhập lại trên các thiết bị liên quan.')


class PasswordError(ValueError):
    pass

def apply_password(kind,pw,confirmation,online=False):
    if kind not in ('admin','web') or not isinstance(pw,str) or not re.fullmatch('[ -~]{8,128}',pw):
        raise PasswordError('Cần 8–128 ký tự ASCII in được.')
    cfg=obj(ROOT/'nvt.json')
    old=read(AUTH)
    if kind=='web' and not re.fullmatch('[A-Za-z0-9]{8,96}',pw):
        raise PasswordError('Cần 8–96 chữ hoặc số ASCII.')
    if not 8<=len(pw)<=128 or not pw.strip() or pw==cfg['password'] or hmac.compare_digest(key(pw,old[:16]),old[16:]):
        raise PasswordError('Cần mật khẩu mới khác hai mật khẩu đang dùng, từ 8 ký tự.')
    if pw!=confirmation:
        raise PasswordError('Hai lần nhập không khớp.')
    if kind=='admin':
        salt=os.urandom(16)
        changes={AUTH:salt+key(pw,salt)}
        units=['nvt-admin.service']
    else:
        cam=obj(CAM)
        users=[u for u in cam['authInternalUsers'] if u.get('user')=='admin']
        if len(users)!=1 or users[0].get('pass')!=cfg['password']:
            raise PasswordError('Cần kiểm tra cấu hình tài khoản camera trước khi đổi.')
        users[0]['pass']=cfg['password']=pw
        changes={ROOT/'nvt.json':json.dumps(cfg).encode(),CAM:json.dumps(cam).encode()}
        units=['nvt-camera.service','nvt.service','nvt-dashboard.service','nvt-admin.service']
        if Path('/etc/systemd/system/nvt-ipad.service').exists():
            units.append('nvt-ipad.service')
    if online:
        units.remove('nvt-admin.service')
    before={p:read(p) for p in changes}
    try:
        for path,data in changes.items():
            write(path,data)
        if not units:
            return changes[AUTH]
        ctl('restart',*units)
        time.sleep(4)
        for unit in units:
            ctl('is-active','--quiet',unit)
    except BaseException:
        for path,data in before.items():
            write(path,data)
        if units:
            ctl('restart',*units)
        raise

def setup(identifier):
    import install,lan
    install.check(identifier)
    for p in (ROOT/'dashboard.crt',ROOT/'dashboard.key',CAM,ROOT/'nvt.json',LAN,STATE):
        if not p.exists():
            sys.exit('Thiếu '+str(p))
    if not Path('/usr/bin/python3').exists():
        sys.exit('Cần python3')
    if subprocess.call(['/usr/bin/python3','-I','-c','import aiohttp; from cryptography.hazmat.primitives.ciphers.aead import AESGCM'],stderr=subprocess.DEVNULL):
        install.run('apt-get','install','-y','--no-install-recommends','python3-cryptography','python3-aiohttp')
    cfg=obj(ROOT/'nvt.json')
    if not AUTH.exists():
        pw=lan.masked_token('Tạo mật khẩu quản trị riêng (8–128 ký tự): ')
        if not 8<=len(pw)<=128 or not pw.strip() or pw==cfg['password'] or pw!=lan.masked_token('Nhập lại mật khẩu quản trị: '):
            sys.exit('Cần mật khẩu riêng, đủ dài và nhập trùng khớp.')
        salt=os.urandom(16)
        write(AUTH,salt+key(pw,salt))
    if version(read(Path(__file__).with_name('lan.py'))) < (2,3,0):
        sys.exit('Cần Dashboard LAN từ v2.3.0')
    lan.install_lan(identifier)
    install.write(ROOT/'admin.py',Path(__file__).read_bytes(),0o600)
    setup_addons(install)
    install.write(UNIT,SERVICE,0o644)
    ctl('daemon-reload')
    ctl('enable','nvt-admin.service')
    ctl('restart','nvt-admin.service')
    time.sleep(3)
    ctl('is-active','--quiet','nvt-admin.service')
    install.run('openssl','x509','-in',str(ROOT/'dashboard.crt'),'-noout','-fingerprint','-sha256')
    print('https://'+cfg['ip']+':8445/admin')

if __name__=='__main__':
    if os.geteuid():
        sys.exit('Cần sudo')
    if sys.argv[1:]==['serve']:
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(ROOT/'dashboard.crt',ROOT/'dashboard.key')
        cfg=obj(ROOT/'nvt.json')
        if not private(cfg['ip']):
            sys.exit('Cần IP LAN')
        web.run_app(app(cfg['ip'],cfg['password'],read(AUTH)),host=cfg['ip'],port=8445,ssl_context=ctx,access_log=None)
    elif len(sys.argv)==3 and sys.argv[1]=='passwd':
        change_password(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='install':
        setup(str(uuid.UUID(sys.argv[2])))
    else:
        sys.exit('sudo python3 admin.py install UUID')
