// BEAST app-shell service worker. It never intercepts API calls or caches tokens.
const CACHE_NAME = "beast-shell-v2";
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

function safeNotificationUrl(value) {
  if (typeof value !== "string" || !value.startsWith("/") || value.startsWith("//")) {
    return "/dashboard";
  }
  return value;
}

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

self.addEventListener("push", (event) => {
  let payload = {};
  if (event.data) {
    try {
      const parsed = event.data.json();
      if (parsed && typeof parsed === "object") payload = parsed;
    } catch {
      payload = {};
    }
  }

  const title = typeof payload.title === "string" ? payload.title.slice(0, 200) : "BEAST";
  const body = typeof payload.body === "string" ? payload.body.slice(0, 500) : "";
  const url = safeNotificationUrl(payload.url);
  const tag = typeof payload.tag === "string" ? payload.tag.slice(0, 100) : "beast-notification";

  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      icon: "/assets/icon-192.png",
      badge: "/assets/icon-192.png",
      tag,
      data: { url },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL(safeNotificationUrl(event.notification.data?.url), self.location.origin);
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clients) => {
      for (const client of clients) {
        if ("focus" in client) {
          client.focus();
          if ("navigate" in client && client.url !== target.href) {
            client.navigate(target.href);
          }
          return;
        }
      }
      return self.clients.openWindow(target.href);
    }),
  );
});
