import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './nvt_admin_worker.mjs';
const url='https://nvt-admin.example.workers.dev';
let calls=[];
const env={ADMIN_EDGE_KEY:'a'.repeat(64),ADMIN_VPC:{fetch:async (...args)=>{
  calls.push(args); return new Response('ok');
}}};
const jwt={'Cf-Access-Jwt-Assertion':'signed'};
test('deny missing authorization, external origin, dashboard paths, query',async()=>{
  for(const [path,init,status] of [
    ['/',{},403],['/admin',{method:'POST',headers:{...jwt,Origin:'https://other.test'}},403],
    ['/api/bms',{headers:jwt},404],['/admin?x=1',{headers:jwt},404]
  ]) assert.equal((await worker.fetch(new Request(url+path,init),env)).status,status);
  assert.equal(calls.length,0);
});
test('forward only controlled headers and admin cookie',async()=>{
  const r=await worker.fetch(new Request(url+'/admin',{method:'POST',headers:{...jwt,Origin:url,
    Cookie:'__Host-nvtadmin=abc; __Host-nvt32=other', 'X-NVT-Admin-Edge':'injected',
    'Content-Type':'application/json'},body:'{}'}),env);
  assert.equal(r.status,200);
  const [target,options]=calls.at(-1);
  assert.equal(target,'http://nvt-admin.internal/admin');
  assert.equal(options.headers.get('X-NVT-Admin-Edge'),env.ADMIN_EDGE_KEY);
  assert.equal(options.headers.get('Cookie'),'__Host-nvtadmin=abc');
  assert.equal(r.headers.get('Cache-Control'),'private, no-store');
});
test('only local known redirects',async()=>{
  for(const [location,status] of [['/admin',303],['https://evil.test',502]]){
    const e={...env,ADMIN_VPC:{fetch:async()=>new Response(null,{status:303,headers:{Location:location}})}};
    assert.equal((await worker.fetch(new Request(url+'/',{headers:jwt}),e)).status,status);
  }
});
