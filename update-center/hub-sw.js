'use strict';
// Cache the static launcher only, never auth, API responses or other service pages.
const CACHE='nvt-hub-shell-v2';
const ASSETS=['/hub/','/hub/app.js','/hub/style.css','/hub/manifest.webmanifest','/hub/icon-192.png','/hub/icon-512.png'];
self.addEventListener('install',e=>e.waitUntil((async()=>{
  const cache=await caches.open(CACHE);
  await cache.addAll(ASSETS.map(path=>new Request(path,{cache:'reload',credentials:'omit'})));
  await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
  for(const name of await caches.keys())if(name.startsWith('nvt-hub-shell-')&&name!==CACHE)await caches.delete(name);
  await self.clients.claim();
})()));
self.addEventListener('fetch',e=>{
  const u=new URL(e.request.url);
  if(e.request.method!=='GET'||u.origin!==self.location.origin||!ASSETS.includes(u.pathname))return;
  e.respondWith((async()=>{
    const cache=await caches.open(CACHE);
    const match=await cache.match(u.pathname);
    if(match)return match;
    return fetch(e.request);
  })());
});
