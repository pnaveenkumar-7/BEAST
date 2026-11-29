// BEAST app-shell service worker. It never intercepts API calls or caches tokens.
const CACHE_NAME = "beast-shell-v1";
const APP_SHELL = [
  "/",
  "/dashboard",
  "/assets/app.js",
  "/assets/styles.css",
  "/assets/icon-192.png",
  "/assets/icon-512.png",
  "/assets/icon.svg",
  "/manifest.webmanifest",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(APP_SHELL))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return;
  if (url.pathname.startsWith("/agent/")) return;
  if (url.pathname.startsWith("/openapi")) return;
  if (url.pathname.startsWith("/docs")) return;

  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match("/dashboard")));
    return;
  }

  const isShellAsset =
    url.pathname.startsWith("/assets/") || url.pathname === "/manifest.webmanifest";
  if (!isShellAsset) return;

  event.respondWith(
    caches.match(request).then(
      (cached) =>
        cached ||
        fetch(request).then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
          }
          return response;
        }),
    ),
  );
});
