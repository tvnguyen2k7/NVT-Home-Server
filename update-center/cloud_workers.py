"""Cloudflare Worker release adapter. Only the existing, explicitly mapped Worker
is touched; no routes, tunnels, Access policies, storage or account settings.
Credentials never enter HTTP UI, source tree, command arguments or log messages.
"""
import base64
import hashlib
import http.client
import json
import re
import ssl
import time
from urllib.parse import urlsplit

WORKERS = {
    'hub': ('hub_worker.mjs','hub',{'HUB':'vpc_service'}),
    'home': ('nvt_worker.js', 'dashboard', {'NVT':'vpc_service'}),
    'bms': ('bms_app_worker.js', 'bms', {'APP':'vpc_service','EDGE':'secret_text'}),
    'remote': ('nvt_admin_worker.mjs', 'admin', {'ADMIN_VPC':'vpc_service','ADMIN_EDGE_KEY':'secret_text'}),
}
UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
ACCOUNT = re.compile(r'[0-9a-f]{32}')
HOST = re.compile(r'([a-z0-9][a-z0-9-]{0,62})\.[a-z0-9][a-z0-9-]{0,62}\.workers\.dev')
TOKEN = re.compile(r'[A-Za-z0-9_-]{20,200}')
MODULE_NAME = re.compile(r'[A-Za-z0-9_.-]{1,128}\.(?:js|mjs)')
ALLOWED_BINDINGS = {'vpc_service','secret_text','plain_text','json'}
SETTINGS = ('compatibility_date','compatibility_flags','limits','placement','usage_model','cache_options')
MAX_CODE = 1024*1024
MAX_JSON = 4*1024*1024

class CloudError(RuntimeError): pass
def need(value,message):
    if not value:raise CloudError(message)

def sha(raw):return hashlib.sha256(raw).hexdigest()
def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def version_id(value):
    need(isinstance(value,str) and UUID.fullmatch(value),'Cloudflare không trả về version/deployment ID hợp lệ')
    return value

def worker_host(url):
    u=urlsplit(url)
    need(u.scheme=='https' and HOST.fullmatch(u.hostname or '') and not u.username and not u.password
         and u.port in (None,443) and not u.query and not u.fragment,'Cần URL HTTPS workers.dev đã cấu hình trong NVT Hub')
    return u.hostname

def config_from_hub(account,token,urls):
    need(isinstance(account,str) and ACCOUNT.fullmatch(account),'Account ID Cloudflare phải gồm 32 ký tự hex')
    need(isinstance(token,str) and TOKEN.fullmatch(token),'API token Cloudflare không hợp lệ')
    targets={}
    for key,(_,name,_) in WORKERS.items():
        if key=='hub':continue
        if urls.get(name):targets[key]=worker_host(urls[name])
    need(targets,'NVT Hub chưa có URL Cloudflare')
    need(len(set(targets.values()))==len(targets),'Không được ghép hai thành phần vào cùng một Worker')
    return {'schema':1,'account':account,'token':token,'targets':targets}

def valid_config(obj):
    need(isinstance(obj,dict) and set(obj)=={'schema','account','token','targets'} and obj['schema']==1,
         'Cấu hình Cloudflare không hợp lệ')
    need(isinstance(obj['account'],str) and ACCOUNT.fullmatch(obj['account']) and isinstance(obj['token'],str) and TOKEN.fullmatch(obj['token']),
         'Account ID hoặc token Cloudflare không hợp lệ')
    t=obj['targets']
    need(isinstance(t,dict) and t and set(t)<=set(WORKERS) and all(isinstance(h,str) and HOST.fullmatch(h) for h in t.values())
         and len(set(t.values()))==len(t),'Ánh xạ Worker không hợp lệ')
    return obj

def read_source(key,src):
    path=src/WORKERS[key][0]
    need(path.is_file() and not path.is_symlink(),'Release thiếu file Worker tương ứng')
    raw=path.read_bytes()
    need(0<len(raw)<=MAX_CODE and b'export default' in raw,'Worker phải là một module ES độc lập')
    try:raw.decode('utf-8')
    except UnicodeError:raise CloudError('Mã Worker không phải UTF-8') from None
    return raw

def deployment(result):
    need(isinstance(result,dict) and isinstance(result.get('deployments'),list) and result['deployments'],'Không đọc được deployment Cloudflare đang phục vụ')
    d=result['deployments'][0]
    versions=d.get('versions') if isinstance(d,dict) else None
    need(isinstance(versions,list) and len(versions)==1 and versions[0].get('percentage')==100,'Worker đang chia traffic; dừng để tránh ghi đè deployment')
    return {'deployment':version_id(d.get('id')),'version':version_id(versions[0].get('version_id'))}

def inspect_version(key,v):
    need(isinstance(v,dict),'Không đọc được cấu hình version Cloudflare')
    # This adapter deliberately supports only the existing three single-module
    # proxy Workers, not Workers with assets or storage migrations.
    for field in ('assets','migrations','migration_tag','containers','package_dependencies','main_script_base64'):
        need(not v.get(field),'Worker chứa tài nguyên ngoài phạm vi hỗ trợ; cập nhật thủ công để bảo toàn cấu hình')
    exports=v.get('exports') or {}
    need(isinstance(exports,dict) and all(n=='default' and isinstance(e,dict) and e.get('type')=='worker' for n,e in exports.items()),
         'Worker có export/DO khác ngoài phạm vi hỗ trợ')
    modules=v.get('modules')
    main=v.get('main_module')
    need(isinstance(main,str) and MODULE_NAME.fullmatch(main) and isinstance(modules,list) and len(modules)==1,
         'Worker không phải một module JS độc lập; dừng cập nhật')
    mod=modules[0]
    need(isinstance(mod,dict) and mod.get('name')==main and mod.get('content_type')=='application/javascript+module'
         and isinstance(mod.get('content_base64'),str),'Cloudflare không trả mã module để kiểm tra')
    try:raw=base64.b64decode(mod['content_base64'],validate=True)
    except (ValueError,TypeError):raise CloudError('Mã module Cloudflare không hợp lệ') from None
    need(0<len(raw)<=MAX_CODE,'Kích thước module Cloudflare không hợp lệ')
    bindings=v.get('bindings')
    need(isinstance(bindings,list) and len(bindings)<=64,'Không đọc được binding hiện hữu')
    saved={}
    for b in bindings:
        need(isinstance(b,dict) and isinstance(b.get('name'),str) and re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$]{0,127}',b['name'])
             and b.get('type') in ALLOWED_BINDINGS and b['name'] not in saved,'Có binding không hỗ trợ hoặc trùng tên; không thay đổi Worker')
        # Secret values are never copied; Cloudflare inherits them server-side.
        saved[b['name']]={'name':b['name'],'type':b['type']} if b['type']=='secret_text' else dict(b)
        if b['type']=='vpc_service':need(isinstance(b.get('service_id'),str) and b['service_id'],'Binding VPC thiếu định danh')
    for name,kind in WORKERS[key][2].items():
        need(name in saved and saved[name]['type']==kind,'Worker thiếu binding bắt buộc; kiểm tra cấu hình Cloudflare')
    need(isinstance(v.get('compatibility_date'),str) and re.match(r'^\d{4}-\d{2}-\d{2}',v['compatibility_date']),
         'Thiếu compatibility date của Worker')
    opts={f:v[f] for f in SETTINGS if f in v and v[f] is not None}
    # The API may return omitted/default empty flags identically across versions.
    opts.setdefault('compatibility_flags',[])
    need(isinstance(opts['compatibility_flags'],list),'Compatibility flags không hợp lệ')
    if exports:
        # Only preserve the export's writable cache configuration, if present.
        default=exports.get('default',{})
        if default.get('cache') is not None:opts['exports']={'default':{'type':'worker','cache':default['cache']}}
    signature=sha(canonical({'bindings':saved,'settings':opts,'main':main}))
    return {'version':version_id(v.get('id')),'sha256':sha(raw),'config':signature,'main':main,
            'bindings':list(saved),'settings':opts}

class Cloud:
    def __init__(self,cfg,key):
        cfg=valid_config(cfg);need(key in cfg['targets'],'Worker chưa được cấu hình')
        self.key=key;self.host=cfg['targets'][key];self.account=cfg['account'];self.token=cfg['token']
        self.name=HOST.fullmatch(self.host).group(1)
        self.mapping=sha(canonical({'account':self.account,'host':self.host}))
        self.api='/client/v4/accounts/'+self.account+'/workers/'
        self.versions=self.api+'workers/'+self.name+'/versions'
        self.deployments=self.api+'scripts/'+self.name+'/deployments'

    def request(self,method,path,data=None):
        # Only the constant Cloudflare API origin receives the bearer token.
        # Do not follow redirects; never display response bodies (may contain private metadata).
        c=http.client.HTTPSConnection('api.cloudflare.com',443,timeout=20,context=ssl.create_default_context())
        try:
            headers={'Authorization':'Bearer '+self.token,'Accept':'application/json'}
            body=None
            if data is not None:headers['Content-Type']='application/json';body=canonical(data)
            c.request(method,path,body=body,headers=headers);r=c.getresponse();raw=r.read(MAX_JSON+1)
            need(200<=r.status<300,'Cloudflare API lỗi HTTP '+str(r.status)+'; kiểm tra quyền/token')
            need(len(raw)<=MAX_JSON,'Phản hồi Cloudflare quá lớn')
            obj=json.loads(raw)
            need(isinstance(obj,dict) and obj.get('success') is True and 'result' in obj,'Cloudflare không xác nhận thành công')
            return obj['result']
        except CloudError:raise
        except (OSError,ValueError,http.client.HTTPException):raise CloudError('Không liên lạc được Cloudflare API hoặc phản hồi không hợp lệ') from None
        finally:c.close()

    def current(self):return deployment(self.request('GET',self.deployments))
    def version(self,vid):
        v=inspect_version(self.key,self.request('GET',self.versions+'/'+version_id(vid)+'?include=modules'))
        need(v['version']==vid,'Cloudflare trả về sai version')
        return v
    def inspect(self):
        active=self.current();v=self.version(active['version'])
        need(self.current()==active,'Deployment Cloudflare vừa thay đổi; kiểm tra lại')
        return ({**active,'sha256':v['sha256'],'config':v['config'],'mapping':self.mapping},v)
    def plan(self,raw):
        old,_=self.inspect()
        return {'mode':'managed','before':old,'desired':sha(raw),'needs':old['sha256']!=sha(raw)}
    def verify(self,expected):
        found,v=self.inspect();need(found==expected,'Worker hoặc cấu hình Cloudflare đã thay đổi; kiểm tra lại')
        return v
    def prepare(self,plan,raw,release):
        need(plan['desired']==sha(raw),'Mã Worker khác với release đã kiểm tra')
        old=plan['before'];v=self.verify(old)
        if not plan['needs']:return old['version']
        # Pin inheritance to the LIVE version, not the latest uploaded draft.
        # Explicit deploy=false ensures upload does not change production.
        payload={**v['settings'],'main_module':v['main'],
            'modules':[{'name':v['main'],'content_type':'application/javascript+module','content_base64':base64.b64encode(raw).decode()}],
            'bindings':[{'name':name,'type':'inherit','version_id':old['version']} for name in v['bindings']],
            'annotations':{'workers/tag':'nvt-'+self.key+'-'+release['version']+'-'+release['commit'][:12],
                           'workers/message':'NVT Update Center: paired release '+release['version']}}
        uploaded=self.request('POST',self.versions+'?deploy=false',payload)
        need(isinstance(uploaded,dict),'Cloudflare không xác nhận version mới')
        new=version_id(uploaded.get('id'))
        need(new!=old['version'],'Cloudflare không tạo version riêng')
        vv=self.version(new)
        need(vv['sha256']==plan['desired'] and vv['config']==old['config'],'Version Worker mới không giữ nguyên mã/binding/cấu hình; chưa triển khai')
        self.verify(old)
        return new

    def deploy(self,expected,new_version,expected_sha,expected_config):
        self.verify(expected)
        target=self.version(new_version)
        need(target['sha256']==expected_sha and target['config']==expected_config,'Version đích không đúng mã/cấu hình')
        result=self.request('POST',self.deployments,{'strategy':'percentage','versions':[{'version_id':new_version,'percentage':100}]})
        need(isinstance(result,dict),'Cloudflare không xác nhận deployment')
        did=version_id(result.get('id'))
        # Confirm actual traffic rather than treating API submission as success.
        wanted={'deployment':did,'version':new_version}
        for _ in range(8):
            active=self.current()
            if active==wanted:
                observed,v=self.inspect()
                need(observed['deployment']==did and observed['version']==new_version and observed['sha256']==expected_sha
                     and observed['config']==expected_config,'Deployment chưa khớp Worker đã xác minh')
                return observed
            need(active=={'deployment':expected['deployment'],'version':expected['version']},'Cloudflare có deployment khác; không ghi đè')
            time.sleep(2)
        raise CloudError('Chưa xác nhận Cloudflare chuyển 100% traffic')

    def recover(self,old,attempted,other_version,other_sha):
        # On a lost POST response, only undo our known target; never overwrite
        # an unrelated concurrent deployment.
        current,_=self.inspect()
        if current['version']==old['version'] and current['config']==old['config'] and current['sha256']==old['sha256']:
            return current
        need(attempted and current['version']==other_version and current['sha256']==other_sha and current['config']==old['config']
             and current['mapping']==old['mapping'],'Cloudflare thay đổi ngoài tác vụ; cần xử lý thủ công')
        return self.deploy(current,old['version'],old['sha256'],old['config'])

    def probe(self):
        # No access JWTs, gate secrets, cookies, or control commands.
        # Home Access challenge is not a test of the logged-in Dashboard.
        path={'home':'/','remote':'/','bms':'/web/api/session'}[self.key]
        for _ in range(6):
            c=http.client.HTTPSConnection(self.host,443,timeout=8,context=ssl.create_default_context())
            try:
                c.request('GET',path,headers={'Accept':'application/json' if self.key=='bms' else 'text/html','Cache-Control':'no-cache'})
                response=c.getresponse();body=response.read(131073);status=response.status
                if self.key=='home':
                    loc=urlsplit(response.getheader('Location',''))
                    if status in (302,303,307,308) and loc.scheme=='https' and (loc.hostname or '').endswith('.cloudflareaccess.com'):return
                    if status in (401,403):return
                elif self.key=='remote' and status==200 and b'password' in body.lower() and b'login' in body.lower():return
                elif self.key=='bms' and status==200 and len(body)<=131072:
                    data=json.loads(body)
                    if isinstance(data,dict) and data.get('authenticated') is False:return
            except (OSError,ValueError,http.client.HTTPException):pass
            finally:c.close()
            time.sleep(2)
        raise CloudError('Worker chưa qua kiểm tra HTTPS chưa đăng nhập; không xác nhận triển khai')
