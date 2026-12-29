// Bind HUB to the private VPC service on TX3. TX3 enforces the configured login mode.
const GET = new Set(['/', '/app.js', '/style.css', '/api/status', '/api/history', '/api/hub',
  '/hub/', '/hub/app.js', '/hub/style.css', '/hub/manifest.webmanifest', '/hub/icon-192.png', '/hub/icon-512.png']);
const POST = new Set(['/api/login','/api/logout','/api/action']);
const deny = status => new Response('NVT Hub '+status,{status,headers:{'Cache-Control':'no-store'}});
export default {
  async fetch(req,env) {
    const u=new URL(req.url), post=req.method==='POST', jwt=req.headers.get('Cf-Access-Jwt-Assertion');
    if(u.protocol!=='https:' || (jwt && jwt.length>8192))return deny(403);
    if(!env.HUB)return deny(503);
    if(req.method==='GET' && u.pathname==='/hub' && !u.search)return Response.redirect(u.origin+'/hub/',302);
    if(u.search || !(post?POST:req.method==='GET'?GET:new Set()).has(u.pathname))return deny(404);
    const origin=req.headers.get('Origin');
    if((origin || post) && origin!==u.origin)return deny(403);
    const h=new Headers({'X-NVT-Site':u.host});
    if(jwt)h.set('X-NVT-Access',jwt);
    const cookies=(req.headers.get('Cookie')||'').split(';').map(x=>x.trim()).filter(x=>x.startsWith('__Host-nvtupdate='));
    if(cookies.length>1)return deny(403);
    if(cookies.length)h.set('Cookie',cookies[0]);
    let body;
    if(post){
      if(req.headers.get('X-NVT-Request')!=='1'||req.headers.get('Content-Type')?.split(';')[0]!=='application/json')return deny(403);
      if(!req.body)return deny(400);
      const reader=req.body.getReader(),buf=new Uint8Array(8192);
      let n=0;
      for(;;){
        const {done,value}=await reader.read();if(done)break;
        if(n+value.length>8192){await reader.cancel();return deny(413);}
        buf.set(value,n);n+=value.length;
      }
      if(!n)return deny(400);
      body=buf.slice(0,n);
      h.set('Origin',origin);h.set('X-NVT-Request','1');h.set('Content-Type','application/json');
    }
    try{
      const r=await env.HUB.fetch('http://hub.internal'+u.pathname,{method:req.method,headers:h,body,redirect:'manual'});
      if(r.status>=300&&r.status<400)return deny(502);
      const out=new Response(r.body,r);
      out.headers.set('Cache-Control','private, no-store');
      out.headers.set('Referrer-Policy','no-referrer');
      out.headers.set('X-Frame-Options','DENY');
      out.headers.set('X-Content-Type-Options','nosniff');
      return out;
    }catch{return deny(502);}
  }
};
