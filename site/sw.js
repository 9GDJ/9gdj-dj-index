// 9GDJ DJ 索引 — Service Worker
// 策略：HTML/导航「网络优先，3 秒回退缓存」；带版本号的静态资源「缓存优先」；不拦截 /api/ 代理
const CACHE = '9gdj-v20261226150548';
const STATIC = [
  './',
  './index.html',
  './assets/style.css',
  './assets/app.js',
  './data/dates.json',
  './manifest.webmanifest',
  './assets/icon-192.png',
  './assets/icon-512.png',
];

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(STATIC)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.pathname.startsWith('/api/') || url.origin !== location.origin) return;
  if (url.pathname.endsWith('/tracks.json')) return;

  const isDoc = req.mode === 'navigate' || req.destination === 'document' || /\.html?$/.test(url.pathname);
  if (isDoc) {
    // 页面文档：网络优先，保证发版后立即生效；离线/超时才用缓存
    e.respondWith((async () => {
      try {
        const ctl = new AbortController();
        const to = setTimeout(() => ctl.abort(), 3000);
        const res = await fetch(req, { cache: 'no-cache', signal: ctl.signal });
        clearTimeout(to);
        if (res && res.ok) {
          const c1 = res.clone();
          const c2 = res.clone();
          caches.open(CACHE).then((c) => c.put(req, c1)).catch(() => {});
          if (url.pathname !== '/index.html') {
            caches.open(CACHE).then((c) => c.put('./index.html', c2)).catch(() => {});
          }
        }
        return res;
      } catch (err) {
        const hit = (await caches.match(req)) || (await caches.match('./index.html')) || (await caches.match('./'));
        return hit || new Response('离线：页面尚未缓存', { status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8' } });
      }
    })());
    return;
  }

  e.respondWith(
    caches.match(req).then((hit) => {
      if (hit) return hit;
      return fetch(req).then((res) => {
        if (res && res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(req, copy));
        }
        return res;
      });
    })
  );
});
