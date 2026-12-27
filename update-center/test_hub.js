// Dependency-free tests of launcher state and service-worker cache policy.
'use strict';
const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const src=name=>fs.readFileSync(path.join(__dirname,name),'utf8');
class Element {
  constructor(){this.children=[];this.events={};this.attrs={};this.dataset={};this.classList={toggle(){}};this.textContent='';}
  append(...x){this.children.push(...x);}
  replaceChildren(...x){this.children=x;}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(k,cb){this.events[k]=cb;}
}
const config={schema:1,services:['dashboard','admin','bms','update'].map(id=>({id,lan:[{label:'LAN',url:'https://192.168.100.25:9444/'}],remote:[{label:'Tailscale',url:'https://tx3.example.ts.net:9444/'}]}))};
const base='https://192.168.100.25:9444';
const entries=new Map();
const cache={async match(request){return entries.get(typeof request==='string'?request:new URL(request.url).pathname)},async addAll(requests){for(const r of requests)entries.set(r.url,{cached:r.url})}};
const storage=new Map();
const flush=()=>new Promise(resolve=>setImmediate(resolve));
async function launcher(online=true,data=config) {
  const elements=new Map(),getElementById=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id)};
  const ctx={document:{getElementById,createElement:()=>new Element()},window:{addEventListener(){}},location:{hostname:'192.168.100.25'},
    localStorage:{getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},
    URL,AbortController,setTimeout,clearTimeout,confirm:()=>true,
    navigator:{serviceWorker:{register:async()=>({}),ready:Promise.resolve({active:true})}},
    caches:{open:async()=>cache},
    fetch:async()=>{if(!online)throw Error('offline');return {status:200,ok:true,json:async()=>data}}};
  vm.runInNewContext(src('hub.js'),ctx);
  await flush();await flush();
  return {el:getElementById,ctx};
}
async function workerTest() {
  const handlers={},deleted=[];
  let fetched=0;
  const worker={location:{origin:base},addEventListener:(k,cb)=>handlers[k]=cb,skipWaiting:async()=>{},clients:{claim:async()=>{}}};
  class Request {constructor(url,opts){this.url=url;this.opts=opts;}}
  vm.runInNewContext(src('hub-sw.js'),{self:worker,URL,Request,caches:{open:async()=>cache,keys:async()=>['nvt-hub-shell-old','unrelated'],delete:async name=>deleted.push(name)},fetch:async()=>{fetched++;return 'network';}});
  let pending;
  handlers.install({waitUntil:p=>pending=p});await pending;
  assert.equal(entries.size,6);
  assert(![...entries.keys()].some(k=>k.startsWith('/api/')));
  handlers.activate({waitUntil:p=>pending=p});await pending;
  assert.deepEqual(deleted,['nvt-hub-shell-old']);
  function get(p,method='GET',origin=base){
    let response;
    handlers.fetch({request:{url:origin+p,method},respondWith:p=>response=p});
    return response;
  }
  assert.equal((await get('/hub/')).cached,'/hub/');
  assert.equal((await get('/hub/app.js')).cached,'/hub/app.js');
  for(const [p,method,origin] of [['/api/hub','GET',base],['/','GET',base],['/hub/app.js','POST',base],['/hub/','GET','https://other.example.org']])assert.equal(get(p,method,origin),undefined);
  assert.equal(fetched,0);
}
(async()=>{
  await workerTest();
  const first=await launcher();
  assert.equal(first.el('services').children.length,4);
  assert.equal(first.el('offline-status').textContent,'Sẵn sàng mở trang khi đổi mạng');
  const firstLink=app=>app.el('services').children[0].children[1].children[0];
  assert.equal(firstLink(first).href,'https://192.168.100.25:9444/');
  first.el('remote').events.click();
  assert.equal(firstLink(first).href,'https://tx3.example.ts.net:9444/');
  const offline=await launcher(false);
  assert.equal(offline.el('remote').attrs['aria-pressed'],'true');
  assert.equal(firstLink(offline).href,'https://tx3.example.ts.net:9444/');
  offline.el('lan').events.click();
  assert.equal(firstLink(offline).href,'https://192.168.100.25:9444/');
  const bad=JSON.parse(JSON.stringify(config));bad.services[0].lan[0].url='javascript:alert(1)';
  const rejected=await launcher(true,bad);
  assert.equal(firstLink(rejected).href,'https://192.168.100.25:9444/');
  rejected.el('forget').events.click();
  assert.equal(rejected.el('services').children.length,0);
  const empty=await launcher(false);
  assert.equal(empty.el('services').children.length,0);
  console.log('PASS: shell cache allowlist, LAN/remote modes, persisted catalog and mode, offline launch, bad catalog rejection, reset');
})().catch(e=>{console.error(e);process.exitCode=1});
