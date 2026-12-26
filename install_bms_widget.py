#!/usr/bin/env python3
"""Install a read-only BMS widget into the **installed** NVT dashboard (incl. UI3).
Does not reset user profiles, replace lan.py from GitHub, or change the MQ widget.
"""
import argparse
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time
import urllib.request
import base64

ROOT=Path("/opt/nvt")
SOURCE=Path(__file__).resolve().parent
LAN=ROOT/"lan.py"
ENV=Path("/etc/nvt-bms-monitor/widget.env")
DROP=Path("/etc/systemd/system/nvt.service.d/95-bms-widget.conf")
BACK=Path("/root/nvt-bms-widget-backups")
ASSETS=("bms_widget.py","bms_widget.js","bms_widget.css")
MARKER="# NVT BMS widget integration v1"
CREDENTIAL="[Service]\nLoadCredential=nvt-bms-widget:/etc/nvt-bms-monitor/widget.env\n"

def require(condition,message):
    if not condition:raise RuntimeError(message)

def once(s,old,new):
    require(s.count(old)==1,"Phiên bản Dashboard không khớp tại: "+old[:58])
    return s.replace(old,new,1)

def patch_lan(raw):
    s=raw.decode("utf-8")
    if MARKER in s:
        require("bms_widget.decorate" in s and "bmsbridge.snapshot()" in s,"Patch BMS không hoàn chỉnh")
        return raw
    s=once(s,"import mq_house","import mq_house\nimport bms_widget\n"+MARKER)
    s=once(s,"return tab_page(html)","return bms_widget.decorate(tab_page(html))")
    # Both the original 24×16 and later UI3 check_grid functions use a kind tuple.
    # Refuse incompatible variants rather than replacing the installed program.
    start=s.index("def check_grid(");end=s.index("\ndef ",start+1)
    block=s[start:end]
    pattern=r"t\[['\"]kind['\"]\]\s+not\s+in\s*\("
    m=[match for match in re.finditer(pattern,block) if "pv" in block[match.end():block.index(")",match.end())] and "clock" in block[match.end():block.index(")",match.end())]]
    require(len(m)==1,"Không nhận diện được bộ kiểm tra widget UI3")
    pos=m[0].end();block=block[:pos]+"'bms',"+block[pos:]
    s=s[:start]+block+s[end:]
    # Account route allows read-only members; exact current auth checks are retained.
    s=once(s,"elif path not in mq_house.IMAGES and path not in (","elif path not in mq_house.IMAGES and path not in ('/api/bms',")
    s=once(s,"    solar=Solar()","    solar=Solar()\n    bmsbridge=bms_widget.Bridge()")
    start=s.index("def application(")
    before=s[:start];block=s[start:]
    hook="""        if path=='/api/bms':
            if req.method!='GET' or req.headers.get('X-MQ')!='1':
                raise web.HTTPForbidden()
            if not member:
                if req.headers.get('Host')!=origin[7:] or req.headers.get('Origin',origin)!=origin:
                    raise web.HTTPForbidden()
                if access(session(),req.remote) is None:
                    raise web.HTTPForbidden()
            return web.json_response(await bmsbridge.snapshot(),headers=common)
"""
    # Insert only after the original authentication guard. Never expose this
    # route via the generic WSGI or unauthenticated public handler.
    anchor="        if path=='/admin' and req.method=='GET':"
    require(block.index('hmac.compare_digest(auth.encode(),nvt.token)')<block.index(anchor),"Không tìm được kiểm tra xác thực")
    block=once(block,anchor,hook+anchor)
    s=before+block
    compile(s,str(LAN),"exec")
    return s.encode("utf-8")

def safe_file(p,optional=False):
    if optional and not os.path.lexists(p):return
    require(p.is_file() and not p.is_symlink() and p.resolve()==p,"Tệp không hợp lệ: "+str(p))
    st=p.stat()
    require(st.st_uid==0 and not st.st_mode&0o022,"Quyền tệp không an toàn: "+str(p))

def put(p,data,mode):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".bms-widget-",dir=p.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),mode);f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def ctl(*args,check=True):return subprocess.run(["systemctl",*args],check=check,timeout=90)
def active(unit):return ctl("is-active","--quiet",unit,check=False).returncode==0
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return p.read_bytes() if p.exists() else None
def restore(old):
    for p,(data,mode) in old.items():
        if data is None:p.unlink(missing_ok=True)
        else:put(p,data,mode)
    ctl("daemon-reload");ctl("restart","nvt.service")

def probe_bms(token):
    from urllib.error import URLError
    request=urllib.request.Request("http://127.0.0.1:8765/api/widget/solar",headers={"Authorization":"Bearer "+token})
    # Explicitly bypass proxy settings, no redirection or external upstreams.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**kw):return None
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(request,timeout=3) as r:
            data=json.loads(r.read(65537))
        return data.get("schema_version")==1 and "nominal_kwh_estimate" in data
    except (URLError,OSError,ValueError,TypeError):return False

def preflight(patched,assets):
    # Verify the installed dashboard generates the widget BEFORE touching
    # production files; use installed dependencies, not a different repo build.
    with tempfile.TemporaryDirectory(prefix="nvt-bms-check-") as d:
        stage=Path(d)
        (stage/"lan.py").write_bytes(patched)
        for n,b in assets.items():(stage/n).write_bytes(b)
        script="""import sys
from pathlib import Path
sys.path[:0]=[sys.argv[1],'/opt/nvt']
import lan, inspect
tile=dict(kind='bms',x=0,y=0,w=8,h=5,ref='',text='',color='#193b54',font=16,alpha=100,radius=18)
lan.check_grid([tile])
if len(inspect.signature(lan.check_grid).parameters)>1:lan.check_grid([tile],True)
h=lan.page(Path('/opt/nvt/dashboard.html').read_text())
assert '/*nvt-bms-widget-1*/' in h and "bms:'BMS · Pin lưu trữ'" in h
if hasattr(lan,'nvt3_html'):
    h=lan.nvt3_html(h)
    assert '/*nvt-bms-widget-1*/' in h and "bms:'BMS · Pin lưu trữ'" in h
print('OK: tạo HTML Dashboard từ bản đang cài')
"""
        subprocess.run([sys.executable,"-I","-c",script,d],check=True,timeout=35)

def health():
    cfg=json.loads((ROOT/"nvt.json").read_text())
    auth="Basic "+base64.b64encode(("admin:"+cfg["password"]).encode()).decode()
    for _ in range(18):
        try:
            if not active("nvt.service"):raise RuntimeError("nvt chưa sẵn sàng")
            c=http.client.HTTPConnection(cfg["ip"],8080,timeout=4)
            try:
                c.request("GET","/dashboard",headers={"Authorization":auth})
                r=c.getresponse()
                if r.status!=200 or b"/*nvt-bms-widget-1*/" not in r.read(2*1024*1024):raise RuntimeError("Dashboard không có widget")
            finally:c.close()
            c=http.client.HTTPConnection(cfg["ip"],8080,timeout=4)
            try:
                c.request("GET","/api/bms",headers={"X-MQ":"1"})
                require(c.getresponse().status in (401,403),"API BMS thiếu xác thực")
            finally:c.close()
            return
        except (OSError,RuntimeError,http.client.HTTPException):time.sleep(1)
    raise RuntimeError("Dashboard kiểm tra thất bại")

def install(check_only=False):
    sys.path.insert(0,str(SOURCE))
    import bms_widget
    safe_file(LAN);safe_file(ROOT/"dashboard.html");safe_file(ENV,True);safe_file(DROP,True)
    for name in ASSETS:safe_file(ROOT/name,True)
    patched=patch_lan(LAN.read_bytes());assets={n:(SOURCE/n).read_bytes() for n in ASSETS}
    preflight(patched,assets)
    require(active("nvt.service"),"Dịch vụ NVT chưa chạy")
    require(active("nvt-bms-monitor.service"),"Hãy cập nhật/cài BMS Monitor trước")
    if check_only:print("Tương thích Dashboard. Chưa thay đổi tệp hoặc dịch vụ.");return
    if ENV.exists():
        require(stat.S_IMODE(ENV.stat().st_mode)&0o077==0,"Tệp token phải riêng tư (0600)")
        token=bms_widget.token_from(ENV.read_text())
    else:
        token=secrets.token_urlsafe(32)
        put(ENV,("NVT_BMS_WIDGET_TOKEN="+token+"\n").encode(),0o600)
    if not probe_bms(token):
        ctl("restart","nvt-bms-monitor.service")
        for _ in range(12):
            if probe_bms(token):break
            time.sleep(1)
        else:raise RuntimeError("Cần BMS Monitor TX3 0.5.7 trở lên; API chưa sẵn sàng")
    changes={LAN:patched,DROP:CREDENTIAL.encode()}
    changes.update({ROOT/n:b for n,b in assets.items()})
    if all(read(p)==data for p,data in changes.items()):
        print("Widget đã cài. Tải lại Dashboard.");return
    old={p:(read(p),stat.S_IMODE(p.stat().st_mode) if p.exists() else 0o644) for p in changes}
    BACK.mkdir(mode=0o700,parents=True,exist_ok=True)
    folder=BACK/str(time.time_ns());folder.mkdir(mode=0o700)
    manifest=[]
    for i,(p,(data,mode)) in enumerate(old.items()):
        if data is not None:put(folder/str(i),data,0o600)
        manifest.append({"path":str(p),"old":str(i) if data is not None else None,"mode":mode,"after":sha(changes[p])})
    put(folder/"manifest.json",json.dumps(manifest).encode(),0o600)
    try:
        for p,data in changes.items():put(p,data,old[p][1])
        ctl("daemon-reload");ctl("restart","nvt.service");health()
    except BaseException:
        print("Lỗi cập nhật; khôi phục tệp trước đó.",file=sys.stderr)
        restore(old)
        raise
    print("NVT BMS WIDGET OK. Dashboard → Chỉnh trang hiện tại → + Widget → BMS · Pin lưu trữ")
    print("Bố cục, tài khoản, MQ Solar và lịch sử giữ nguyên.")

def rollback():
    allowed={str(LAN),str(DROP),*(str(ROOT/n) for n in ASSETS)}
    for folder in sorted(BACK.iterdir(),reverse=True) if BACK.exists() else []:
        path=folder/"manifest.json"
        if not path.is_file():continue
        rows=json.loads(path.read_text())
        if {x["path"] for x in rows}!=allowed:continue
        if not all(Path(x["path"]).is_file() and sha(Path(x["path"]).read_bytes())==x["after"] for x in rows):continue
        old={Path(x["path"]):((folder/x["old"]).read_bytes() if x["old"] is not None else None,x["mode"]) for x in rows}
        restore(old)
        print("Đã hoàn tác widget; token BMS vẫn giữ nguyên.")
        return
    raise RuntimeError("Không có bản sao khớp; không ghi đè thay đổi khác.")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true");parser.add_argument("--rollback",action="store_true")
    a=parser.parse_args();require(os.geteuid()==0,"Chạy bằng sudo")
    require(not (a.check and a.rollback),"Chọn một chế độ")
    # Share the lock used by the other in-place NVT UI3 installers.
    with open("/root/.nvt-cloud.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if a.rollback:rollback()
        else:install(a.check)

if __name__=="__main__":
    try:main()
    except (RuntimeError,ValueError,OSError,subprocess.SubprocessError) as e:sys.exit(str(e))
