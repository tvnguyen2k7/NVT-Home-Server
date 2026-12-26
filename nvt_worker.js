export default {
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
