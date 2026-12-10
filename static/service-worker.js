const CACHE = "hyperglyco-static-v2";
const STATIC_ASSETS = ["/static/icons/hyperglyco.svg"];
self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(STATIC_ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key !== CACHE).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});
// Never cache health pages, assessments, account data, form submissions, or API responses.
self.addEventListener("fetch", event => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith("/static/uploads/")) return;
  if (url.pathname === "/static/icons/hyperglyco.svg") {
    event.respondWith(caches.match(request).then(cached => cached || fetch(request)));
  }
});