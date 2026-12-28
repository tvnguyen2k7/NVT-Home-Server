// Production only. NVT is a VPC Service; NVT_EDGE_KEY is an encrypted secret.
const personal = {
 async fetch(req,env) {
  const u=new URL(req.url), m=req.method;
  const deny=status=>new Response('NVT Remote '+status,{status,headers:{'Cache-Control':'no-store'}});
  if(u.protocol!=='https:'||!env.NVT||!env.NVT_EDGE_KEY)return deny(503);
  const paths=m==='GET'?['/','/me','/profile','/lan/state','/lan/solar','/api/bms','/api/health','/api/history','/mq-day.png','/mq-night.png']:m==='POST'?['/login','/logout','/lan/command','/profile']:[];
  if(!paths.includes(u.pathname)||u.search.length>512)return deny(404);
  const origin=req.headers.get('Origin');
  if((m==='POST'||origin)&&origin!==u.origin)return deny(403);
  const ip=req.headers.get('CF-Connecting-IP');
  if(!ip)return deny(403);
  const h=new Headers({'X-NVT-Edge':env.NVT_EDGE_KEY,'X-NVT-IP':ip,'X-NVT-Site':u.hostname,'X-NVT-Origin':origin||''});
  for(const name of ['Content-Type','X-Account','X-MQ','User-Agent'])
   if(req.headers.has(name))h.set(name,req.headers.get(name));
  const cookie=(req.headers.get('Cookie')||'').split(';').map(x=>x.trim()).find(x=>x.startsWith('__Host-nvt32='));
  if(cookie)h.set('Cookie',cookie);
  try{
   const r=await env.NVT.fetch('http://nvt.internal'+u.pathname+u.search,{method:m,headers:h,body:m==='POST'?req.body:undefined,redirect:'manual'});
   if(r.status>=300&&r.status<400)return deny(502);
   const out=new Response(r.body,r);
   for(const [k,v] of Object.entries({"Content-Security-Policy":"frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'","Cache-Control":"private, no-store",'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY','X-Content-Type-Options':'nosniff','Permissions-Policy':'camera=(), microphone=(), geolocation=()'}))out.headers.set(k,v);
   return out;
  }catch{return deny(502)}
 }
}

const access = {
 async fetch(req,env){
  const u=new URL(req.url), method=req.method;
  const deny=(status)=>new Response('NVT Remote: '+status,{status,headers:{'Cache-Control':'no-store'}});
  const jwt=req.headers.get('Cf-Access-Jwt-Assertion');
  if(!jwt||u.protocol!=='https:')return deny(403);
  const routes=method==='GET'?["/", "/api/bms", "/api/health", "/api/history", "/lan/solar", "/lan/state", "/me", "/mq-day.png", "/mq-night.png", "/profile"]:method==='POST'?["/lan/command", "/login", "/logout", "/profile"]:[];
  if(!routes.includes(u.pathname)||u.search.length>512)return deny(404);
  const origin=req.headers.get('Origin');
  if((method==='POST'||origin)&&origin!==u.origin)return deny(403);
  if(!env.NVT)return deny(503);
  const headers=new Headers({'X-NVT-JWT':jwt,'X-NVT-Site':u.hostname,'X-NVT-Origin':origin||''});
  for(const name of ['Content-Type','X-MQ','X-Account']){
   if(req.headers.has(name))headers.set(name,req.headers.get(name))
  }
  const cookie=(req.headers.get('Cookie')||'').split(';').map(x=>x.trim()).find(x=>x.startsWith('__Host-nvtcloud='));
  if(cookie)headers.set('Cookie',cookie);
  try{
   const r=await env.NVT.fetch('http://nvt.internal'+u.pathname+u.search,{method,headers,body:method==='POST'?req.body:undefined,redirect:'manual'});
   if(r.status>=300&&r.status<400)return deny(502);
   const out=new Response(r.body,r);
   out.headers.set('Cache-Control','private, no-store');
   out.headers.set('Referrer-Policy','no-referrer');
   out.headers.set('X-Frame-Options','DENY');
   out.headers.set('X-Content-Type-Options','nosniff');
   return out
  }catch{return deny(502)}
 }
}

export default {
 async fetch(req,env){
  return env.NVT_EDGE_KEY ? personal.fetch(req,env) : access.fetch(req,env);
 }
};
