// Keeps the app itself available offline. Answers and packs live in localStorage (src/store.ts);
// API calls are never cached here.
const HOME = new URL(self.registration.scope).pathname; // "/" on a server, "/relay/" on the public site
const CACHE = "relay-shell-v3";

async function saveShell() {
  const cache = await caches.open(CACHE);
  const page = await fetch(HOME, { cache: "no-cache" });
  if (!page.ok) throw new Error("could not load the app shell");
  const html = await page.clone().text();
  const assets = [...html.matchAll(/(?:src|href)="(\/[^"]+)"/g)].map((m) => m[1]);
  await cache.addAll(assets);
  // Fonts are referenced from the CSS, not from the page.
  for (const path of assets.filter((a) => a.endsWith(".css"))) {
    const css = await (await cache.match(path)).text();
    await cache.addAll([...css.matchAll(/url\((\/[^)]+latin-standard[^)]+)\)/g)].map((m) => m[1]));
  }
  await cache.put(HOME, page); // last, so a half-saved version is never the one served
}

self.addEventListener("install", (event) => event.waitUntil(saveShell().then(() => self.skipWaiting())));
self.addEventListener("activate", (event) => event.waitUntil(
  caches.keys().then((names) => Promise.all(names.filter((n) => n !== CACHE).map((n) => caches.delete(n)))).then(() => self.clients.claim())));

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith(`${HOME}data/`) || url.pathname === "/docs" || url.pathname === "/openapi.json") return;
  if (event.request.mode === "navigate") {
    event.respondWith((async () => {
      try {
        const live = await fetch(event.request, { signal: AbortSignal.timeout(4000) });
        if (live.ok) {
          event.waitUntil(saveShell().catch(() => {}));
          return live;
        }
      } catch {}
      return (await caches.match(HOME)) ?? Response.error();
    })());
    return;
  }
  event.respondWith((async () => {
    const saved = await caches.match(event.request);
    if (saved) return saved;
    const live = await fetch(event.request);
    if (live.ok && url.pathname.startsWith(`${HOME}assets/`)) {
      const copy = live.clone();
      event.waitUntil(caches.open(CACHE).then((c) => c.put(event.request, copy)));
    }
    return live;
  })());
});
