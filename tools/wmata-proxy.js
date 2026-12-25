/* Rackfinder live-data proxy for Cloudflare Workers (free plan).
   It adds your WMATA key on the server, so the key never ships in the website,
   and it answers with the CORS headers a browser needs.

   Set up (Cloudflare dashboard, no command line):
   1. Workers & Pages > Create > Create Worker. Name it, for example rackfinder-live. Deploy.
   2. Edit code: replace everything with this file. Deploy.
   3. Settings > Variables and Secrets > Add: type Secret, name WMATA_KEY, value = your WMATA Primary key. Deploy.
   4. Optional: add a plain variable ALLOW_ORIGIN = your site's address (for example https://rackfinder.pages.dev)
      so only your site can use the proxy.
   5. In Rackfinder: Directions > Live arrivals > paste the worker's address
      (https://rackfinder-live.<your-subdomain>.workers.dev) in the proxy box and leave the key box empty. */
const ALLOWED = /^\/(Rail\.svc|StationPrediction\.svc|Bus\.svc|NextBusService\.svc|Incidents\.svc|TrainPositions)\//;

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin") || "";
    const allow = env.ALLOW_ORIGIN ? (origin === env.ALLOW_ORIGIN ? origin : "null") : "*";
    const cors = { "Access-Control-Allow-Origin": allow, "Access-Control-Allow-Methods": "GET, OPTIONS", "Access-Control-Allow-Headers": "*", "Vary": "Origin" };
    if (request.method === "OPTIONS") return new Response(null, { headers: cors });
    if (request.method !== "GET") return new Response("Only GET is supported", { status: 405, headers: cors });
    const url = new URL(request.url);
    if (!ALLOWED.test(url.pathname)) return new Response("Not found", { status: 404, headers: cors });
    if (!env.WMATA_KEY) return new Response("WMATA_KEY secret is not set", { status: 500, headers: cors });
    const up = new URL("https://api.wmata.com" + url.pathname + url.search);
    up.searchParams.delete("api_key");
    const r = await fetch(up, { headers: { api_key: env.WMATA_KEY }, cf: { cacheTtl: 10, cacheEverything: true } });
    const h = new Headers(r.headers);
    for (const k in cors) h.set(k, cors[k]);
    h.set("Cache-Control", "no-store");
    return new Response(r.body, { status: r.status, headers: h });
  },
};
