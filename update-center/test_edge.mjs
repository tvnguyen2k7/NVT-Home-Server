import worker from './hub_worker.mjs';
import assert from 'node:assert/strict';
const root='https://hub.example.workers.dev',headers={'Cf-Access-Jwt-Assertion':'stub','Cookie':'CF_Authorization=x; __Host-nvtupdate=session; other=y','Authorization':'unexpected'};
let calls=0;
const env={HUB:{async fetch(url,opts){
 calls++;assert.equal(opts.headers.get('Cookie'),'__Host-nvtupdate=session');
 assert.equal(opts.headers.get('Authorization'),null);assert.equal(opts.headers.get('X-NVT-Site'),'hub.example.workers.dev');
 assert.equal(opts.headers.get('X-NVT-Access'),'stub');
 return new Response('ok');
}}};
const run=async(path,options={headers})=>(await worker.fetch(new Request(root+path,options),env)).status;
assert.equal(await run('/',{}),403);
for(const path of ['/lan-ca.crt','/api/action','/hub/sw.js','/api/status?x=1','/admin'])assert.equal(await run(path),404);
const post={method:'POST',body:'{}',headers:{...headers,Origin:root,'X-NVT-Request':'1','Content-Type':'application/json'}};
assert.equal(await run('/api/login',{...post,headers:{...post.headers,Origin:'https://other.example.org'}}),403);
assert.equal(await run('/api/action',{...post,body:'x'.repeat(8193)}),413);
assert.equal(calls,0);
assert.equal(await run('/hub/'),200);assert.equal(await run('/api/action',post),200);
assert.equal(calls,2);console.log('Hub Worker routes, headers, POST and size checks OK');
