import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './nvt_admin_worker.mjs';
const url='https://nvt-admin.example.workers.dev';
let calls=[];
const env={ADMIN_EDGE_KEY:'a'.repeat(64),ADMIN_VPC:{fetch:async (...args)=>{
  calls.push(args); return new Response('ok');
}}};
const edge={'CF-Connecting-IP':'203.0.113.10'};
test('deny missing edge source, external origin, dashboard paths, query',async()=>{
  for(const [path,init,status] of [
    ['/',{},403],['/admin',{method:'POST',headers:{...edge,Origin:'https://other.test'}},403],
    ['/camera.jpg',{headers:edge},404],['/admin?x=1',{headers:edge},404]
  ]) assert.equal((await worker.fetch(new Request(url+path,init),env)).status,status);
  assert.equal(calls.length,0);
});
test('forward only controlled headers and admin cookie',async()=>{
  const r=await worker.fetch(new Request(url+'/admin',{method:'POST',headers:{...edge,Origin:url,
    Cookie:'__Host-nvtadmin=abc; __Host-nvt32=other', 'X-NVT-Admin-Edge':'injected', 'X-NVT-Admin-IP':'spoofed', 'Cf-Access-Jwt-Assertion':'unused',
    'Content-Type':'application/json'},body:'{}'}),env);
  assert.equal(r.status,200);
  const [target,options]=calls.at(-1);
  assert.equal(target,'http://nvt-admin.internal/admin');
  assert.equal(options.headers.get('X-NVT-Admin-Edge'),env.ADMIN_EDGE_KEY);
  assert.equal(options.headers.get('Cookie'),'__Host-nvtadmin=abc');
  assert.equal(options.headers.get('X-NVT-Admin-IP'),'203.0.113.10');
  assert.equal(options.headers.get('Cf-Access-Jwt-Assertion'),null);
  assert.equal(r.headers.get('Cache-Control'),'private, no-store');
});
test('only local known redirects',async()=>{
  for(const [location,status] of [['/admin',303],['https://evil.test',502]]){
    const e={...env,ADMIN_VPC:{fetch:async()=>new Response(null,{status:303,headers:{Location:location}})}};
    assert.equal((await worker.fetch(new Request(url+'/',{headers:edge}),e)).status,status);
  }
});
test('reject non-HTTPS, missing secret or binding, and duplicate cookies',async()=>{
  assert.equal((await worker.fetch(new Request('http://nvt-admin.example.workers.dev/',{headers:edge}),env)).status,403);
  assert.equal((await worker.fetch(new Request(url+'/',{headers:edge}),{ADMIN_VPC:env.ADMIN_VPC})).status,503);
  assert.equal((await worker.fetch(new Request(url+'/',{headers:edge}),{ADMIN_EDGE_KEY:env.ADMIN_EDGE_KEY})).status,503);
  await worker.fetch(new Request(url+'/admin',{headers:{...edge,Cookie:'__Host-nvtadmin=a; __Host-nvtadmin=b'}}),env);
  assert.equal(calls.at(-1)[1].headers.get('Cookie'),null);
});

test('Admin Dashboard layout routes and exact view query',async()=>{
  const h={...edge,Cookie:'__Host-nvtadmin=abc; __Host-nvt22=forged'};
  assert.equal((await worker.fetch(new Request(url+'/dashboard?view=phone&ui=3',{headers:h}),env)).status,200);
  assert.equal(calls.at(-1)[0],'http://nvt-admin.internal/dashboard?view=phone&ui=3');
  assert.equal(calls.at(-1)[1].headers.get('Cookie'),'__Host-nvtadmin=abc');
  for(const path of ['/dashboard?ticket=x','/dashboard?view=phone&view=wall','/profile?view=phone&ui=2','/api/bms?x=1','/camera.jpg']) {
    assert.equal((await worker.fetch(new Request(url+path,{headers:h}),env)).status,404);
  }
  assert.equal((await worker.fetch(new Request(url+'/lan/command',{method:'POST',headers:{...h,Origin:url},body:'{}'}),env)).status,404);
});

test('only authorized layout methods forwarded; same origin required',async()=>{
  const h={...edge,Origin:url,Cookie:'__Host-nvtadmin=abc'};
  for(const path of ['/profile?view=phone','/profile?view=phone&ui=3','/admin-layout-copy30?view=desktop']){
    assert.equal((await worker.fetch(new Request(url+path,{method:'POST',headers:h,body:'{}'}),env)).status,200);
    assert.equal(calls.at(-1)[0],'http://nvt-admin.internal'+path);
  }
  assert.equal((await worker.fetch(new Request(url+'/admin-layout-sources30?view=phone',{headers:h}),env)).status,200);
  for(const path of ['/admin-layout-sources30?view=phone','/profile','/profile?view=phone&view=wall','/profile?view=phone&ui=2','/admin-layout-copy30?view=phone&ui=3','/lan/command']){
    assert.equal((await worker.fetch(new Request(url+path,{method:'POST',headers:h,body:'{}'}),env)).status,404);
  }
  assert.equal((await worker.fetch(new Request(url+'/admin-layout-copy30?view=phone',{headers:h}),env)).status,404);
  assert.equal((await worker.fetch(new Request(url+'/profile?view=phone',{method:'POST',headers:{...h,Origin:'https://evil.test'},body:'{}'}),env)).status,403);
});

test('MQ Solar versioned PNGs pass through, other queries stay blocked',async()=>{
  const h={...edge,Cookie:'__Host-nvtadmin=abc'};
  for(const path of ['/mq-day.png','/mq-night.png']){
    for(const query of ['', '?v=1.0.0']){
      const resp=await worker.fetch(new Request(url+path+query,{headers:h}),env);
      assert.equal(resp.status,200);
      assert.equal(calls.at(-1)[0],'http://nvt-admin.internal'+path+query);
    }
    for(const query of ['?v=1.0.0&v=1.0.0','?v=1.0.1','?v=1.0.0&x=1','?x=1']){
      assert.equal((await worker.fetch(new Request(url+path+query,{headers:h}),env)).status,404);
    }
    assert.equal((await worker.fetch(new Request(url+path+'?v=1.0.0',{method:'POST',headers:{...h,Origin:url},body:'{}'}),env)).status,404);
  }
  assert.equal((await worker.fetch(new Request(url+'/api/bms?v=1.0.0',{headers:h}),env)).status,404);
});

test('recovery is a narrow route with no query and same-origin POST',async()=>{
  const h={...edge,Cookie:'__Host-nvtadmin=abc'};
  assert.equal((await worker.fetch(new Request(url+'/recovery',{headers:h}),env)).status,200);
  assert.equal(calls.at(-1)[0],'http://nvt-admin.internal/recovery');
  assert.equal((await worker.fetch(new Request(url+'/recovery',{method:'POST',headers:{...h,Origin:url,'Content-Type':'application/x-www-form-urlencoded'},body:'op=status&password=test'}),env)).status,200);
  assert.equal((await worker.fetch(new Request(url+'/recovery?op=restart',{headers:h}),env)).status,404);
  assert.equal((await worker.fetch(new Request(url+'/recovery',{method:'POST',headers:{...h,Origin:'https://evil.test'},body:'op=restart'}),env)).status,403);
});
