// Rojo de bolsillo: guarda la app para que abra al instante y sin internet (solo la app; nunca tus datos).
// Solo toca sus propias memorias («rojo-movil-…»); las de tus otras apps no se tocan.
const CACHE = "rojo-movil-v6";
const ARCHIVOS = ["./", "./index.html", "./app.js", "./manifest.webmanifest", "./icono-192.png", "./icono-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ARCHIVOS)));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((claves) => Promise.all(
    claves.filter((k) => k.startsWith("rojo-movil-") && k !== CACHE).map((k) => caches.delete(k)))));
  self.clients.claim();
});

// Primero internet (así siempre tienes la última versión); si no hay, lo guardado.
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || !url.pathname.startsWith("/rojo-movil/")) return;
  e.respondWith(fetch(e.request, { cache: "no-cache" }).then((r) => {
    if (r.ok) {
      const copia = r.clone();
      caches.open(CACHE).then((c) => c.put(e.request, copia));
    }
    return r;
  }).catch(() => caches.match(e.request, { ignoreSearch: true }).then((r) => r || caches.match("./index.html"))));
});
