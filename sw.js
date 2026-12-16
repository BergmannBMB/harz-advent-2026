// Harz im Advent – Offline-Speicher: immer zuerst Netz, bei Funkloch letzter Stand aus dem Speicher.
const C = 'harz-v2';
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n !== C).map(n => caches.delete(n)))).then(() => self.clients.claim())));
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin) return;  // Haken-Server nie cachen
  const key = u.origin + u.pathname;  // ?ts=… ignorieren
  e.respondWith(fetch(e.request).then(r => {
    if (r.ok) { const k = r.clone(); caches.open(C).then(c => c.put(key, k)); }
    return r;
  }).catch(() => caches.match(key).then(r => r || caches.match(u.origin + '/harz-advent-2026/'))));
});
