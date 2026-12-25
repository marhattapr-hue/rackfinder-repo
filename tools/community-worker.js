/*
 * UrbaNavi community server (formerly Rackfinder): a Cloudflare Worker with a D1 database.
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
 * Citypoints (gamification): trips you finish with real GPS, rides you share with "I'm on board", riders who
 * catch a bus or train thanks to your shared position, and accepted map fixes earn Citypoints. The server works
 * out every award itself, with daily caps and speed checks, so they can't simply be claimed.
 * Wayscore: 0-100 each week (Monday start) for how smart your trips were: green share of distance 40,
 * days active 25, km on foot or bike 15, community (helps, shared minutes, map fixes, reviews) 20.
 * The weekly leaderboard ranks Wayscore. Its two columns are added automatically on first use.
 *
 * Setup is in DEPLOY.md, sections 8 and 12. Bindings this Worker expects:
 *   DB         a D1 database (run schema.sql in it once)
 *   ADMIN_KEY  a secret you choose (at least 16 characters), for approving and rejecting edits
 *   ORIGINS    optional: comma-separated sites allowed to call it,
 *              e.g. "https://rackfinder-site.pages.dev,https://urbanavi.app" (default: any)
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
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...cors(req, env) } });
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

/* ---------- points ---------- */
const PER_KM = { walk: 10, bike: 8, ebike: 6, transit: 6, drive: 1 };   // walking, biking and transit earn the most
const MAX_KMH = { walk: 9, bike: 40, ebike: 50, transit: 110, drive: 140 };
const BOARD_PTS = 5, COMBO = 1.25, TRIP_CAP = 150, DAY_CAP = 400;
const SHARE_PTS = 1, SHARE_DAY_CAP = 60;             // 1 point a minute while you share a ride
const HELP_PTS = 10, HELPED_PTS = 2, HELP_DAY_CAP = 10;  // a rider caught your bus or train
const EDIT_PTS = 15, VOTE_PTS = 1, VOTE_DAY_CAP = 20;
const LEVELS = [[0, "Rookie"], [100, "Rider"], [300, "Commuter"], [700, "Navigator"], [1500, "Pathfinder"], [3000, "Local hero"], [6000, "Transit champion"], [12000, "Legend"]];
const today = () => Math.floor((Date.now() - 5 * 3600000) / 86400000);          // US Eastern-ish day
const thisWeek = () => Math.floor((Date.now() - 5 * 3600000 - 4 * 86400000) / 604800000);  // weeks start Monday
async function handle(dev) {   // a stable anonymous handle for a shared ride; it can't be turned back into the device id
  const d = await crypto.subtle.digest("SHA-256", new TextEncoder().encode("rf-handle:" + dev));
  return [...new Uint8Array(d)].slice(0, 6).map((b) => b.toString(16).padStart(2, "0")).join("");
}
async function profile(env, dev) {
  return (await env.DB.prepare("SELECT * FROM points WHERE dev = ?1").bind(dev).first()) || { dev, total: 0, week: 0, wk: thisWeek(), nick: "", board: 0, streak: 0, lastday: 0, stats: "{}", wsd: "{}", wscore: 0 };
}
/* Wayscore columns: added once per running copy, so an older database needs no manual SQL */
let SCHEMA_OK = false;
async function ensureSchema(env) {
  if (SCHEMA_OK) return;
  for (const q of ["ALTER TABLE points ADD COLUMN wsd TEXT NOT NULL DEFAULT '{}'", "ALTER TABLE points ADD COLUMN wscore INTEGER NOT NULL DEFAULT 0", "CREATE INDEX IF NOT EXISTS points_ws ON points (wk, wscore)"]) {
    try { await env.DB.prepare(q).run(); } catch (e) { /* already there */ }
  }
  SCHEMA_OK = true;
}
function wayscore(W) {
  W = W || {}; const km = W.km || {}; let tot = 0, green = 0, move = 0;
  for (const k in km) { tot += km[k]; if (k !== "drive") green += km[k]; if (k === "walk" || k === "bike" || k === "ebike") move += km[k]; }
  const g = tot > 0 ? Math.round(40 * green / tot) : 0, a = Math.min(5, (W.days || []).length) * 5;
  const m = Math.round(Math.min(15, move / 20 * 15));
  const c = Math.round(Math.min(20, (W.helps || 0) * 4 + (W.shares || 0) / 15 + (W.edits || 0) * 4 + (W.votes || 0) * 0.5));
  return { score: g + a + m + c, green: g, active: a, move: m, community: c };
}
function weekData(P) { let W = {}; try { W = JSON.parse(P.wsd || "{}"); } catch (e) { } return W.wk === thisWeek() ? W : { wk: thisWeek(), km: {}, days: [] }; }
async function todayPts(env, dev, kinds) {
  const r = await env.DB.prepare("SELECT COALESCE(SUM(pts), 0) AS n FROM ledger WHERE dev = ?1 AND day = ?2 AND kind IN (" + kinds.map((k) => "'" + k + "'").join(",") + ")").bind(dev, today()).first();
  return r ? r.n : 0;
}
// adds points (capped), updates totals, weekly score, streak and stats; returns what was actually added
async function award(env, dev, kind, pts, note, statFn, tripKm) {
  await ensureSchema(env);
  const P = await profile(env, dev), wk = thisWeek(), day = today();
  const W = weekData(P);
  if (kind === "trip") { if (!W.days.includes(day)) W.days.push(day); for (const k in tripKm || {}) W.km[k] = Math.round(((W.km[k] || 0) + tripKm[k]) * 100) / 100; }
  else if (kind === "share") W.shares = (W.shares || 0) + 1;
  else if (kind === "help") W.helps = (W.helps || 0) + 1;
  else if (kind === "edit") W.edits = (W.edits || 0) + 1;
  else if (kind === "vote") W.votes = (W.votes || 0) + 1;
  const ws = wayscore(W).score;
  pts = Math.max(0, Math.round(pts));
  const stats = JSON.parse(P.stats || "{}");
  if (statFn) statFn(stats);
  let streak = P.streak;
  if (kind === "trip") streak = P.lastday === day ? P.streak : P.lastday === day - 1 ? P.streak + 1 : 1;
  const lastday = kind === "trip" ? day : P.lastday;
  const week = (P.wk === wk ? P.week : 0) + pts;
  await env.DB.batch([
    env.DB.prepare("INSERT INTO points (dev, total, week, wk, nick, board, streak, lastday, stats, wsd, wscore) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9, ?10, ?11) ON CONFLICT(dev) DO UPDATE SET total = ?2, week = ?3, wk = ?4, streak = ?7, lastday = ?8, stats = ?9, wsd = ?10, wscore = ?11")
      .bind(dev, P.total + pts, week, wk, P.nick || "", P.board || 0, streak, lastday, JSON.stringify(stats), JSON.stringify(W), ws),
    env.DB.prepare("INSERT INTO ledger (dev, ts, day, kind, pts, note) VALUES (?1, ?2, ?3, ?4, ?5, ?6)").bind(dev, Date.now(), day, kind, pts, String(note || "").slice(0, 120)),
  ]);
  return pts;
}
function levelOf(total) {
  let i = 0; while (i + 1 < LEVELS.length && total >= LEVELS[i + 1][0]) i++;
  return { n: i + 1, name: LEVELS[i][1], from: LEVELS[i][0], next: LEVELS[i + 1] ? LEVELS[i + 1][0] : null, nextName: LEVELS[i + 1] ? LEVELS[i + 1][1] : null };
}
function badgesOf(st, streak) {
  const km = st.km || {}, B = [];
  const add = (id, name, ok, why) => B.push({ id, name, ok: !!ok, why });
  add("first", "First trip", (st.trips || 0) >= 1, "Finish a trip with directions");
  add("walk10", "10 km on foot", (km.walk || 0) >= 10, "Walk 10 km with directions");
  add("bike100", "100 km by bike", (km.bike || 0) + (km.ebike || 0) >= 100, "Ride 100 km with directions");
  add("transit25", "25 transit rides", (st.boards || 0) >= 25, "Board 25 buses or trains on your trips");
  add("sharer", "Ride sharer", (st.shares || 0) >= 60, "Share your bus or train position for an hour in total");
  add("helper", "Helped 10 riders", (st.helps || 0) >= 10, "10 riders caught a bus or train you shared");
  add("streak7", "7-day streak", streak >= 7 || (st.bestStreak || 0) >= 7, "Use directions 7 days in a row");
  add("mapper", "Mapper", (st.edits || 0) >= 5, "5 of your map fixes accepted");
  return B;
}

// moderator key: sent only in the X-Admin-Key header, compared in constant time, and ignored if shorter than 16 characters
function adminOk(req, env) {
  const want = String(env.ADMIN_KEY || ""), got = String(req.headers.get("X-Admin-Key") || "");
  if (want.length < 16 || got.length !== want.length) return false;
  let d = 0; for (let i = 0; i < want.length; i++) d |= want.charCodeAt(i) ^ got.charCodeAt(i);
  return d === 0;
}

const CROWD_MEMO = { t: 0, rows: null };   // per running copy of the server; cleared when a rider posts

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return new Response(null, { headers: cors(req, env) });
    const url = new URL(req.url), p = url.pathname.replace(/\/+$/, "");
    const admin = adminOk(req, env);
    try {
      if (p === "" || p === "/health") return json(req, env, { ok: true, name: "urbanavi-community" });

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
          else {
            const had = await env.DB.prepare("SELECT 1 FROM votes WHERE edit = ?1 AND dev = ?2").bind(id, b.dev).first();
            await env.DB.prepare("INSERT INTO votes (edit, dev, v, ts) VALUES (?1, ?2, ?3, ?4) ON CONFLICT(edit, dev) DO UPDATE SET v = ?3, ts = ?4").bind(id, b.dev, v, now).run();
            if (!had && (await todayPts(env, b.dev, ["vote"])) < VOTE_DAY_CAP) await award(env, b.dev, "vote", VOTE_PTS, id);
          }
        } else {
          if (!admin) return json(req, env, { error: "Moderator key required." }, 403);
          if (act === "delete") { await env.DB.batch([env.DB.prepare("DELETE FROM votes WHERE edit = ?1").bind(id), env.DB.prepare("DELETE FROM edits WHERE id = ?1").bind(id)]); return json(req, env, { ok: true, deleted: id }); }
          await env.DB.prepare("UPDATE edits SET mod = ?2, updated = ?3 WHERE id = ?1").bind(id, act === "approve" ? "approved" : "rejected", now).run();
        }
        await env.DB.prepare("UPDATE edits SET confirms = (SELECT COUNT(*) FROM votes WHERE edit = ?1 AND v = 1), reports = (SELECT COUNT(*) FROM votes WHERE edit = ?1 AND v = -1), updated = ?2 WHERE id = ?1").bind(id, now).run();
        const fin = await env.DB.prepare("SELECT * FROM edits WHERE id = ?1").bind(id).first();
        // points: the voter for helping review, the author once when the change goes live
        if (statusOf(r) !== "accepted" && statusOf(fin) === "accepted") {
          const done = await env.DB.prepare("SELECT 1 FROM ledger WHERE dev = ?1 AND kind = 'edit' AND note = ?2").bind(r.dev, id).first();
          if (!done) await award(env, r.dev, "edit", EDIT_PTS, id, (st) => (st.edits = (st.edits || 0) + 1));
        }
        return json(req, env, row(fin, null, null));
      }

      if (p === "/crowd" && req.method === "GET") {
        // Everyone polls this every 15 s, so each running copy of the server reuses its last answer for 8 s instead of
        // reading the database again, and each phone gets only the riders inside its map area (bbox).
        const now = Date.now();
        if (!CROWD_MEMO.rows || now - CROWD_MEMO.t > 8000) {
          const { results } = await env.DB.prepare("SELECT dev, x, y, line, name, dest, m, color, hd, spd, ts FROM crowd WHERE ts > ?1").bind(now - CROWD_TTL).all();
          for (const r of results) r.h = await handle(r.dev);
          CROWD_MEMO.rows = results; CROWD_MEMO.t = now;
        }
        const all = CROWD_MEMO.rows;
        const bb = (url.searchParams.get("bbox") || "").split(",").map(Number);
        const inBox = bb.length === 4 && bb.every(Number.isFinite) ? (r) => r.x >= bb[0] && r.x <= bb[2] && r.y >= bb[1] && r.y <= bb[3] : () => true;
        // the device id is never sent back: other riders get a short-lived handle only
        return json(req, env, { now, riders: all.filter(inBox).map((r) => ({ h: r.h, x: r.x, y: r.y, line: r.line, name: r.name, dest: r.dest, m: r.m, color: r.color, hd: r.hd, spd: r.spd, age: now - r.ts })) });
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
        // a point for each full minute of sharing (positions arrive every 15 s)
        const mark = await env.DB.prepare("INSERT INTO quota (dev, day, what, n) VALUES (?1, ?2, 'share-tick', 1) ON CONFLICT(dev, day, what) DO UPDATE SET n = n + 1 RETURNING n").bind(b.dev, Math.floor(now / 86400000)).first();
        let got = 0;
        if (mark && mark.n % 4 === 0 && (await todayPts(env, b.dev, ["share"])) < SHARE_DAY_CAP) got = await award(env, b.dev, "share", SHARE_PTS, s(b.line, 24), (st) => (st.shares = (st.shares || 0) + 1));
        return json(req, env, { ok: true, points: got });
      }
      m = p.match(/^\/crowd\/([A-Za-z0-9_-]{8,64})$/);
      if (m && req.method === "DELETE") {
        await env.DB.prepare("DELETE FROM crowd WHERE dev = ?1").bind(m[1]).run();
        return json(req, env, { ok: true });
      }
      /* ---------- points ---------- */
      if (p === "/points" && req.method === "GET") {
        const dev = url.searchParams.get("dev");
        if (!okId(dev)) return json(req, env, { error: "bad request" }, 400);
        await ensureSchema(env);
        const P = await profile(env, dev), st = JSON.parse(P.stats || "{}");
        const { results } = await env.DB.prepare("SELECT ts, kind, pts, note FROM ledger WHERE dev = ?1 ORDER BY ts DESC LIMIT 20").bind(dev).all();
        return json(req, env, { total: P.total, week: P.wk === thisWeek() ? P.week : 0, today: await todayPts(env, dev, ["trip", "share", "help", "helped", "edit", "vote"]),
          level: levelOf(P.total), streak: P.lastday >= today() - 1 ? P.streak : 0, stats: st, badges: badgesOf(st, P.streak), nick: P.nick || "", board: !!P.board, recent: results, wayscore: wayscore(weekData(P)) });
      }
      if (p === "/points/trip" && req.method === "POST") {
        const b = await req.json(), t = b.trip || {};
        if (!okId(b.dev) || typeof t.id !== "string" || !/^[A-Za-z0-9_-]{6,40}$/.test(t.id) || !Array.isArray(t.legs) || t.legs.length > 40) return json(req, env, { error: "bad request" }, 400);
        if (await env.DB.prepare("SELECT 1 FROM ledger WHERE dev = ?1 AND kind = 'trip' AND note = ?2").bind(b.dev, t.id).first()) return json(req, env, { error: "already counted" }, 409);
        const min = num(t.min, 1, 600) ? t.min : 0;
        let pts = 0, km = 0, green = false, car = false, boards = 0; const add = {};
        for (const L of t.legs) {
          if (!L || !PER_KM[L.mode] || !num(L.km, 0, 300)) continue;
          add[L.mode] = (add[L.mode] || 0) + L.km; km += L.km;
          if (L.mode === "transit") boards += num(L.boards, 0, 6) ? Math.round(L.boards) : 1;
          if (L.mode === "drive") car = true; else green = true;
        }
        // the whole trip has to be possible in the time it took
        if (km < 0.2 || !min) return json(req, env, { points: 0, why: "Trips under 200 m or without a time don't earn points." });
        for (const k in add) { const lmin = add[k] / MAX_KMH[k] * 60; if (k !== "transit" && lmin > min * 1.05) return json(req, env, { points: 0, why: "That trip was faster than " + k + " allows." }); }
        if (km / (min / 60) > (car ? 140 : add.transit ? 110 : add.ebike ? 50 : add.bike ? 40 : 9)) return json(req, env, { points: 0, why: "That trip was too fast to count." });
        for (const k in add) pts += add[k] * PER_KM[k];
        pts += boards * BOARD_PTS;
        if (green && (add.transit || 0) > 0 && ((add.walk || 0) + (add.bike || 0) + (add.ebike || 0)) > 0.2) pts *= COMBO;   // transit plus walking or biking
        pts = Math.min(TRIP_CAP, pts, Math.max(0, DAY_CAP - (await todayPts(env, b.dev, ["trip"]))));
        const P0 = await profile(env, b.dev), firstToday = P0.lastday !== today();
        if (firstToday && pts > 0) pts += Math.min(7, P0.lastday === today() - 1 ? P0.streak + 1 : 1) * 2;   // streak bonus once a day
        const got = await award(env, b.dev, "trip", pts, t.id, (st) => {
          st.trips = (st.trips || 0) + 1; st.boards = (st.boards || 0) + boards; st.km = st.km || {};
          for (const k in add) st.km[k] = Math.round(((st.km[k] || 0) + add[k]) * 10) / 10;
          st.bestStreak = Math.max(st.bestStreak || 0, P0.lastday === today() - 1 ? P0.streak + 1 : 1);
        }, add);
        const P = await profile(env, b.dev);
        return json(req, env, { points: got, total: P.total, level: levelOf(P.total), wayscore: wayscore(weekData(P)) });
      }
      if (p === "/crowd/used" && req.method === "POST") {
        // a rider caught a bus or train they saw from another rider's shared position: both earn points
        const b = await req.json(), now = Date.now();
        if (!okId(b.dev) || typeof b.h !== "string" || !/^[a-f0-9]{12}$/.test(b.h) || typeof b.line !== "string") return json(req, env, { error: "bad request" }, 400);
        const { results } = await env.DB.prepare("SELECT dev, line FROM crowd WHERE ts > ?1").bind(now - 20 * 60000).all();
        let helper = null;
        for (const r of results) if ((await handle(r.dev)) === b.h && r.line === b.line.slice(0, 24)) helper = r.dev;
        if (!helper || helper === b.dev) return json(req, env, { points: 0 });
        const seen = await env.DB.prepare("SELECT ts FROM helps WHERE helper = ?1 AND rider = ?2 AND line = ?3").bind(helper, b.dev, b.line.slice(0, 24)).first();
        if (seen && now - seen.ts < 6 * 3600000) return json(req, env, { points: 0 });
        if (await limited(env, b.dev, "help-given", HELP_DAY_CAP)) return json(req, env, { points: 0 });
        await env.DB.prepare("INSERT INTO helps (helper, rider, line, ts) VALUES (?1, ?2, ?3, ?4) ON CONFLICT(helper, rider, line) DO UPDATE SET ts = ?4").bind(helper, b.dev, b.line.slice(0, 24), now).run();
        await award(env, helper, "help", HELP_PTS, b.line.slice(0, 24), (st) => (st.helps = (st.helps || 0) + 1));
        const got = await award(env, b.dev, "helped", HELPED_PTS, b.line.slice(0, 24));
        return json(req, env, { points: got });
      }
      if (p === "/points/nick" && req.method === "POST") {
        const b = await req.json();
        if (!okId(b.dev)) return json(req, env, { error: "bad request" }, 400);
        const nick = typeof b.nick === "string" ? b.nick.replace(/[^\p{L}\p{N} ._-]/gu, "").trim().slice(0, 20) : "";
        await ensureSchema(env);
        const P = await profile(env, b.dev);
        await env.DB.prepare("INSERT INTO points (dev, total, week, wk, nick, board, streak, lastday, stats) VALUES (?1, ?2, ?3, ?4, ?5, ?6, ?7, ?8, ?9) ON CONFLICT(dev) DO UPDATE SET nick = ?5, board = ?6")
          .bind(b.dev, P.total, P.week, P.wk, nick, b.board && nick ? 1 : 0, P.streak, P.lastday, P.stats || "{}").run();
        return json(req, env, { ok: true, nick, board: !!(b.board && nick) });
      }
      if (p === "/leaderboard" && req.method === "GET") {
        // ranked by Wayscore (how smart the trips were); ?by=points ranks by weekly Citypoints instead
        await ensureSchema(env);
        const byPts = url.searchParams.get("by") === "points";
        const { results } = await env.DB.prepare("SELECT nick, week, wscore FROM points WHERE board = 1 AND wk = ?1 AND (week > 0 OR wscore > 0) ORDER BY " + (byPts ? "week DESC, wscore DESC" : "wscore DESC, week DESC") + " LIMIT 20").bind(thisWeek()).all();
        return json(req, env, { week: thisWeek(), by: byPts ? "points" : "wayscore", top: results });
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
