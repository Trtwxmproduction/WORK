/* VibeCut — service worker: funciona offline depois da 1.ª visita */
var CACHE='vibecut-v1';
var CORE=['./index.html','./vibecut-motion-core.js','./vibecut-color-studio.js','./vibecut/assets/logo.png','./vibecut/assets/logo64.png'];
self.addEventListener('install',function(e){e.waitUntil(caches.open(CACHE).then(function(c){return c.addAll(CORE)}).then(function(){return self.skipWaiting()}))});
self.addEventListener('activate',function(e){e.waitUntil(caches.keys().then(function(ks){return Promise.all(ks.map(function(k){return k!==CACHE?caches.delete(k):null}))}).then(function(){return self.clients.claim()}))});
self.addEventListener('fetch',function(e){
 if(e.request.method!=='GET')return;
 e.respondWith(
  caches.match(e.request).then(function(hit){
   var net=fetch(e.request).then(function(res){
    if(res&&res.ok&&e.request.url.indexOf(location.host)>=0){
     var cp=res.clone();caches.open(CACHE).then(function(c){c.put(e.request,cp)});
    }
    return res;
   }).catch(function(){return hit});
   return hit||net;
  })
 );
});