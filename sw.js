// Opens from the saved copy at once, so it works with no signal, and fetches updates for the next launch.
const CACHE = 'lift-tracker-v1';
const SHELL = ['./', 'store.js', 'manifest.webmanifest', 'icons/icon-180.png', 'icons/icon-192.png', 'icons/icon-512.png'];
const FONTS = ['https://fonts.googleapis.com', 'https://fonts.gstatic.com'];
const FONT_CSS = 'https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700&family=Barlow:wght@400;500;600&display=swap'; // same address as in index.html

// The first visit loads its fonts before this worker is running, so fetch them here. The app works without them.
async function saveFonts(cache) {
  const res = await fetch(FONT_CSS);
  if (!res.ok) return;
  const files = (await res.clone().text()).match(/https:\/\/fonts\.gstatic\.com\/[^)"']+/g) || [];
  await cache.addAll([...new Set(files)]);
  await cache.put(FONT_CSS, res);
}

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL.map(u => new Request(u, { cache: 'reload' })))).then(() => caches.open(CACHE)).then(c => saveFonts(c).catch(() => {})).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  // Other projects on the same github.io address have caches too, so only clear this app's.
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('lift-tracker-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET' || (url.origin !== location.origin && !FONTS.includes(url.origin))) return;
  const nav = req.mode === 'navigate', key = nav ? new URL('./', self.registration.scope).href : req;
  const fresh = (nav ? fetch(key, { cache: 'no-cache' }) : fetch(req, url.origin === location.origin ? { cache: 'no-cache' } : {}))
    .then(async res => { if (res.ok) await (await caches.open(CACHE)).put(key, res.clone()); return res; });
  e.waitUntil(fresh.catch(() => {}));
  e.respondWith(caches.open(CACHE).then(c => c.match(key, { ignoreVary: true })).then(hit => hit || fresh));
});
