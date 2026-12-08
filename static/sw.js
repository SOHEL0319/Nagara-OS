// Nagara OS • Service Worker (Offline-First Field Capture & Shell Caching)
const CACHE_NAME = 'nagara-os-v55';
const SHELL_ASSETS = [
  '/',
  '/static/index.html',
  '/static/style.css',
  '/static/app.js',
  '/static/manifest.json',
  '/static/assets/stratacivic-unity-logo.png',
  '/static/icon.svg'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      return Promise.all(
        SHELL_ASSETS.map((assetUrl) =>
          cache.add(new Request(assetUrl, { cache: 'reload' })).catch((err) => {
            console.warn('[SW] Pre-caching asset failed:', assetUrl, err);
          })
        )
      );
    }).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys
          .filter((key) => key !== CACHE_NAME)
          .map((key) => caches.delete(key))
      );
    }).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  const url = new URL(req.url);

  // Never intercept cross-origin requests (map tiles, CDNs, Firebase), /api/*, or non-GET requests
  if (url.origin !== self.location.origin || url.pathname.startsWith('/api/') || req.method !== 'GET') {
    return;
  }

  // Network-first with cache fallback for navigation (index.html), JS, CSS, and same-origin static assets
  const isCoreAsset =
    req.mode === 'navigate' ||
    url.pathname === '/' ||
    url.pathname.endsWith('/index.html') ||
    url.pathname.endsWith('/app.js') ||
    url.pathname.endsWith('/style.css');

  const fetchReq = isCoreAsset ? new Request(req, { cache: 'no-cache' }) : req;

  event.respondWith(
    fetch(fetchReq)
      .then((networkRes) => {
        if (networkRes && networkRes.status === 200) {
          const resClone = networkRes.clone();
          caches.open(CACHE_NAME).then((cache) => {
            cache.put(req, resClone);
          });
        }
        return networkRes;
      })
      .catch(() => {
        return caches.match(req).then((cachedRes) => {
          if (cachedRes) {
            return cachedRes;
          }
          if (req.mode === 'navigate') {
            return caches.match('/');
          }
          return new Response('Offline resource not cached', { status: 503 });
        });
      })
  );
});
