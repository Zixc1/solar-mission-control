/* Safe offline service worker: caches ONLY public UI shell assets.
 * NEVER caches /api/*, /events, /metrics, or any authenticated request. */
const CACHE_NAME = "smc-static-shell-v6";
const STATIC_ASSETS = [
  "/static/css/dashboard.css",
  "/static/css/print.css",
  "/static/js/dashboard.js",
  "/static/js/sse_client.js",
  "/static/js/provenance.js",
  "/static/js/theme.js",
  "/static/manifest.webmanifest"
];

function isSensitiveOrDynamicRequest(request) {
  const url = new URL(request.url);
  if (request.method !== "GET") return true;
  if (request.headers && (request.headers.has("Authorization") || request.headers.has("X-SMC-Token"))) return true;
  if (url.pathname.startsWith("/api/") || url.pathname === "/events" || url.pathname === "/metrics") return true;
  if (url.pathname.startsWith("/releases/")) return true;
  return false;
}

self.addEventListener("install", function (event) {
  event.waitUntil(caches.open(CACHE_NAME).then(function (cache) { return cache.addAll(STATIC_ASSETS); }));
});

self.addEventListener("fetch", function (event) {
  if (isSensitiveOrDynamicRequest(event.request)) {
    return; // Network-only: never cache authenticated or API/SSE telemetry
  }
  const url = new URL(event.request.url);
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(
      caches.match(event.request).then(function (cached) {
        return cached || fetch(event.request);
      })
    );
  }
});
