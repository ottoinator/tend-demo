/* Offline support. Every file the app needs is listed in FILES. */
const PREFIX = "tend-app-";
const VERSION = PREFIX + "v1";
const FILES = [
  "./", "index.html", "app.js", "style.css", "manifest.webmanifest",
  "icons/icon.svg", "icons/icon-192.png", "icons/icon-512.png",
  "../assets/tokens.css", "../assets/plant.svg",
  "../assets/fonts/merriweather.woff2", "../assets/fonts/plusjakartasans.woff2"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(VERSION)
      .then((cache) => cache.addAll(FILES.map((f) => new Request(f, { cache: "reload" }))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  // The origin may be shared with other sites, so only our own old caches are removed.
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith(PREFIX) && k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// Network first, so a new release shows up even without a VERSION bump; the cache is the offline copy.
const CACHED = new Set(FILES.map((f) => new URL(f, self.location.href).href));

async function respond(event) {
  const request = event.request;
  const plain = request.url.split(/[?#]/)[0];
  const navigation = request.mode === "navigate";
  const fallback = async () => (await caches.match(plain, { cacheName: VERSION })) ||
    (navigation ? caches.match("index.html", { cacheName: VERSION }) : undefined);
  try {
    // "no-cache" revalidates with the server instead of trusting the browser's HTTP cache.
    const response = await (navigation ? fetch(request) : fetch(request, { cache: "no-cache" }));
    if (response.ok && CACHED.has(plain)) {
      const copy = response.clone();
      event.waitUntil(caches.open(VERSION).then((cache) => cache.put(plain, copy)));
    }
    if (response.ok || response.type === "opaqueredirect") return response;
    return (await fallback()) || response;
  } catch (error) {
    return (await fallback()) || Response.error();
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(respond(event));
});
