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
    ['/api/bms',{headers:edge},404],['/admin?x=1',{headers:edge},404]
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
