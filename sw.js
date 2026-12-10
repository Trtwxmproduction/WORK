var CACHE='vibecut-v1';
var CORE=['./','./index.html','./vibecut-motion-core.js','./vibecut-color-studio.js','./icon.svg','./vibecut/assets/logo.png'];
self.addEventListener('install',function(e){e.waitUntil(caches.open(CACHE).then(function(c){return c.addAll(CORE)}).then(function(){return self.skipWaiting()}))});
self.addEventListener('activate',function(e){e.waitUntil(caches.keys().then(function(ks){return Promise.all(ks.filter(function(k){return k!==CACHE}).map(function(k){return caches.delete(k)}))}).then(function(){return self.clients.claim()}))});
self.addEventListener('fetch',function(e){
 var req=e.request;if(req.method!=='GET')return;
 if(req.mode==='navigate'){e.respondWith(fetch(req).then(function(r){var cp=r.clone();caches.open(CACHE).then(function(c){c.put('./index.html',cp)});return r}).catch(function(){return caches.match('./index.html')}));return}
 e.respondWith(caches.match(req).then(function(hit){return hit||fetch(req).then(function(r){try{var cp=r.clone();if(r.ok&&new URL(req.url).origin===location.origin)caches.open(CACHE).then(function(c){c.put(req,cp)})}catch(_){}return r})})});
