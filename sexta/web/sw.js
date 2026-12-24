// Service worker minimo: deixa o painel instalavel como PWA e guarda o shell.
const CACHE = "sexta-shell-v2";
const SHELL = ["/", "/settings", "/static/style.css", "/static/app.js", "/static/settings.js", "/static/icon.svg", "/manifest.webmanifest"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).catch(() => {}));
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET" || !new URL(req.url).origin.startsWith(self.location.origin)) return;
  const url = new URL(req.url);
  // API e TTS sempre vao para a rede.
  if (url.pathname.startsWith("/api") || url.pathname === "/tts" || url.pathname === "/chat") return;
  event.respondWith(
    fetch(req)
      .then((res) => {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(req, copy)).catch(() => {});
        return res;
      })
      .catch(() => caches.match(req))
  );
});
