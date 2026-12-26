"""Dashboard BMS routes. Caller must have a current Dashboard session."""
import hashlib,json,math,re
from pathlib import Path
from aiohttp import web,ClientSession,ClientTimeout,DummyCookieJar,ClientError
import bms_widget

ORIGIN='http://127.0.0.1:8765'
ADMIN_API={'GET':{'session','dashboard','history'},'POST':{'login','logout','pack/name','pack/settings','gateway/probe','gateway/enroll','gateway/scan','gateway/select','gateway/reconnect','gateway/release'}}
COOKIE='__Host-bms33'
HEAD={'Cache-Control':'private, no-store','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}
def is_admin(user):
    return user.get('name')=='@admin' and user.get('uid')=='0'*32
def allowed(user):
    return is_admin(user) or user.get('bms33',user.get('name')=='nvthiem') is True
def check_limits(d):
    if not isinstance(d,dict):raise web.HTTPBadRequest()
    bounds={'soc':(0,100),'temp':(-50,150),'delta':(0,5000),'minV':(0,6),'maxV':(0,6)}
    for k,v in d.items():
        if k not in bounds or type(v) not in (float,int) or not bounds[k][0]<=v<=bounds[k][1]:raise web.HTTPBadRequest()
    if d.get('minV',-1)>=d.get('maxV',7):raise web.HTTPBadRequest()
    return d
def config_page(body):
    s=body.decode()
    if 'fetch(path,o)' not in s or '<header class="top">' not in s:raise web.HTTPBadGateway()
    if 'id="paramRead"' in s and 'function renderParams(){' in s:
        s=s.replace('<p id="paramInfo"', '<button id="export33" type="button" hidden>Xuất JSON đối chiếu JK</button><p id="paramInfo"',1)
        s=s.replace('function renderParams(){',EXPORT+"function renderParams(){$('export33').hidden=!paramData?.available;",1)
    return s.replace('fetch(path,o)',"fetch('/bms-control'+path,o)").replace('<div class="mark">N</div>','<a href="/?bms=1" style="color:#53e5a9">← Pin</a>',1)
async def dispatch(req,user,token,state,save):
    if not allowed(user):raise web.HTTPForbidden()
    admin=is_admin(user)
    path=req.path
    mode=req.query.get('monitor','live')
    if len(req.query_string)>512:raise web.HTTPBadRequest()
    if path=='/' and req.method=='GET':
        if req.query.get('bms')=='1':
            html=Path(__file__).with_suffix('.html').read_text().replace('ADMIN_FLAG',json.dumps(admin))
            return web.Response(text=html,content_type='text/html',headers=HEAD)
        if not admin or req.query.get('bms')!='manage':raise web.HTTPForbidden()
    prefs=state/'bms-alerts33.json'
    if path=='/bms-control/limits':
        if not admin or req.method!='POST' or req.headers.get('X-NVT-Request')!='1' or req.content_type!='application/json':raise web.HTTPForbidden()
        try:
            d=await req.json()
            bid=d['pack']
            if not isinstance(bid,str) or not 1<=len(bid)<=64:raise ValueError
            limits=check_limits(d['limits'])
        except (ValueError,KeyError,TypeError):raise web.HTTPBadRequest()
        conf=json.loads(prefs.read_bytes()) if prefs.exists() else {}
        if limits:conf[bid]=limits
        else:conf.pop(bid,None)
        if len(conf)>128:raise web.HTTPBadRequest()
        save(prefs,conf)
        return web.json_response({'ok':True},headers=HEAD)
    headers={}
    params={}
    data=None
    binding=hashlib.sha256(token.encode()).hexdigest()
    if path=='/api/bms':
        if req.method!='GET' or req.headers.get('X-MQ')!='1' or mode not in ('live','history'):raise web.HTTPForbidden()
        url='/api/widget/solar'
        headers['Authorization']='Bearer '+bms_widget.credential()
        params={'monitor':mode}
        if mode=='history':params.update(bms=req.query.get('bms',''),hours=req.query.get('hours','24'))
    elif path=='/':url='/'
    else:
        route=path[len('/bms-control/api/'):]
        if not admin or not path.startswith('/bms-control/api/') or route not in ADMIN_API.get(req.method,()):raise web.HTTPForbidden()
        url='/api/'+route
        if route=='history':params=dict(bms=req.query.get('bms',''),hours=req.query.get('hours','24'))
        if req.method=='POST':
            if req.headers.get('X-NVT-Request')!='1' or req.content_type!='application/x-www-form-urlencoded':raise web.HTTPForbidden()
            data=await req.read()
            if len(data)>4096:raise web.HTTPBadRequest()
            headers.update({'X-NVT-Request':'1','Content-Type':'application/x-www-form-urlencoded'})
        raw=req.cookies.get(COOKIE,'')
        value,_,tag=raw.partition('.')
        if tag==binding and re.fullmatch('[a-zA-Z0-9_-]{43}',value):headers['Cookie']='nvt_tx3='+value
    try:
        async with ClientSession(cookie_jar=DummyCookieJar(),timeout=ClientTimeout(total=6 if path=='/api/bms' else 45)) as client:
            async with client.request(req.method,ORIGIN+url,params=params,headers=headers,data=data,allow_redirects=False) as r:
                if 300<=r.status<400:raise web.HTTPBadGateway()
                if path=='/':return web.Response(text=config_page(await r.read()),content_type='text/html',headers=HEAD)
                result=await r.json()
                if path=='/api/bms' and r.status==200 and mode=='live':
                    if 'history_packs' not in result:raise web.HTTPServiceUnavailable()
                    conf=json.loads(prefs.read_bytes()) if prefs.exists() else {}
                    for pack in result['packs']:pack['limits']=conf.get(pack['id'],{})
                out=web.json_response(result,status=r.status,headers=HEAD)
                if url in ('/api/login','/api/logout') and 'nvt_tx3' in r.cookies:
                    v=r.cookies['nvt_tx3'].value
                    out.set_cookie(COOKIE,v+'.'+binding if v else '',max_age=1800 if v else 0,secure=True,httponly=True,samesite='Strict',path='/')
                return out
    except (ClientError,TimeoutError,ValueError,OSError):
        return web.json_response({'error':'Không đọc được BMS Monitor'},status=502,headers=HEAD)

def decorate(html,view):
    view=view if view in ('desktop','tablet','phone','wall') else 'phone'
    href='/?bms=1&view='+view
    item='<button id="bmsMenu33" type="button">Giám sát BMS</button>'
    html=html.replace('<button id="navHome3">',item+'<button id="navHome3">',1)
    js="""<script>(function(){
 document.addEventListener('click',function(e){
  var target=e.target;if(!target.closest||window.top!==window.self)return;
  var menu=target.closest('#bmsMenu33'),tile=target.closest('.nvt-bms-widget');
  if(!menu&&(!tile||target.closest('.bms-pack')||(typeof editing!=='undefined'&&editing)||(typeof work21!=='undefined'&&work21)))return;
  e.preventDefault();e.stopPropagation();location.assign('HREF33')
 },true)
})();</script>""".replace('HREF33',href)
    return html.replace('</body>',js+'</body>',1) if '</body>' in html else html+js

EXPORT="""
$('export33').onclick=function(){
 const r=paramData;if(!r?.available||paramID!==$('paramPack').value)return;
 let values={};Object.values(paramGroups).flat().forEach(([k])=>{
  if(Number.isFinite(r.values?.[k]))values[k]=r.values[k]
 });
 let copy={model:r.model,hardware:r.hardware,software:r.software,age_ms_at_read:r.age_ms,exported:new Date().toISOString(),values};
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(copy,null,2)],{type:'application/json'}));
 a.download='JK-settings.json';document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
};
"""
