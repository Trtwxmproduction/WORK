/* VibeCut — service worker (PWA offline).
   Estratégia:
   - assets estáticos do build (/assets/*, ícones, logo): cache-first
   - navegação (HTML): network-first, fallback para index.html em cache
   - /api/* e /media/*: sempre rede (o editor precisa do backend local)
*/
const CACHE = 'vibecut-v2'
const ASSETS = ['/', '/index.html', '/manifest.webmanifest', '/logo.png', '/favicon.png']

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(ASSETS).catch(() => {})).then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  )
})

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url)
  if (url.origin !== self.location.origin) return
  if (url.pathname.startsWith('/api/') || url.pathname.startsWith('/media/')) return

  if (e.request.mode === 'navigate') {
    e.respondWith(
      fetch(e.request)
        .then((r) => {
          const copy = r.clone()
          caches.open(CACHE).then((c) => c.put('/index.html', copy))
          return r
        })
        .catch(() => caches.match('/index.html').then((r) => r || Response.error())),
    )
    return
  }

  e.respondWith(
    caches.match(e.request).then((hit) => {
      if (hit) return hit
      return fetch(e.request).then((r) => {
        if (r.ok && (url.pathname.startsWith('/assets/') || url.pathname.startsWith('/icons/')
          || url.pathname.startsWith('/mediapipe/') || url.pathname.startsWith('/models/')
          || url.pathname.startsWith('/fonts/'))) {
          const copy = r.clone()
          caches.open(CACHE).then((c) => c.put(e.request, copy))
        }
        return r
      })
    }),
  )
})
