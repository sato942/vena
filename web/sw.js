// SPDX-License-Identifier: AGPL-3.0-only
// Only the public offline screen and its assets may enter Cache Storage.
const NAME="vena-offline-1";
const FILES=["/offline.html","/rook.css","/login.js","/rook.svg"];
self.addEventListener("install",e=>e.waitUntil(
  caches.open(NAME).then(cache=>cache.addAll(FILES)).then(()=>self.skipWaiting())
));
self.addEventListener("activate",e=>e.waitUntil((async()=>{
  for(const key of await caches.keys())if((key.startsWith("rook-offline-")||key.startsWith("vena-offline-"))&&key!==NAME)await caches.delete(key);
  await self.clients.claim();
})()));
self.addEventListener("fetch",e=>{
  const req=e.request,url=new URL(req.url);
  if(req.method!=="GET"||url.origin!==self.location.origin)return;
  const page=req.mode==="navigate"&&url.pathname==="/";
  if(!page&&!FILES.includes(url.pathname))return;
  e.respondWith(fetch(req).catch(async()=>{
    const cache=await caches.open(NAME);
    return await cache.match(page?"/offline.html":url.pathname)||Response.error();
  }));
});
