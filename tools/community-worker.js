/*
 * Rackfinder community server: a Cloudflare Worker with a D1 database.
 *
 * It stores what riders suggest (rack moves, rack types, new racks,
 * street layouts, new paths) and the anonymous positions of riders who
 * tap "I'm on board" on a bus or train.
 *
 * Review rule: an edit is live for the person who sent it at once, and
 * for everyone when two other devices confirm it (and confirmations
 * outnumber reports), or when the moderator approves it. Three reports
 * that outnumber confirmations hide it.
 *
 * Setup is in DEPLOY.md, section 8. Bindings this Worker expects:
 *   DB         a D1 database (run schema.sql in it once)
 *   ADMIN_KEY  a secret you choose, for approving and rejecting edits
 *   ORIGINS    optional: comma-separated sites allowed to call it,
 *              e.g. "https://rackfinder.pages.dev" (default: any)
 */

const KINDS = ["rack-move", "rack-type", "rack-new", "rack-gone", "street", "path"];
const CROWD_TTL = 180000;          // a shared position is shown for 3 minutes
const CROWD_KEEP = 300000;         // and deleted after 5
const NEED = 2, HIDE = 3;          // confirmations to go live, reports to hide
const LIMIT_EDITS = 40;            // per device per day
const LIMIT_VOTES = 300;

function cors(req, env) {
  const o = req.headers.get("Origin") || "*";
  const allow = env.ORIGINS ? env.ORIGINS.split(",").map((s) => s.trim()) : null;
  const ok = !allow || allow.includes(o);
  return {
    "Access-Control-Allow-Origin": ok ? o : allow[0],
    "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type,X-Admin-Key",
    "Access-Control-Max-Age": "86400",
    "Vary": "Origin",
  };
}
function json(req, env, body, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store", ...cors(req, env) } });
}
const okId = (s) => typeof s === "string" && /^[A-Za-z0-9_-]{8,64}$/.test(s);
const num = (v, a, b) => typeof v === "number" && isFinite(v) && v >= a && v <= b;

// mercator meters of every Rackfinder region (Washington-Baltimore and the new cities), with some slack
const REGIONS = [[-7957080, 5173992, -7874778, 5253155], [-9816115, 5087205, -9722682, 5192971], [-8708486, 4594803, -8473677, 4849679], [-11730810, 4780763, -11635151, 4874324], [-13233624, 3968590, -13104568, 4095896], [-10433938, 5570090, -10327147, 5657278], [-8291038, 4915942, -8182020, 5024969], [-8413490, 4824169, -8323396, 4906308], [-8947823, 4889634, -8863295, 4973520], [-13695599, 5664715, -13611072, 5744438], [-13654411, 6000777, -13577676, 6090332], [-13667770, 4454011, -13533148, 4599426]];
const inRegion = (x, y) => REGIONS.some((b) => num(x, b[0], b[2]) && num(y, b[1], b[3]));

function clean(kind, d) {
  if (!d || typeof d !== "object") return null;
  const s = (v, n) => (typeof v === "string" ? v.slice(0, n) : "");
  const pts = (P) => Array.isArray(P) && P.length >= 2 && P.length <= 80 && P.every((p) => Array.isArray(p) && inRegion(p[0], p[1]));
  switch (kind) {
    case "rack-move": return num(d.rid, 1, 2e9) && inRegion(d.x, d.y) ? { rid: d.rid, x: d.x, y: d.y, fx: num(d.fx, -9e6, 0) ? d.fx : null, fy: num(d.fy, 0, 9e6) ? d.fy : null } : null;
    case "rack-gone": return num(d.rid, 1, 2e9) && inRegion(d.x, d.y) ? { rid: d.rid, x: d.x, y: d.y, note: s(d.note, 300) } : null;
    case "rack-type": return num(d.rid, 1, 2e9) && inRegion(d.x, d.y) ? { rid: d.rid, x: d.x, y: d.y, type: s(d.type, 40), spaces: num(d.spaces, 0, 60) ? Math.round(d.spaces) : null, covered: !!d.covered, note: s(d.note, 300) } : null;
    case "rack-new": return inRegion(d.x, d.y) ? { x: d.x, y: d.y, type: s(d.type, 40), spaces: num(d.spaces, 0, 60) ? Math.round(d.spaces) : null, covered: !!d.covered, note: s(d.note, 300) } : null;
    case "path": return pts(d.pts) ? { pts: d.pts.map((p) => [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10]), type: ["path", "footpath", "track2"].includes(d.type) ? d.type : "path", name: s(d.name, 80), note: s(d.note, 300) } : null;
    case "street": {
      if (typeof d.key !== "string" || !/^-?\d+:-?\d+$/.test(d.key) || !inRegion(d.x, d.y) || !Array.isArray(d.parts) || d.parts.length < 1 || d.parts.length > 24) return null;
      const T = ["sidewalk", "tree", "parking", "bike", "track", "track2", "path", "buffer", "barrier", "car", "bus", "turn", "median"];
      const parts = d.parts.filter((p) => p && T.includes(p.t)).map((p) => ({ t: p.t, d: ["f", "b", "2"].includes(p.d) ? p.d : "", w: num(p.w, 1, 40) ? Math.round(p.w) : 10 }));
      return parts.length ? { key: d.key, x: d.x, y: d.y, name: s(d.name, 80), parts, note: s(d.note, 300) } : null;
    }
  }
  return null;
}
function statusOf(r) {
  if (r.mod === "approved") return "accepted";
  if (r.mod === "rejected") return "rejected";
  if (r.reports >= HIDE && r.reports > r.confirms) return "rejected";
  if (r.confirms >= NEED && r.confirms > r.reports) return "accepted";
  return "pending";
}
async function limited(env, dev, what, max) {
  const day = Math.floor(Date.now() / 86400000);
  const r = await env.DB.prepare("INSERT INTO quota (dev, day, what, n) VALUES (?1, ?2, ?3, 1) ON CONFLICT(dev, day, what) DO UPDATE SET n = n + 1 RETURNING n").bind(dev, day, what).first();
  return r && r.n > max;
}
// the sender's device id never leaves the server: each caller is told only whether an edit is theirs
function row(r, dev, mv) {
  return { id: r.id, kind: r.kind, data: JSON.parse(r.data), mine: !!dev && r.dev === dev, myVote: (mv && mv[r.id]) || 0, ts: r.created, confirms: r.confirms, reports: r.reports, status: statusOf(r) };
}

const CROWD_MEMO = { t: 0, rows: null };   // per running copy of the server; cleared when a rider posts

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return new Response(null, { headers: cors(req, env) });
    const url = new URL(req.url), p = url.pathname.replace(/\/+$/, "");
    const admin = env.ADMIN_KEY && req.headers.get("X-Admin-Key") === env.ADMIN_KEY;
    try {
      if (p === "" || p === "/health") return json(req, env, { ok: true, name: "rackfinder-community" });

      if (p === "/edits" && req.method === "GET") {
        const since = Number(url.searchParams.get("since")) || 0, dev = url.searchParams.get("dev");
        const { results } = await env.DB.prepare("SELECT * FROM edits WHERE updated > ?1 ORDER BY created LIMIT 5000").bind(since).all();
        const mv = {};
        if (okId(dev)) (await env.DB.prepare("SELECT edit, v FROM votes WHERE dev = ?1").bind(dev).all()).results.forEach((v) => (mv[v.edit] = v.v));
        return json(req, env, { now: Date.now(), edits: results.map((r) => row(r, okId(dev) ? dev : null, mv)), admin: !!admin });
      }
      if (p === "/edits" && req.method === "POST") {
        const b = await req.json();
        if (!okId(b.dev) || !KINDS.includes(b.kind)) return json(req, env, { error: "bad request" }, 400);
        const data = clean(b.kind, b.data);
        if (!data) return json(req, env, { error: "That change is outside the map area or incomplete." }, 400);
        if (await limited(env, b.dev, "edit", LIMIT_EDITS)) return json(req, env, { error: "Daily limit reached. Try again tomorrow." }, 429);
        const id = crypto.randomUUID().replace(/-/g, "").slice(0, 16), now = Date.now();
        await env.DB.prepare("INSERT INTO edits (id, kind, data, dev, created, updated, confirms, reports, mod) VALUES (?1, ?2, ?3, ?4, ?5, ?5, 0, 0, '')").bind(id, b.kind, JSON.stringify(data), b.dev, now).run();
        return json(req, env, { id, ts: now, status: "pending" });
      }
      let m = p.match(/^\/edits\/([a-f0-9]{16})\/(vote|approve|reject|delete)$/);
      if (m && req.method === "POST") {
        const id = m[1], act = m[2], now = Date.now();
        const r = await env.DB.prepare("SELECT * FROM edits WHERE id = ?1").bind(id).first();
        if (!r) return json(req, env, { error: "not found" }, 404);
        if (act === "vote") {
          const b = await req.json(), v = b.v === -1 ? -1 : b.v === 0 ? 0 : 1;
          if (!okId(b.dev)) return json(req, env, { error: "bad request" }, 400);
          if (b.dev === r.dev) return json(req, env, { error: "You can't confirm your own change." }, 400);
          if (await limited(env, b.dev, "vote", LIMIT_VOTES)) return json(req, env, { error: "Daily limit reached." }, 429);
          if (v === 0) await env.DB.prepare("DELETE FROM votes WHERE edit = ?1 AND dev = ?2").bind(id, b.dev).run();
          else await env.DB.prepare("INSERT INTO votes (edit, dev, v, ts) VALUES (?1, ?2, ?3, ?4) ON CONFLICT(edit, dev) DO UPDATE SET v = ?3, ts = ?4").bind(id, b.dev, v, now).run();
        } else {
          if (!admin) return json(req, env, { error: "Moderator key required." }, 403);
          if (act === "delete") { await env.DB.batch([env.DB.prepare("DELETE FROM votes WHERE edit = ?1").bind(id), env.DB.prepare("DELETE FROM edits WHERE id = ?1").bind(id)]); return json(req, env, { ok: true, deleted: id }); }
          await env.DB.prepare("UPDATE edits SET mod = ?2, updated = ?3 WHERE id = ?1").bind(id, act === "approve" ? "approved" : "rejected", now).run();
        }
        await env.DB.prepare("UPDATE edits SET confirms = (SELECT COUNT(*) FROM votes WHERE edit = ?1 AND v = 1), reports = (SELECT COUNT(*) FROM votes WHERE edit = ?1 AND v = -1), updated = ?2 WHERE id = ?1").bind(id, now).run();
        const fin = await env.DB.prepare("SELECT * FROM edits WHERE id = ?1").bind(id).first();
        return json(req, env, row(fin, null, null));
      }

      if (p === "/crowd" && req.method === "GET") {
        // Everyone polls this every 15 s, so each running copy of the server reuses its last answer for 8 s instead of
        // reading the database again, and each phone gets only the riders inside its map area (bbox).
        const now = Date.now();
        if (!CROWD_MEMO.rows || now - CROWD_MEMO.t > 8000) {
          const { results } = await env.DB.prepare("SELECT x, y, line, name, dest, m, color, hd, spd, ts FROM crowd WHERE ts > ?1").bind(now - CROWD_TTL).all();
          CROWD_MEMO.rows = results; CROWD_MEMO.t = now;
        }
        const all = CROWD_MEMO.rows;
        const bb = (url.searchParams.get("bbox") || "").split(",").map(Number);
        const inBox = bb.length === 4 && bb.every(Number.isFinite) ? (r) => r.x >= bb[0] && r.x <= bb[2] && r.y >= bb[1] && r.y <= bb[3] : () => true;
        // the device id is never sent back: other riders get a short-lived handle only
        return json(req, env, { now, riders: all.filter(inBox).map((r, i) => ({ h: i, x: r.x, y: r.y, line: r.line, name: r.name, dest: r.dest, m: r.m, color: r.color, hd: r.hd, spd: r.spd, age: now - r.ts })) });
      }
      if (p === "/crowd" && req.method === "POST") {
        CROWD_MEMO.t = 0;
        const b = await req.json(), now = Date.now();
        if (!okId(b.dev) || !inRegion(b.x, b.y)) return json(req, env, { error: "bad request" }, 400);
        const s = (v, n) => (typeof v === "string" ? v.slice(0, n) : "");
        await env.DB.batch([
          env.DB.prepare("INSERT INTO crowd (dev, x, y, line, name, dest, m, color, hd, spd, ts) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11) ON CONFLICT(dev) DO UPDATE SET x = ?2, y = ?3, line = ?4, name = ?5, dest = ?6, m = ?7, color = ?8, hd = ?9, spd = ?10, ts = ?11")
            .bind(b.dev, Math.round(b.x), Math.round(b.y), s(b.line, 24), s(b.name, 80), s(b.dest, 80), num(b.m, 0, 20) ? b.m : 3, /^#[0-9a-fA-F]{6}$/.test(b.color || "") ? b.color : "#576a80", num(b.hd, 0, 360) ? Math.round(b.hd) : null, num(b.spd, 0, 100) ? Math.round(b.spd * 10) / 10 : null, now),
          env.DB.prepare("DELETE FROM crowd WHERE ts < ?1").bind(now - CROWD_KEEP),
        ]);
        return json(req, env, { ok: true });
      }
      m = p.match(/^\/crowd\/([A-Za-z0-9_-]{8,64})$/);
      if (m && req.method === "DELETE") {
        await env.DB.prepare("DELETE FROM crowd WHERE dev = ?1").bind(m[1]).run();
        return json(req, env, { ok: true });
      }
      return json(req, env, { error: "not found" }, 404);
    } catch (e) {
      return json(req, env, { error: "server error" }, 500);
    }
  },
  // optional Cron Trigger (every 10 minutes): clears old positions and quota rows
  async scheduled(ev, env) {
    const now = Date.now();
    await env.DB.batch([
      env.DB.prepare("DELETE FROM crowd WHERE ts < ?1").bind(now - CROWD_KEEP),
      env.DB.prepare("DELETE FROM quota WHERE day < ?1").bind(Math.floor(now / 86400000) - 2),
    ]);
  },
};
