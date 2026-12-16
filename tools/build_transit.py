"""Build transit.json (Metrorail, Metrobus, MARC, VRE, other local buses) from OpenStreetMap public-transport route relations.
Usage: python3 -I build_transit.py in.pbf network.json transit.json
Frequencies and travel times are estimates (typical headways by mode, speed by mode), not a timetable."""
import heapq, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_network import blocks, fields, packed, zz, R
from region_cfg import CFG, COS0

NETWORKS = {"Washington Metro": 0, "MARC": 1, "Virginia Railway Express": 2, "WMATA Metrobus": 3,
            "Ride On": 4, "TheBus": 4, "Fairfax Connector": 4, "Arlington Transit": 4, "DASH": 4, "Amtrak": 5}
# Baltimore (MDOT MTA core services) are matched by route type and operator, see mode_of()
SHORT_NET = {"Ride On": "Ride On", "TheBus": "TheBus", "Fairfax Connector": "Fairfax Connector", "Arlington Transit": "ART", "Flash": "Flash", "Charm City Circulator": "Charm City Circulator", "Regional Transit Authority of Central Maryland": "RTA"}
# mode table: name, bike rule (from each operator's own pages), headways in minutes for
# [weekday peak, weekday midday, weekday evening/early, weekend], service hours [open, close] (24h clock), days
MODES = [
    {"id": "metro", "name": "Metrorail", "short": "Metro", "hw": [6, 8, 10, 10], "hrs": [5, 24], "wkd": [7, 24], "days": "daily", "speed": 17.0, "dwell": 25, "board": 120, "alight": 90,
     "bike": "Bikes are allowed on Metrorail. Use the elevator and the wide fare gate, and board through the front or rear doors of a car (up to four bikes per car, two at each end). Metro can limit bikes when trains are crowded or during special events. Don't ride in stations or on platforms. Bike size limit 80 x 48 x 22 in.",
     "src": "https://www.wmata.com/ride/guides/bikes.html"},
    {"id": "marc", "name": "MARC Train", "short": "MARC", "hw": [45, 120, 120, 120], "hrs": [5, 22], "wkd": [7, 21], "days": "weekdays", "speed": 22.0, "dwell": 45, "board": 180, "alight": 120,
     "bike": "Full-size and folding bikes are allowed on all MARC lines, and e-bikes too (no charging on board). MARC IV cars have no racks: bring two bungee cords, one bike per side of the aisle. Older cars have racks (no bungees). If the racks are full, wait for the next train. Conductors can't help you load.",
     "src": "https://www.mta.maryland.gov/MARCbikes"},
    {"id": "vre", "name": "Virginia Railway Express", "short": "VRE", "hw": [35, 240, 240, 240], "hrs": [5, 19], "wkd": [0, 0], "days": "weekdays", "speed": 22.0, "dwell": 45, "board": 180, "alight": 120,
     "bike": "Full-size and collapsible bikes are allowed on all VRE trains. Strap yours to the south-end bench seats with a bungee cord. Bikes board last and get priority on that bench. Ask the conductor if unsure. E-bikes aren't mentioned in VRE's policy, so confirm with VRE.",
     "src": "https://www.vre.org/about/onboard-policies/"},
    {"id": "bus", "name": "Metrobus", "short": "Bus", "hw": [15, 20, 30, 30], "hrs": [5, 25], "wkd": [5, 25], "days": "daily", "speed": 8.0, "dwell": 18, "board": 45, "alight": 30,
     "bike": "Every Metrobus has a front rack that holds two bikes, at no extra charge. Wait for the bus to stop and for the driver to see you, load the bike, and tell the driver when you'll get off. If the front trough is full, use the rear trough. If both are full, wait for the next bus. Bikes up to 80 in long fit.",
     "src": "https://www.wmata.com/ride/guides/bikes/bikes-on-bus.html"},
    {"id": "local", "name": "Other local buses", "short": "Bus", "hw": [20, 30, 30, 40], "hrs": [5.5, 24], "wkd": [6, 24], "days": "daily", "speed": 8.0, "dwell": 18, "board": 45, "alight": 30,
     "bike": "Rackfinder doesn't have checked bike rules for this operator (Ride On, TheBus, Fairfax Connector or ART), so it only uses these buses for walking trips.",
     "src": "", "bikeOk": False},
]
MODES += [
    {"id": "amtrak", "name": "Amtrak", "short": "Amtrak", "hw": [40, 60, 60, 60], "hrs": [4.5, 23.5], "wkd": [5, 23.5], "days": "daily", "speed": 30.0, "dwell": 90, "board": 600, "alight": 180,
     "bike": "Full-size bikes ride on Northeast trains only with a bike reservation made with your ticket, and a fee may apply. Look for cars with a Bike Friendly sticker and arrive 30 minutes early. Not every train has bike space, and when it's sold out the bike can't board.",
     "src": "https://www.amtrak.com/bikes"},
    {"id": "bsub", "name": "Baltimore Metro SubwayLink", "short": "Metro", "hw": [8, 11, 15, 15], "hrs": [5, 24], "wkd": [6, 24], "days": "daily", "speed": 15.0, "dwell": 25, "board": 120, "alight": 90,
     "bike": "Bikes are allowed on Metro SubwayLink except on crowded trains. One bike per person, and no cargo, tandem or trailer bikes.", "src": "https://www.mta.maryland.gov/bike"},
    {"id": "blr", "name": "Baltimore Light RailLink", "short": "Light Rail", "hw": [15, 20, 20, 20], "hrs": [5, 24], "wkd": [6, 24], "days": "daily", "speed": 9.0, "dwell": 25, "board": 90, "alight": 60,
     "bike": "Bikes are allowed on Light RailLink except on crowded trains. One bike per person, and no cargo, tandem or trailer bikes.", "src": "https://www.mta.maryland.gov/bike"},
    {"id": "bbus", "name": "MTA Maryland bus", "short": "Bus", "hw": [15, 20, 30, 30], "hrs": [5, 25], "wkd": [5, 25], "days": "daily", "speed": 7.5, "dwell": 18, "board": 45, "alight": 30,
     "bike": "MTA local buses carry two bikes on a front rack. Bikes aren't allowed inside the bus.", "src": "https://www.mta.maryland.gov/bike"},
]
# Other cities: modes by route type. Frequencies are typical big-city values; bike rules aren't checked yet, so riders are told to check.
GENERIC = CFG["id"] != "dc"
if GENERIC:
    _chk = "Bike rules for this city's transit aren't checked in Rackfinder yet. Most US systems carry bikes with limits (rush hours, crowded vehicles, racks on buses); check the operator's rules before you ride."
    MODES = [
        {"id": "rail", "name": "Subway and rapid transit", "short": "Subway", "hw": [5, 8, 10, 10], "hrs": [5, 25], "wkd": [6, 25], "days": "daily", "speed": 15.0, "dwell": 25, "board": 120, "alight": 90, "bike": _chk, "src": ""},
        {"id": "lrail", "name": "Light rail and streetcar", "short": "Light Rail", "hw": [10, 12, 15, 15], "hrs": [5, 24], "wkd": [6, 24], "days": "daily", "speed": 9.0, "dwell": 20, "board": 90, "alight": 60, "bike": _chk, "src": ""},
        {"id": "train", "name": "Commuter rail", "short": "Train", "hw": [30, 60, 60, 60], "hrs": [5, 24], "wkd": [6, 24], "days": "daily", "speed": 22.0, "dwell": 45, "board": 180, "alight": 120, "bike": _chk, "src": ""},
        {"id": "cbus", "name": "Bus", "short": "Bus", "hw": [12, 15, 20, 30], "hrs": [5, 25], "wkd": [6, 25], "days": "daily", "speed": 7.5, "dwell": 18, "board": 45, "alight": 30, "bike": _chk, "src": ""},
        {"id": "ferry", "name": "Ferry", "short": "Ferry", "hw": [30, 30, 45, 45], "hrs": [6, 22], "wkd": [7, 22], "days": "daily", "speed": 7.0, "dwell": 120, "board": 300, "alight": 120, "bike": _chk, "src": ""},
    ]
    def _gmode_of(t):
        rt = t.get("route"); op = (t.get("operator", "") + " " + t.get("network", "")).lower()
        if "amtrak" in op: return None
        if rt in ("subway", "monorail") or (rt == "light_rail" and "rapid" in op): return 0
        if rt in ("light_rail", "tram"): return 1
        if rt == "train": return 2
        if rt in ("bus", "trolleybus"): return 3
        if rt == "ferry": return 4
        return None
for _m in MODES: _m.setdefault("bikeOk", True)
MODE_IX = {m["id"]: i for i, m in enumerate(MODES)}
def mode_of(t):
    """mode index for a route relation, or None"""
    if GENERIC: return _gmode_of(t)
    net, rt, op = t.get("network", ""), t.get("route"), (t.get("operator", "") + " " + t.get("network", "")).lower()
    if net in NETWORKS: return NETWORKS[net]
    if net == "Baltimore Metro SubwayLink": return MODE_IX["bsub"]
    if net == "Baltimore Light RailLink": return MODE_IX["blr"]
    if net in ("BaltimoreLink", "MTA Express BusLink"): return MODE_IX["bbus"]
    if net in ("Flash", "Charm City Circulator", "RTA", "Regional Transit Authority of Central Maryland", "TransIT", "Baltimore County Loop"): return MODE_IX["local"]
    if "maryland transit" in op or "mdot mta" in op or net in ("MTA Maryland", "MDOT MTA"):
        if "commuter" in op: return None
        if rt == "subway": return MODE_IX["bsub"]
        if rt in ("light_rail", "tram"): return MODE_IX["blr"]
        if rt == "bus": return MODE_IX["bbus"]
    return None
METRO_COLOR = {"Red": "#BF0D3E", "Orange": "#ED8B00", "Blue": "#009CDE", "Silver": "#919D9D", "Green": "#00B140", "Yellow": "#FFD100"}

def rdp(pts, eps):
    if len(pts) < 3: return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True; st = [(0, len(pts) - 1)]
    while st:
        a, b = st.pop(); ax, ay = pts[a]; bx, by = pts[b]; dx, dy = bx - ax, by - ay; L = math.hypot(dx, dy) or 1e-9
        md = -1; mi = -1
        for i in range(a + 1, b):
            d = abs(dy * (pts[i][0] - ax) - dx * (pts[i][1] - ay)) / L
            if d > md: md = d; mi = i
        if md > eps: keep[mi] = True; st.append((a, mi)); st.append((mi, b))
    return [p for p, k in zip(pts, keep) if k]

def norm(s):
    s = (s or "").lower().replace("metro station", "").replace("station", "")
    return " ".join("".join(ch if ch.isalnum() else " " for ch in s).split())

def main(src, netfile, out):
    nodes = {}; ntags = {}; nref = {}; ways = {}; rels = []
    for btype, raw in blocks(src):
        if btype != "OSMData": continue
        strings = []; groups = []; gran = 100; lat_off = 0; lon_off = 0
        for f, w, v in fields(raw):
            if f == 1: strings = [bytes(s).decode("utf-8", "replace") for ff, ww, s in fields(v) if ff == 1]
            elif f == 2: groups.append(v)
            elif f == 17: gran = v
            elif f == 19: lat_off = v
            elif f == 20: lon_off = v
        for g in groups:
            for f, w, v in fields(g):
                if f == 2:
                    ids = lats = lons = kv = None
                    for ff, ww, vv in fields(v):
                        if ff == 1: ids = packed(vv)
                        elif ff == 8: lats = packed(vv)
                        elif ff == 9: lons = packed(vv)
                        elif ff == 10: kv = packed(vv)
                    nid = la = lo = 0; p = 0
                    for a, b, c in zip(ids, lats, lons):
                        nid += zz(a); la += zz(b); lo += zz(c)
                        lat = (lat_off + gran * la) * 1e-9 * math.pi / 180; lon = (lon_off + gran * lo) * 1e-9 * math.pi / 180
                        nodes[nid] = (lon * R, R * math.log(math.tan(math.pi / 4 + lat / 2)))
                        if kv:
                            t = {}
                            while p < len(kv) and kv[p] != 0:
                                t[strings[kv[p]]] = strings[kv[p + 1]]; p += 2
                            p += 1
                            if t.get("name") and (t.get("public_transport") or t.get("railway") or t.get("highway") == "bus_stop"):
                                rail = bool(t.get("railway")) or t.get("public_transport") == "station" or t.get("subway") == "yes" or t.get("train") == "yes"
                                ntags[nid] = (t["name"], "r" if rail else "b")
                                if not rail and t.get("ref", "").isdigit() and len(t["ref"]) == 7: nref[nid] = t["ref"]
                elif f == 3:
                    wid = 0; refs = []
                    for ff, ww, vv in fields(v):
                        if ff == 1: wid = vv
                        elif ff == 8: refs = packed(vv)
                    r = []; cur = 0
                    for d in refs: cur += zz(d); r.append(cur)
                    ways[wid] = r
                elif f == 4:
                    rid = 0; keys = []; vals = []; roles = []; mem = []; types = []
                    for ff, ww, vv in fields(v):
                        if ff == 1: rid = vv
                        elif ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: roles = packed(vv)
                        elif ff == 9: mem = packed(vv)
                        elif ff == 10: types = packed(vv)
                    t = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                    if t.get("type") == "route" and t.get("route") in ("subway", "train", "bus", "light_rail", "tram", "trolleybus", "monorail", "ferry") and mode_of(t) is not None:
                        m = []; cur = 0
                        for d, ro, ty in zip(mem, roles, types):
                            cur += zz(d); m.append((cur, ty, strings[ro]))
                        rels.append((t, m))
    print("route relations kept:", len(rels))
    tgrid = {}
    for nid, (nm, kd) in ntags.items():
        if nid in nodes: tgrid.setdefault((kd, int(nodes[nid][0] // 300), int(nodes[nid][1] // 300)), []).append((nid, nm))
    def near_name(x, y, kd, rad):
        best = None; bd = rad
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for nid, nm in tgrid.get((kd, int(x // 300) + dx, int(y // 300) + dy), ()):
                    d = math.hypot(nodes[nid][0] - x, nodes[nid][1] - y) * COS0
                    if d < bd: bd = d; best = nm
        return best
    net = json.load(open(netfile)); NX = net["nodes"][0::2]; NY = net["nodes"][1::2]
    cell = {}
    for x, y in zip(NX, NY): cell.setdefault((int(x // 300), int(y // 300)), []).append((x, y))
    def covered(x, y):
        cx, cy = int(x // 300), int(y // 300)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for px, py in cell.get((cx + dx, cy + dy), ()):
                    if (px - x) ** 2 + (py - y) ** 2 < 250 ** 2 / 0.6: return True
        return False

    stations = []; sgrid = {}
    ALIAS = {"Washington Union Station": "Union Station", "L'Enfant": "L'Enfant Plaza", "Washington Union": "Union Station"}
    def station_for(name, x, y, cls):
        name = ALIAS.get(name, name)
        rad = 450 if cls == 0 else 80
        key = norm(name); cx, cy = int(x // 500), int(y // 500)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for si in sgrid.get((cls, cx + dx, cy + dy), ()):
                    s = stations[si]; d = math.hypot(s[0] - x, s[1] - y) * COS0
                    if s[3] == cls and ((d < rad and norm(s[2]) == key) or d < (25 if cls else 60)): return si
        stations.append([x, y, name, cls]); si = len(stations) - 1
        sgrid.setdefault((cls, cx, cy), []).append(si); return si

    patterns = []; skipped = 0
    for t, m in rels:
        mode = mode_of(t); M = MODES[mode]; rail = M["id"] in ("metro", "marc", "vre", "amtrak", "bsub", "blr", "rail", "lrail", "train", "ferry")
        stops = []
        for mid, ty, role in m:
            if ty == 0 and role.startswith("stop") and mid in nodes: stops.append(mid)
        if len(stops) < 2:
            stops = [mid for mid, ty, role in m if ty == 0 and role.startswith("platform") and mid in nodes]
        wl = [mid for mid, ty, role in m if ty == 1 and mid in ways]
        # graph from the relation's own ways
        adj = {}
        for w in wl:
            r = [n for n in ways[w] if n in nodes]
            for a, b in zip(r, r[1:]):
                d = math.hypot(nodes[a][0] - nodes[b][0], nodes[a][1] - nodes[b][1])
                adj.setdefault(a, []).append((b, d)); adj.setdefault(b, []).append((a, d))
        keys = list(adj.keys())
        def nearest(n):
            x, y = nodes[n]; best = None; bd = 1e18
            for k in keys:
                d = (nodes[k][0] - x) ** 2 + (nodes[k][1] - y) ** 2
                if d < bd: bd = d; best = k
            return best, bd ** 0.5
        def path(a, b):
            dist = {a: 0}; prev = {}; h = [(0, a)]
            while h:
                d, u = heapq.heappop(h)
                if u == b: break
                if d > dist.get(u, 1e18): continue
                for v, w in adj.get(u, ()):
                    nd = d + w
                    if nd < dist.get(v, 1e18): dist[v] = nd; prev[v] = u; heapq.heappush(h, (nd, v))
            if b not in dist: return None
            out_ = [b]
            while out_[-1] != a: out_.append(prev[out_[-1]])
            return out_[::-1]
        # keep only stops inside the street network's coverage, split into contiguous runs
        runs = []; cur = []
        for s in stops:
            if covered(*nodes[s]): cur.append(s)
            else:
                if len(cur) >= 2: runs.append(cur)
                cur = []
        if len(cur) >= 2: runs.append(cur)
        if not runs: skipped += 1; continue
        ref = t.get("ref") or ""; name = t.get("name") or ""
        if GENERIC:
            netn = t.get("network") or t.get("operator") or ""
            if M["id"] == "cbus": line = ((netn + " ") if netn and len(netn) < 22 else "") + (ref or name.split(":")[0].strip()); color = t.get("colour") or "#5b6b7a"
            else: line = (name.split(":")[0].split("=>")[0].strip() or (M["short"] + " " + ref)); color = t.get("colour") or {"rail": "#2a5bd7", "lrail": "#1f8a70", "train": "#6b3fa0", "ferry": "#1b6f9e"}[M["id"]]
            label = line
        elif mode == 0:
            line = name.replace("WMATA ", "").split(":")[0].strip(); color = t.get("colour") or METRO_COLOR.get(line.split(" ")[0], "#666666"); label = line
        elif mode == 3:
            line = "Metrobus " + ref; color = "#5b6b7a"; label = line
        elif M["id"] == "bbus":
            line = "MTA " + ref; color = t.get("colour") or "#3f5f8a"; label = line
        elif M["id"] in ("bsub", "blr"):
            line = M["name"].replace("Baltimore ", ""); color = t.get("colour") or ("#0a8a4a" if M["id"] == "bsub" else "#1f5fae"); label = line
        elif mode == 4:
            line = SHORT_NET.get(t["network"], t["network"]) + " " + ref; color = "#2f7f86"; label = line
        else:
            line = name.split(":")[0].strip(); color = t.get("colour") or "#444444"; label = line
        to = t.get("to") or (name.split("=>")[-1].split("→")[-1].strip() if ("=>" in name or "→" in name) else "")
        for run in runs:
            pts_all = []; gi = []; cum = [0]; ids = []
            segs_ok = True
            for i, s in enumerate(run):
                gi.append(len(pts_all))
                if i == len(run) - 1:
                    pts_all.append(nodes[s]); break
                a, da = nearest(s); b, db = nearest(run[i + 1])
                pth = path(a, b) if (a is not None and b is not None and a != b) else None
                seg = [nodes[s]] + ([nodes[n] for n in pth] if pth else []) + [nodes[run[i + 1]]]
                seg = rdp(seg, 2.5)
                pts_all.extend(seg[:-1])
            # travel time
            L = [0.0]
            for i in range(1, len(run)):
                a, b = gi[i - 1], gi[i]
                d = sum(math.hypot(pts_all[k + 1][0] - pts_all[k][0], pts_all[k + 1][1] - pts_all[k][1]) for k in range(a, b)) * COS0
                cum.append(cum[-1] + d / M["speed"] + M["dwell"]); L.append(L[-1] + d)
            def sname(s):
                if s in ntags: return ntags[s][0]
                return near_name(nodes[s][0], nodes[s][1], "r" if rail else "b", 250 if rail else 60) or near_name(nodes[s][0], nodes[s][1], "r" if rail else "b", 500) or ("Station" if rail else "Stop")
            snames = [sname(s) for s in run]
            st_idx = [station_for(snames[i], nodes[s][0], nodes[s][1], 0 if rail else 1) for i, s in enumerate(run)]
            for i, s in enumerate(run):
                if s in nref and len(stations[st_idx[i]]) == 4: stations[st_idx[i]].append(nref[s])
            if len(set(st_idx)) < 2: continue
            # last stop to previous is the last time
            tail = run[-1]
            patterns.append({"m": mode, "n": label, "r": ref, "c": color, "to": to or snames[-1], "s": st_idx, "t": [round(x) for x in cum],
                             "gi": gi, "g": [round(c, 1) for p in pts_all for c in p]})
    # shorten: drop stations that no pattern uses
    used = sorted({s for p in patterns for s in p["s"]}); remap = {o: i for i, o in enumerate(used)}
    for p in patterns: p["s"] = [remap[s] for s in p["s"]]
    st_out = [[round(stations[o][0], 1), round(stations[o][1], 1), stations[o][2], stations[o][3]] + stations[o][4:5] for o in used]
    o = {"modes": MODES, "stops": st_out, "patterns": patterns}
    with open(out, "w", encoding="utf-8") as fh:
        fh.write('{"modes":' + json.dumps(MODES, separators=(",", ":"), ensure_ascii=False) + ',\n"stops":' + json.dumps(st_out, separators=(",", ":"), ensure_ascii=False) +
                 ',\n"patterns":[\n' + ",\n".join(json.dumps(p, separators=(",", ":"), ensure_ascii=False) for p in patterns) + "]}\n")
    from collections import Counter
    print("patterns", len(patterns), Counter(MODES[p["m"]]["id"] for p in patterns), "stations", len(st_out), "skipped", skipped, os.path.getsize(out), "bytes")

if __name__ == "__main__":
    main(*sys.argv[1:4])
