"""Add Dashboard account chooser and admin-only layout copy to installed UI3.
Run: sudo python3 -I admin_dashboard_options.py [--check|--rollback] [--yes]
"""
import argparse
import ast
import fcntl
import io
import json
import os
import runpy
import stat
import subprocess
import sys
import time
import tokenize
import warnings
from pathlib import Path

lib = runpy.run_path(str(Path(__file__).with_name('dashboard_views.py')))
ROOT, put, ensure, probe = (lib[k] for k in ('ROOT','put','ensure','probe'))
BACK = Path('/root/nvt-admin-dashboard30')
OLD_LEAVE = "function leave(){if(password&&!busy)run('adminHome29',{})}"
OLD_NEXT = "if(action==='adminHome29'&&d.ok){logout();location.replace('https://'+location.hostname+':8446/');return}"
CHOOSER = """function leave(){
 if(!password||busy||document.getElementById('adminChoice30'))return;
 var overlay=document.createElement('div');overlay.id='adminChoice30';
 overlay.style.cssText='position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,.68);display:flex;align-items:center;justify-content:center;padding:20px';
 var box=document.createElement('div');box.setAttribute('role','dialog');box.setAttribute('aria-modal','true');box.setAttribute('aria-label','Về Dashboard');
 box.style.cssText='box-sizing:border-box;width:100%;max-width:380px;background:#142333;color:#edf6ff;border:1px solid #38536c;border-radius:16px;padding:22px;box-shadow:0 12px 50px rgba(0,0,0,.45)';
 overlay.appendChild(box);document.body.appendChild(overlay);
 var h=document.createElement('h2');h.textContent='Về Dashboard';box.appendChild(h);
 var p=document.createElement('p');p.textContent='Chọn tài khoản muốn sử dụng.';box.appendChild(p);
 function choice(label,action,primary){var b=document.createElement('button');b.type='button';b.textContent=label;b.style.cssText='display:block;width:100%;margin-top:10px;padding:13px;border-radius:9px;border:1px solid #42647b;background:'+(primary?'#237c74':'#22394c')+';color:#fff;font-weight:600;cursor:pointer';b.onclick=function(){overlay.remove();if(action)run(action,{})};box.appendChild(b);return b}
 choice('Tiếp tục Dashboard admin','adminHome29',true).focus();
 choice('Đăng nhập tài khoản khác','adminOther30',false);
 choice('Hủy',null,false);
 overlay.onclick=function(e){if(e.target===overlay)overlay.remove()};overlay.onkeydown=function(e){if(e.key==='Escape')overlay.remove()};
}"""
# In the existing admin password-protected POST handler. Scope logout to this
# browser's existing dashboard session, never another user's devices.
OTHER = """                if action=='adminOther30':
                    previous=req.cookies.get('__Host-nvt22','')
                    if isinstance(previous,str) and len(previous)==43 and all(c.isalnum() or c in '-_' for c in previous):
                        (STATE/('login-'+hashlib.sha256(previous.encode()).hexdigest()+'.json')).unlink(missing_ok=True)
                    response=reply(ok=True)
                    response.set_cookie('__Host-nvt22','',max_age=0,path='/',secure=True,httponly=True,samesite='Strict')
                    return response
"""
# No external dependencies; reuse installed UI3 profile/validation primitives.
ROUTE = """        if path in ('/admin-layout-sources30','/admin-layout-copy30'):
            if u.get('name')!='@admin' or u.get('uid')!='0'*32 or u.get('studio') or req.headers.get('X-Account')!=u['uid']:
                raise web.HTTPForbidden()
            view=req.query.get('view','')
            if view not in VIEWS22:
                raise web.HTTPBadRequest()
            def read30(owner):
                legacy=profile22(owner,view)
                modern=nvt3_record(legacy)
                data=json.loads(modern.read_text()) if modern.exists() else nvt3_seed(json.loads(legacy.read_text())) if legacy.exists() else {}
                return modern,data
            def source30(owner):
                if owner.get('uid')==u['uid']:
                    return None
                try:
                    _,data=read30(owner)
                    layout=data.get('layout')
                    if layout is None:return None
                    check_tabs(layout,True)
                    return layout
                except (OSError,ValueError,TypeError,KeyError,web.HTTPException,RecursionError):
                    return None
            if path=='/admin-layout-sources30' and not post:
                _,target_data=read30(u)
                choices=[name for name,owner in sorted(db['users'].items()) if source30(owner) is not None]
                return result(sources=choices,rev=target_data.get('rev',0))
            if path!='/admin-layout-copy30' or not post or req.content_type!='application/json' or (req.content_length or 0)>2048:
                raise web.HTTPBadRequest()
            try:
                raw=await req.read()
                if len(raw)>2048:raise ValueError
                payload=json.loads(raw)
                if not isinstance(payload,dict) or set(payload)!={'source','rev'} or not isinstance(payload['source'],str):raise ValueError
            except (ValueError,TypeError,RecursionError):
                raise web.HTTPBadRequest()
            fresh_db=database22()
            fresh=member22(token,fresh_db,host)
            if not fresh or fresh.get('name')!='@admin' or fresh.get('uid')!=u['uid']:
                raise web.HTTPUnauthorized()
            owner=fresh_db['users'].get(payload['source'])
            layout=source30(owner) if owner else None
            if layout is None:raise web.HTTPNotFound()
            target,prev=read30(fresh)
            if prev.get('rev',0)!=payload['rev']:
                raise web.HTTPConflict()
            # Preserve the destination settings and copy only the validated layout.
            data=dict(prev,layout=layout,rev=secrets.token_hex(12))
            write_profile22(target.with_name('prev-'+target.name+'.admin-copy'),prev)
            write_profile22(target,data)
            return result(ok=True,rev=data['rev'])
"""
COPY_JS = """;function adminCopyLayout30(){
 if(typeof person22==='undefined'||person22.name!=='@admin'||window.self!==window.top)return;
 if((typeof work21!=='undefined'&&work21)||(typeof editing!=='undefined'&&editing)||(typeof pop!=='undefined'&&pop)||(typeof dirty22!=='undefined'&&dirty22)||(typeof saving22!=='undefined'&&saving22)){alert('Hãy lưu hoặc đóng chỉnh sửa bố cục trước.');return}
 if(document.getElementById('adminCopy30'))return;
 var overlay=document.createElement('div');overlay.id='adminCopy30';overlay.style.cssText='position:fixed;inset:0;z-index:2147483647;background:rgba(0,0,0,.7);display:flex;align-items:center;justify-content:center;padding:16px';
 var panel=document.createElement('div');panel.setAttribute('role','dialog');panel.setAttribute('aria-modal','true');panel.setAttribute('aria-label','Sao chép bố cục Dashboard');panel.style.cssText='box-sizing:border-box;width:100%;max-width:420px;background:#142333;color:#edf6ff;border:1px solid #38536c;border-radius:16px;padding:20px;box-shadow:0 12px 50px rgba(0,0,0,.45);max-height:90vh;overflow:auto';
 overlay.appendChild(panel);document.body.appendChild(overlay);
 function add(tag,txt){var n=document.createElement(tag);if(txt)n.textContent=txt;panel.appendChild(n);return n}
 function control(n){n.style.cssText='box-sizing:border-box;display:block;width:100%;margin:8px 0 14px;padding:12px;border:1px solid #42647b;border-radius:8px;background:#22394c;color:#fff';return n}
 add('h2','Khôi phục bố cục từ tài khoản khác');
 add('p','Đích: Dashboard admin. Chỉ sao chép tab và lưới; giữ nguyên cài đặt và quyền.');
 add('label','Loại màn hình');var view=control(add('select'));
 var screens={desktop:'Máy tính',phone:'Điện thoại',tablet:'Máy tính bảng',wall:'Màn hình gia đình'};
 Object.keys(screens).forEach(function(k){view.add(new Option(screens[k],k))});view.value=person22.view;
 add('label','Tài khoản nguồn');var source=control(add('select'));
 var note=add('p','Đang tải…');note.setAttribute('role','status');
 var apply=control(add('button','Sao chép bố cục'));apply.style.background='#237c74';apply.disabled=true;
 var cancel=control(add('button','Đóng'));var rev=0,request=0,working=false;
 function close(){if(!working)overlay.remove()}
 cancel.onclick=close;overlay.onclick=function(e){if(e.target===overlay)close()};overlay.onkeydown=function(e){if(e.key==='Escape')close()};
 function endpoint(name){return '/admin-layout-'+name+'30?view='+encodeURIComponent(view.value)}
 function requestOptions(){return {'X-Account':person22.uid}}
 function load(){var serial=++request;source.textContent='';source.disabled=true;apply.disabled=true;note.textContent='Đang tải bố cục đã lưu…';
  fetch(endpoint('sources'),{headers:requestOptions(),cache:'no-store'}).then(function(r){if(!r.ok)throw Error(r.status===401?'Phiên đã hết hạn. Hãy đăng nhập lại.':'Không đọc được bố cục.');return r.json()}).then(function(d){
   if(serial!==request)return;rev=d.rev;source.add(new Option('Chọn tài khoản…',''));d.sources.forEach(function(n){source.add(new Option(n,n))});if(d.sources.indexOf('nvthiem')!==-1)source.value='nvthiem';else if(d.sources.length===1)source.value=d.sources[0];source.disabled=false;apply.disabled=!source.value;note.textContent=d.sources.length?'Bố cục đã lưu cùng loại màn hình.':'Chưa có bố cục đã lưu cho loại màn hình này.';
  }).catch(function(e){if(serial===request)note.textContent=e.message})
 }
 source.onchange=function(){apply.disabled=!source.value};view.onchange=load;
 apply.onclick=function(){if(working||!source.value)return;
  if((typeof dirty22!=='undefined'&&dirty22)||(typeof saving22!=='undefined'&&saving22)||(typeof work21!=='undefined'&&work21)){note.textContent='Hãy lưu chỉnh sửa trước khi sao chép.';return}
  if(!confirm('Thay bố cục '+screens[view.value]+' của admin bằng bố cục của '+source.value+'? Tài khoản nguồn không bị thay đổi.'))return;
  working=true;apply.disabled=source.disabled=view.disabled=cancel.disabled=true;note.textContent='Đang sao chép…';
  fetch(endpoint('copy'),{method:'POST',headers:{'Content-Type':'application/json','X-Account':person22.uid},body:JSON.stringify({source:source.value,rev:rev})}).then(function(r){
   if(!r.ok)throw Error(r.status===409?'Bố cục admin đã thay đổi. Tải lại danh sách và thử lại.':r.status===401?'Phiên đã hết hạn. Hãy đăng nhập lại.':'Không sao chép được bố cục.');return r.json()
  }).then(function(d){if(!d.ok)throw Error('Không sao chép được.');if(view.value===person22.view)location.reload();else{location.replace('/?view='+encodeURIComponent(view.value)+'&ui=3')}}).catch(function(e){working=false;view.disabled=cancel.disabled=false;source.disabled=false;apply.disabled=true;note.textContent=e.message;var retry=control(add('button','Tải lại danh sách'));retry.onclick=function(){retry.remove();load()}});
 };
 load();view.focus();
}
function mountAdminCopy30(){
 if(typeof person22==='undefined'||person22.name!=='@admin'||window.self!==window.top)return;
 var b=document.getElementById('adminCopyButton30');if(b)b.onclick=adminCopyLayout30;
}
document.addEventListener('DOMContentLoaded',mountAdminCopy30);
"""
HEADER = '<button id="adminCopyButton30" type="button" title="Khôi phục bố cục từ tài khoản khác" aria-label="Sao chép bố cục" style="font-size:12px;white-space:nowrap;flex-shrink:0">Sao chép bố cục</button>'
def replace_js_literal(source, old, new, name):
    """Replace decoded JS inside a Python string, not Python source text.

    UI3 represents some scripts as one quoted, escaped literal passed to
    HTML.replace(). Literal newlines or unescaped quotes break that build.
    Preserve the original spelling outside the exact JS replacement if possible.
    """
    matches=[]
    lines=source.split('\n')
    offsets=[0]
    for line in lines:
        offsets.append(offsets[-1]+len(line)+1)
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type!=tokenize.STRING or old.split('(')[0] not in token.string:
            continue
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', (DeprecationWarning, SyntaxWarning))
            try:
                value=ast.literal_eval(token.string)
            except (SyntaxError,ValueError):
                continue
        if not isinstance(value,str) or old not in value:
            continue
        ensure(value.count(old)==1, 'Không khớp JS '+name+': '+old[:75])
        expected=value.replace(old,new,1)
        # Standard quote escaping for one-line literals, also valid in
        # triple-quoted strings. Raw/bespoke escaping falls back to repr.
        quote=next((c for c in token.string if c in ("'", '"')),None)
        def escape(text):
            return text.replace('\\','\\\\').replace('\n','\\n').replace('\r','\\r').replace('\t','\\t').replace(quote,'\\'+quote)
        replacement=None
        if quote and not token.string[:token.string.index(quote)].lower().startswith('r'):
            for spelling in dict.fromkeys((old,escape(old))):
                if token.string.count(spelling)!=1:
                    continue
                candidate=token.string.replace(spelling,escape(new),1)
                try:
                    if ast.literal_eval(candidate)==expected:
                        replacement=candidate
                        break
                except (SyntaxError,ValueError):
                    pass
        if replacement is None:
            replacement=repr(expected)
        begin=offsets[token.start[0]-1]+token.start[1]
        end=offsets[token.end[0]-1]+token.end[1]
        matches.append((begin,end,replacement))
    ensure(len(matches)==1,'Không khớp chuỗi JS '+name+': '+old[:75])
    begin,end,replacement=matches[0]
    return source[:begin]+replacement+source[end:]

# Append a separate inline script at the end of the dashboard page rather than
# modifying the existing UI3 menu, whose structure differs by installed build.
def build(name, content):
    s=content.decode()
    def replace(a,b):
        nonlocal s
        ensure(s.count(a)==1,'Không khớp '+name+': '+a[:90])
        s=s.replace(a,b,1)
    if name=='admin.py':
        if 'adminChoice30' in s and "if action=='adminOther30':" in s:
            return content
        s=replace_js_literal(s,OLD_LEAVE,CHOOSER,name)
        s=replace_js_literal(s,OLD_NEXT,OLD_NEXT.replace("action==='adminHome29'","(action==='adminHome29'||action==='adminOther30')"),name)
        replace("                if action=='adminHome29':",OTHER+"                if action=='adminHome29':")
    else:
        if 'adminCopyButton30' in s and "if path in ('/admin-layout-sources30','/admin-layout-copy30'):" in s:
            return content
        ensure(all(x in s for x in ("@admin","def nvt3_record","def nvt3_seed","def personal22","openNavUI3")), 'Cần NVT UI3 và bản admin_home.py')
        replace("        if path=='/me' and not post:",ROUTE+"        if path=='/me' and not post:")
        anchor="    return result\n\ndef application(nvt"
        extra="""    if u.get('name')=='@admin' and u.get('uid')=='0'*32 and not u.get('studio'):
        result=result.replace('</header>',"""+repr(HEADER)+"""+'</header>',1)
        script30='<script>'+"""+repr(COPY_JS)+"""+'</script>'
        result=result.replace('</body>',script30+'</body>',1) if '</body>' in result else result+script30
"""
        replace(anchor,extra+anchor)
    try:
        compile(s,name,'exec')
    except SyntaxError as error:
        raise RuntimeError('Không tương thích '+name+' tại dòng '+str(error.lineno)+': '+error.msg+'; chưa thay đổi TX3') from None
    return s.encode()

def restart(ip,installed):
    subprocess.run(['systemctl','restart','nvt.service','nvt-admin.service'],check=True,timeout=110)
    for _ in range(25):
        time.sleep(1)
        try:
            a,h=probe(ip,8445,'/admin')
            d,w=probe(ip,8446,'/wall-editor')
            if a==d==200 and (b'adminChoice30' in h)==installed and b'wall-view' in w and probe(ip,8446,'/me')[0]==401:
                return
        except Exception:
            pass
    raise RuntimeError('Health check failed')

def confirm_install(undo, yes=False, stream=None):
    if yes:
        return True
    print(('Rollback' if undo else 'Install')+' and restart NVT services? Type YES: ',end='',flush=True)
    # Compare bytes directly: a Windows SSH terminal may send non-UTF-8
    # bytes. Invalid input is not consent and must never cause a traceback.
    stream=sys.stdin.buffer if stream is None else stream
    return stream.readline(64).rstrip(b'\r\n')==b'YES'

def parse_args(argv):
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--check',action='store_true',help='Check compatibility only')
    mode.add_argument('--rollback',action='store_true',help='Restore previous application code')
    parser.add_argument('--yes',action='store_true',help='Explicitly confirm installation or rollback and service restart')
    args=parser.parse_args(argv)
    if args.check and args.yes:
        parser.error('--yes is only for installation or rollback')
    return ('--check' if args.check else '--rollback' if args.rollback else ''),args.yes

def deploy(mode,yes=False):
    paths=[ROOT/'lan.py',ROOT/'admin.py']
    for p in paths:
        ensure(p.resolve()==p and p.stat().st_uid==0 and not p.stat().st_mode&0o022,'Check '+str(p))
    old={p:p.read_bytes() for p in paths}
    perm={p:stat.S_IMODE(p.stat().st_mode) for p in paths}
    ip=json.loads((ROOT/'nvt.json').read_bytes())['ip']
    undo=mode=='--rollback'
    if undo:
        new={p:(BACK/p.name).read_bytes() for p in paths}
        ensure(all(build(p.name,new[p])==old[p] for p in paths),'Có cập nhật sau bản này; không rollback đè lên bản mới')
    else:
        new={p:build(p.name,v) for p,v in old.items()}
        if new==old:
            return print('Already installed')
        ensure(not BACK.exists() and all(new[p]!=old[p] for p in paths),'Bản cài không đồng nhất hoặc có backup cũ')
    if mode=='--check':
        return print('Compatible. No files changed.')
    if not confirm_install(undo,yes):
        return print('Cancelled. No files changed.')
    ensure(all(p.read_bytes()==old[p] for p in paths),'Files changed; stopped')
    if not undo:
        BACK.mkdir(mode=0o700)
        for p,v in old.items():put(BACK/p.name,v)
    try:
        for p,v in new.items():put(p,v,perm[p])
        restart(ip,not undo)
    except BaseException:
        for p,v in old.items():put(p,v,perm[p])
        restart(ip,undo)
        if not undo:BACK.rename(str(BACK)+'-failed-'+str(time.time_ns()))
        raise
    if undo:BACK.rename(str(BACK)+'-old-'+str(time.time_ns()))
    print('NVT ADMIN DASHBOARD OK')

if __name__=='__main__':
    mode,yes=parse_args(sys.argv[1:])
    ensure(os.geteuid()==0,'Use sudo')
    with open('/root/.nvt-cloud.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        deploy(mode,yes)
