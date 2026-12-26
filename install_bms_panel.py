"""Integrate NVT BMS Monitor with authenticated Dashboard UI3."""
import fcntl,http.client,json,os,runpy,stat,subprocess,sys,tempfile,time
from pathlib import Path
HERE=Path(__file__).resolve().parent
lib=runpy.run_path(str(HERE/'dashboard_views.py'))
ROOT,put,ensure,probe=(lib[k] for k in ('ROOT','put','ensure','probe'))
BACK=Path('/root/nvt-bms-panel33')
FILES=('bms_panel.py','bms_panel.html','lan.py','admin.py')
ROUTES="""        if (path=='/' and 'bms' in req.query) or (path=='/api/bms' and 'monitor' in req.query) or path.startswith('/bms-control/'):
            if studio or not member22(token,database22(),host):raise web.HTTPForbidden()
            response=await bms_panel.dispatch(req,u,token,SESSION.parent,write_profile22)
            fresh=member22(token,database22(),host)
            if not fresh or not bms_panel.allowed(fresh):raise web.HTTPForbidden()
            return response
"""
ADD="""    if modern and not u.get('studio') and bms_panel.allowed(u):
        result=bms_panel.decorate(result,view)
"""
def build(name,raw):
    s=raw.decode()
    def sub(a,b):
        nonlocal s
        ensure(s.count(a)==1,'Không khớp '+name+' '+a[:48])
        s=s.replace(a,b)
    if name=='lan.py':
        ensure('bms_widget.decorate' in s and 'openNavUI3' in s,'Cài widget BMS trước')
        sub('import bms_widget\n','import bms_widget\nimport bms_panel\n')
        k="        if path=='/me' and not post:"
        sub(k,ROUTES+k)
        k="    return result\n\ndef application(nvt"
        sub(k,ADD+k)
    else:
        sub("rows.append(dict(name=username,kiosk=", "rows.append(dict(name=username,bms33=user.get('bms33',username=='nvthiem'),kiosk=")
        k="        if op=='delete':\n            del users[name]"
        sub(k,"""        if op=='bms33':
            if type(d.get('enable'))!=bool or name not in users:raise ValueError
            users[name]['bms33']=d['enable']
        elif op=='delete':
            del users[name]""")
        k="add115(row,'button','Đăng xuất mọi máy'"
        sub(k,"""add115(row,'button',u.bms33?'Chi tiết BMS · Đang bật':'Chi tiết BMS · Đang tắt',function(){if(confirm((u.bms33?'Thu hồi':'Cấp')+' quyền xem chi tiết và lịch sử BMS cho '+u.name+'?'))run('account',{op:'bms33',name:u.name,enable:!u.bms33})});
  """+k)
    compile(s,name,'exec')
    return s.encode()
def prepare(lan,admin):
    if b"record['name']=='@admin'" not in lan:
        ensure(b'adminHome29' not in admin,'Admin Home cài chưa đủ')
        home=runpy.run_path(str(HERE/'admin_home.py'))
        def patch_one(data,key,val):
            ensure(data.count(key)==1,'Cần cập nhật Admin Home')
            return data.replace(key,val)
        k=b"        u=db['users'][record['name']]"
        lan=patch_one(lan,k,home['member'].encode()+k)
        k=b"                if action=='studio':"
        admin=patch_one(admin,k,home['route'].encode()+k)
        admin=patch_one(admin,b"path.name.startswith('studio-')",b"path.name.startswith(('studio-','login-'))")
        admin=patch_one(admin,b"function leave(){if(busy)return;logout();location.replace(home)}",b"function leave(){if(password&&!busy)run('adminHome29',{})}")
        k=b"if(action==='studio'){"
        admin=patch_one(admin,k,b"if(action==='adminHome29'&&d.ok){logout();location.replace('https://'+location.hostname+':8446/');return}"+k)
    ensure(b'adminHome29' in admin,'Thiếu phiên Dashboard admin')
    return {'lan.py':build('lan.py',lan),'admin.py':build('admin.py',admin),
            **{name:(HERE/name).read_bytes() for name in FILES[:2]}}
def live():
    token=runpy.run_path(str(ROOT/'bms_widget.py'))['token_from'](Path('/etc/nvt-bms-monitor/widget.env').read_text())
    c=http.client.HTTPConnection('127.0.0.1',8765,timeout=6)
    try:
        c.request('GET','/api/widget/solar?monitor=live',headers={'Authorization':'Bearer '+token})
        r=c.getresponse()
        ensure(r.status==200 and 'history_packs' in json.loads(r.read()),'Hãy cập nhật NVT-BMS-Monitor và cài widget trước.')
    finally:c.close()
def restart(ip,on):
    subprocess.run(['systemctl','restart','nvt.service','nvt-admin.service'],timeout=120,check=True)
    for _ in range(24):
        time.sleep(1)
        try:
            status,html=probe(ip,8445,'/admin')
            if status==200 and (b'bms33' in html)==on and probe(ip,8446,'/me')[0]==401 and probe(ip,8446,'/api/bms?monitor=live')[0]==401 and probe(ip,8446,'/bms-control/api/session')[0]==401:return
        except (OSError,http.client.HTTPException):pass
    raise RuntimeError('Kiểm tra dịch vụ NVT thất bại')
def main():
    ensure(os.geteuid()==0,'Use sudo')
    mode=sys.argv[1] if len(sys.argv)==2 else ''
    ensure(mode in ('check','install','rollback'),'check | install | rollback')
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    lock=open('/root/.nvt-cloud.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX)
    perms={}
    for name in FILES:
        p=ROOT/name
        ensure(p.resolve()==p and (not p.exists() or p.is_file() and p.stat().st_uid==0 and not p.stat().st_mode&0o022),'Kiểm tra '+str(p))
        perms[name]=stat.S_IMODE(p.stat().st_mode) if p.exists() else 0o644
    before={k:(ROOT/k).read_bytes() if (ROOT/k).exists() else None for k in FILES}
    undo=mode=='rollback'
    if undo:
        ensure(BACK.is_dir() and all(before[k]==(BACK/(k+'.new')).read_bytes() for k in FILES),'Tệp đã thay đổi hoặc thiếu bản sao. Dừng để tránh ghi đè.')
        after={k:(BACK/k).read_bytes() if k in FILES[2:] else None for k in FILES}
    else:
        ensure(not BACK.exists() and all(before[k] is None for k in FILES[:2]),'Đã cài hoặc có bản sao. Không ghi đè.')
        live()
        after=prepare(before['lan.py'],before['admin.py'])
        with tempfile.TemporaryDirectory() as folder:
            for k,v in after.items():(Path(folder)/k).write_bytes(v)
            subprocess.run([sys.executable,'-I','-c',"""import sys
sys.path[:0]=[sys.argv[1],'/opt/nvt']
from pathlib import Path
import lan,bms_panel
h=lan.page(Path('/opt/nvt/dashboard.html').read_text())
assert 'nvt-bms-widget' in h
assert 'bms=1' in bms_panel.decorate('<button id="navHome3">','phone')
""",folder],check=True,timeout=35)
        if mode=='check':return print('NVT BMS panel compatible')
    if input('Restart nvt and nvt-admin? YES: ').strip()!='YES':return
    if not undo:
        with tempfile.TemporaryDirectory(dir=BACK.parent) as d:
            for k,v in before.items():
                if v is not None:put(Path(d)/k,v)
                put(Path(d)/(k+'.new'),after[k])
            Path(d).rename(BACK)
    def apply(data):
        for name,v in data.items():
            if v is None:(ROOT/name).unlink(missing_ok=True)
            else:put(ROOT/name,v,perms[name])
    try:
        apply(after)
        restart(ip,not undo)
    except BaseException:
        apply(before)
        restart(ip,undo)
        if not undo:BACK.rename(BACK.with_name(BACK.name+'-failed-'+str(time.time_ns())))
        raise
    if undo:BACK.rename(BACK.with_name(BACK.name+'-old-'+str(time.time_ns())))
    print('Restored' if undo else 'NVT BMS Dashboard OK')
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError) as e:sys.exit(str(e))
