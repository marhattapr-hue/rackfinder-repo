/* Rackfinder service worker: keeps the app and its map data on the phone so it works offline,
   and downloads a data file again only when manifest.json says it changed (no re-downloading on every visit).
   Bump VERSION only when you change sw.js itself; data and index.html updates are picked up through manifest.json. */
const VERSION = "rackfinder-v12";
const CORE = ["./", "index.html", "manifest.webmanifest", "favicon.svg", "apple-touch-icon.png", "icon-192.png", "icon-512.png"];
const DATA = ["racks.json", "lanes.json", "places.json", "base0.json", "transit.json", "ebike.json", "turnlanes.json", "tiles/index.json"];
const SCOPE = new URL(self.registration.scope).pathname;
let lastSync = 0;

self.addEventListener("install", (e) => {
  e.waitUntil((async () => {
    const c = await caches.open(VERSION);
    await c.addAll(CORE);
    await Promise.allSettled(DATA.map((u) => c.add(u)));   // a failed data file should not block install
    await syncManifest(true);
    self.skipWaiting();
  })());
});

self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== VERSION) await caches.delete(k);
    await self.clients.claim();
  })());
});

const rel = (u) => new URL(u).pathname.slice(SCOPE.length);

/* compare the site's file list with the one saved last time and drop saved copies of files that changed */
async function syncManifest(force) {
  if (!force && Date.now() - lastSync < 10 * 60 * 1000) return;
  lastSync = Date.now();
  try {
    const r = await fetch("manifest.json", { cache: "no-store" });
    if (!r.ok) return;
    const m = await r.json(), c = await caches.open(VERSION);
    const oldR = await c.match("__manifest"), old = oldR ? await oldR.json() : null;
    if (old && old.v !== m.v) {
      for (const k of await c.keys()) {
        const p = rel(k.url);
        if (p in m.files && m.files[p] !== (old.files || {})[p]) await c.delete(k);
      }
    }
    await c.put("__manifest", new Response(JSON.stringify(m)));
  } catch (e) { /* offline: keep what we have */ }
}

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.hostname === "fonts.googleapis.com" || url.hostname === "fonts.gstatic.com") {
    e.respondWith(caches.open(VERSION).then(async (c) => {
      const hit = await c.match(req);
      return hit || fetch(req).then((r) => { if (r.ok) c.put(req, r.clone()); return r; });
    }));
    return;
  }
  if (url.origin !== location.origin) return;
  const p = rel(req.url);
  // pages: network first so updates arrive; check which data files changed while we're at it
  if (req.mode === "navigate") {
    e.waitUntil(syncManifest(false));
    e.respondWith(fetch(req).then((r) => { const copy = r.clone(); caches.open(VERSION).then((c) => c.put("index.html", copy)); return r; })
      .catch(() => caches.match("index.html")));
    return;
  }
  if (p === "manifest.json" || p === "config.json") return;   // always fresh
  // data and map tiles: the saved copy is used as long as the manifest says it's current
  e.respondWith(caches.open(VERSION).then(async (c) => {
    const hit = await c.match(req, { ignoreSearch: true });
    if (hit) return hit;
    const r = await fetch(req);
    if (r.ok) c.put(req, r.clone());
    return r;
  }));
});
