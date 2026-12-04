const CACHE_NAME = "in-the-nose-v4";
const APP_SHELL = ["/", "/index.html", "/shopping-tools.js", "/manifest.json", "/assets/in-the-nose-mark.png"];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(APP_SHELL)));
  self.skipWaiting();
});
self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith("in-the-nose-") && k !== CACHE_NAME).map(k => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin) return;
  // Catalogs must be refreshed; never present a cached catalog as live inventory.
  if (/\/(?:catalog|bottles|decants|price_history|product_identities)\.json$/.test(url.pathname)) return;
  if (!APP_SHELL.includes(url.pathname)) return;
  event.respondWith(fetch(event.request).then(response => {
    if (response.ok) {
      const copy = response.clone();
      event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.put(event.request, copy)));
    }
    return response;
  }).catch(async () => (await caches.match(event.request)) || Response.error()));
});


self.addEventListener("push", event => {
  event.waitUntil(self.registration.showNotification("An In The Nose price target was reached", {
    body: "Open your watchlist to see the latest offers.",
    icon: "/assets/in-the-nose-icon-192.png",
    tag: "itn-price-target",
    data: { url: "/?watchlist=1" },
  }));
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  const target = new URL(event.notification.data?.url || "/?watchlist=1", self.location.origin);
  if (target.origin === self.location.origin) event.waitUntil(self.clients.openWindow(target.href));
});
