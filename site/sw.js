// Rede primeiro; sem internet, mostra a última versão guardada.
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{const u=new URL(e.request.url);if(e.request.method!=='GET'||u.origin!==location.origin)return;
 const k=u.origin+u.pathname;e.respondWith(fetch(e.request).then(r=>{if(r.ok){const c=r.clone();e.waitUntil(caches.open('nextnews').then(x=>x.put(k,c)))}return r}).catch(async()=>await caches.match(k)||Response.error()))});
