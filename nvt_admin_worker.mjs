/* Separate Worker. Binding ADMIN_VPC; secret ADMIN_EDGE_KEY. */
export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const deny = status => new Response('NVT Remote Admin: '+status, {
      status, headers: {'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}
    });
    const ip = req.headers.get('CF-Connecting-IP');
    if (url.protocol !== 'https:' || !ip || ip.length > 64) return deny(403);
    if (!env.ADMIN_VPC || !/^[a-f0-9]{64}$/.test(env.ADMIN_EDGE_KEY || '')) return deny(503);
    const routes = req.method === 'GET' ? ['/', '/admin','/recovery','/dashboard','/me','/profile','/admin-layout-sources30','/lan/state','/lan/solar','/api/bms','/api/health','/api/history','/mq-day.png','/mq-night.png'] :
      req.method === 'POST' ? ['/login','/logout','/admin','/recovery','/profile','/admin-layout-copy30'] : [];
    if (!routes.includes(url.pathname) || url.search.length>128) return deny(404);
    if (url.search) {
      const params=url.searchParams, keys=[...params.keys()];
      if (['/mq-day.png','/mq-night.png'].includes(url.pathname)) {
        if (keys.length!==1 || params.get('v')!=='1.0.0') return deny(404);
      } else if (new Set(keys).size!==keys.length || !['/dashboard','/profile','/admin-layout-sources30','/admin-layout-copy30'].includes(url.pathname) ||
          !keys.every(k=>k==='view'||(k==='ui'&&['/dashboard','/profile'].includes(url.pathname))) ||
          !['phone','tablet','desktop','wall'].includes(params.get('view')) ||
          (params.has('ui')&&params.get('ui')!=='3')) return deny(404);
    } else if(['/profile','/admin-layout-sources30','/admin-layout-copy30'].includes(url.pathname)) return deny(404);
    const origin = req.headers.get('Origin');
    if ((req.method === 'POST' || origin) && origin !== url.origin) return deny(403);
    const headers = new Headers({
      'X-NVT-Admin-IP': ip, 'X-NVT-Admin-Edge': env.ADMIN_EDGE_KEY,
      'X-NVT-Admin-Site': url.hostname, 'X-NVT-Admin-Origin': origin || ''
    });
    if (req.headers.has('Content-Type')) headers.set('Content-Type',req.headers.get('Content-Type'));
    const cookies = (req.headers.get('Cookie') || '').split(';').map(s=>s.trim())
      .filter(s=>s.startsWith('__Host-nvtadmin='));
    if (cookies.length === 1) headers.set('Cookie', cookies[0]);
    try {
      const r = await env.ADMIN_VPC.fetch('http://nvt-admin.internal'+url.pathname+url.search,
        {method:req.method, headers, body:req.method==='POST'?req.body:undefined,redirect:'manual'});
      if (r.status >= 300 && r.status < 400 &&
          !(r.status === 303 && ['/','/admin'].includes(r.headers.get('Location')))) return deny(502);
      const out = new Response(r.body,r);
      out.headers.set('Cache-Control','private, no-store');
      out.headers.set('Referrer-Policy','same-origin');
      out.headers.set('X-Frame-Options','DENY');
      out.headers.set('X-Content-Type-Options','nosniff');
      return out;
    } catch { return deny(502); }
  }
};
