"""transit.json from the agencies' official GTFS timetables (instead of OpenStreetMap route relations).
Usage: RF_REGION=regions/<id>.json python3 -E -s build_gtfs.py network.json transit.json feed1.zip [feed2.zip ...]

What comes from the timetables:
  - every route pattern (each distinct sequence of stops) that runs at least MIN_TRIPS times on a weekday, Saturday or Sunday
  - real travel times between stops (from the pattern's typical trip)
  - how often each pattern runs: "h" = [peak, midday, evening, Saturday, Sunday] minutes between trips (0 = no service),
    "sp" = [weekday first, last, Saturday first, last, Sunday first, last] departure hours (can pass 24)
  - the fare, when the feed has fare_attributes.txt ("f", dollars per boarding; transfers not counted)
  - the shape of the line from shapes.txt, or straight lines between stops when there's none
Same output format as build_transit.py, so the app needs nothing else."""
import csv, datetime, io, json, math, os, sys, zipfile
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from region_cfg import CFG, COS0
from build_transit import MODES as DC_MODES, rdp, norm

R = 6378137.0
MIN_TRIPS = 3
DC = CFG["id"] == "dc"
X0, Y0, X1, Y1 = None, None, None, None

def mx(lon): return math.radians(lon) * R
def my(lat): return R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))

_chk = "Bike rules for this city's transit aren't checked in Rackfinder yet. Most US systems carry bikes with limits (rush hours, crowded vehicles, racks on buses); check the operator's rules before you ride."
GEN_MODES = [
    {"id": "rail", "name": "Subway and rapid transit", "short": "Subway", "hw": [5, 8, 10, 10], "hrs": [5, 25], "wkd": [6, 25], "days": "daily", "speed": 15.0, "dwell": 25, "board": 120, "alight": 90, "bike": _chk, "src": ""},
    {"id": "lrail", "name": "Light rail and streetcar", "short": "Light Rail", "hw": [10, 12, 15, 15], "hrs": [5, 24], "wkd": [6, 24], "days": "daily", "speed": 9.0, "dwell": 20, "board": 90, "alight": 60, "bike": _chk, "src": ""},
    {"id": "train", "name": "Commuter rail", "short": "Train", "hw": [30, 60, 60, 60], "hrs": [5, 24], "wkd": [6, 24], "days": "daily", "speed": 22.0, "dwell": 45, "board": 180, "alight": 120, "bike": _chk, "src": ""},
    {"id": "cbus", "name": "Bus", "short": "Bus", "hw": [12, 15, 20, 30], "hrs": [5, 25], "wkd": [6, 25], "days": "daily", "speed": 7.5, "dwell": 18, "board": 45, "alight": 30, "bike": _chk, "src": ""},
    {"id": "ferry", "name": "Ferry", "short": "Ferry", "hw": [30, 30, 45, 45], "hrs": [6, 22], "wkd": [7, 22], "days": "daily", "speed": 7.0, "dwell": 120, "board": 300, "alight": 120, "bike": _chk, "src": ""},
]
MODES = DC_MODES if DC else GEN_MODES
for _m in MODES: _m.setdefault("bikeOk", True)
MID = {m["id"]: i for i, m in enumerate(MODES)}

def gen_mode(rt):
    rt = int(rt or 3)
    if rt in (1, 12) or 400 <= rt < 500: return MID["rail"]
    if rt in (0, 5, 6, 7) or 900 <= rt < 1000: return MID["lrail"]
    if rt == 2 or 100 <= rt < 200: return MID["train"]
    if rt in (4,) or 1000 <= rt < 1300: return MID["ferry"]
    return MID["cbus"]

def dc_mode(rt, agency):
    a = agency.lower(); rt = int(rt or 3)
    if "amtrak" in a: return MID["amtrak"]
    if "marc" in a or ("maryland" in a and rt == 2): return MID["marc"]
    if "virginia railway" in a or a.startswith("vre"): return MID["vre"]
    if "wmata" in a or "metro" in a and "washington" in a:
        return MID["metro"] if rt in (1, 2) or 400 <= rt < 500 else MID["bus"]
    if "maryland" in a or "mta" in a:
        if rt == 1: return MID["bsub"]
        if rt == 0: return MID["blr"]
        return MID["bbus"]
    return MID["local"]

def read_csv(z, name):
    if name not in z.namelist(): return
    with z.open(name) as fh:
        for row in csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig", newline="")):
            yield {k.strip(): (v or "").strip() for k, v in row.items() if k}

def secs(t):
    try:
        h, m, s = t.split(":"); return int(h) * 3600 + int(m) * 60 + int(s)
    except ValueError:
        return None

def service_days(z):
    """service_ids running on a typical weekday, Saturday and Sunday in the next weeks"""
    cal = list(read_csv(z, "calendar.txt")); ex = defaultdict(dict)
    for r in read_csv(z, "calendar_dates.txt"): ex[r["date"]][r["service_id"]] = r["exception_type"]
    dates = set(ex.keys()) | {r["start_date"] for r in cal} | {r["end_date"] for r in cal}
    if not dates: return {}, {}, {}
    today = datetime.date.today()
    lo = min(datetime.date(int(d[:4]), int(d[4:6]), int(d[6:])) for d in dates)
    start = max(today, lo)
    out = {}
    WD = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    def active(day):
        ds = day.strftime("%Y%m%d"); s = set()
        for r in cal:
            if r["start_date"] <= ds <= r["end_date"] and r.get(WD[day.weekday()]) == "1": s.add(r["service_id"])
        for sid, typ in ex.get(ds, {}).items():
            if typ == "1": s.add(sid)
            elif typ == "2": s.discard(sid)
        return s
    # pick the busiest Tuesday/Wednesday, Saturday and Sunday in the next five weeks (skips holidays)
    best = {}
    for k in range(35):
        d = start + datetime.timedelta(days=k); wd = d.weekday()
        kind = "wk" if wd in (1, 2) else "sat" if wd == 5 else "sun" if wd == 6 else None
        if not kind: continue
        s = active(d)
        if len(s) > len(best.get(kind, ())): best[kind] = s
    return best.get("wk", set()), best.get("sat", set()), best.get("sun", set())

def covered_fn(netfile):
    net = json.load(open(netfile)); NX = net["nodes"][0::2]; NY = net["nodes"][1::2]; cell = set()
    for x, y in zip(NX, NY): cell.add((int(x // 300), int(y // 300)))
    def covered(x, y):
        cx, cy = int(x // 300), int(y // 300)
        return any((cx + a, cy + b) in cell for a in (-1, 0, 1) for b in (-1, 0, 1))
    return covered

def shape_slice(shp, pts):
    """cut a shape into pieces between consecutive stops (stop points in order)"""
    if not shp: return None
    out = [0]; k = 0
    for (x, y) in pts[1:]:
        best = None; bd = 1e18
        for j in range(k, len(shp)):
            d = (shp[j][0] - x) ** 2 + (shp[j][1] - y) ** 2
            if d < bd: bd = d; best = j
            if d > bd * 9 + 4e6 and best is not None and j > best + 50: break
        if best is None or bd > (300 / COS0) ** 2: return None
        k = best; out.append(best)
    return out

def main(netfile, outfile, feeds):
    global X0, Y0, X1, Y1
    b = CFG["bbox"]; X0, Y0, X1, Y1 = mx(b[0]), my(b[1]), mx(b[2]), my(b[3])
    covered = covered_fn(netfile)
    stations = []; sgrid = {}; skey = {}
    def station(name, x, y, cls, key):
        if key in skey: return skey[key]
        cx, cy = int(x // 500), int(y // 500); rad = 450 if cls == 0 else 25
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for si in sgrid.get((cls, cx + dx, cy + dy), ()):
                    s = stations[si]; d = math.hypot(s[0] - x, s[1] - y) * COS0
                    if (cls == 0 and d < rad and norm(s[2]) == norm(name)) or d < (60 if cls == 0 else 15):
                        skey[key] = si; return si
        stations.append([x, y, name, cls]); si = len(stations) - 1
        sgrid.setdefault((cls, cx, cy), []).append(si); skey[key] = si; return si
    patterns = []
    for feed in feeds:
        z = zipfile.ZipFile(feed); tag = os.path.basename(feed)
        agencies = {r.get("agency_id", ""): r.get("agency_name", "") for r in read_csv(z, "agency.txt")}
        a0 = next(iter(agencies.values()), tag)
        routes = {}
        for r in read_csv(z, "routes.txt"):
            ag = agencies.get(r.get("agency_id", ""), a0)
            m = dc_mode(r.get("route_type"), ag) if DC else gen_mode(r.get("route_type"))
            routes[r["route_id"]] = (m, r.get("route_short_name") or "", r.get("route_long_name") or "", r.get("route_color") or "", ag)
        wk, sat, sun = service_days(z)
        trips = {}
        for r in read_csv(z, "trips.txt"):
            sid = r["service_id"]; days = (sid in wk, sid in sat, sid in sun)
            if any(days) and r["route_id"] in routes: trips[r["trip_id"]] = (r["route_id"], days, r.get("trip_headsign", ""), r.get("shape_id", ""), r.get("direction_id", ""))
        stops = {}
        for r in read_csv(z, "stops.txt"):
            try: lat, lon = float(r["stop_lat"]), float(r["stop_lon"])
            except (ValueError, KeyError): continue
            stops[r["stop_id"]] = (mx(lon), my(lat), r.get("stop_name", ""), r.get("parent_station", ""), r.get("location_type", "0"))
        # stop times: one pass, compact
        st = defaultdict(list)
        for r in read_csv(z, "stop_times.txt"):
            if r["trip_id"] not in trips: continue
            t = secs(r.get("departure_time") or r.get("arrival_time") or "")
            if t is None: continue
            st[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"], t))
        freq = defaultdict(list)
        for r in read_csv(z, "frequencies.txt"):
            freq[r["trip_id"]].append((secs(r["start_time"]), secs(r["end_time"]), int(r["headway_secs"])))
        # group trips into patterns
        groups = defaultdict(list)
        for tid, lst in st.items():
            lst.sort(); seq = tuple(s for _, s, _ in lst)
            if len(seq) < 2: continue
            rid, days, head, shp, dirn = trips[tid]
            starts = [lst[0][2]]
            if tid in freq: starts = [s for a, e, h in freq[tid] for s in range(a, e, max(h, 60))]
            groups[(rid, seq)].append((starts, days, [t - lst[0][2] for _, _, t in lst], head, shp))
        shapes = {}
        need = {g[0][4] for g in groups.values() if g[0][4]}
        for r in read_csv(z, "shapes.txt"):
            if r["shape_id"] in need:
                shapes.setdefault(r["shape_id"], []).append((int(r["shape_pt_sequence"]), mx(float(r["shape_pt_lon"])), my(float(r["shape_pt_lat"]))))
        for k in shapes: shapes[k] = [(x, y) for _, x, y in sorted(shapes[k])]
        fares = {}
        fa = {r["fare_id"]: r.get("price") for r in read_csv(z, "fare_attributes.txt")}
        for r in read_csv(z, "fare_rules.txt"):
            if r.get("route_id") and fa.get(r["fare_id"]):
                try: fares.setdefault(r["route_id"], float(fa[r["fare_id"]]))
                except ValueError: pass
        flat = None
        if fa and not fares:
            try: flat = min(float(p) for p in fa.values() if p)
            except ValueError: flat = None
        kept = 0
        for (rid, seq), tl in groups.items():
            n = [sum(1 for s, d, *_ in tl for _ in s if d[k]) for k in range(3)]
            if max(n) < MIN_TRIPS: continue
            m, short, long_, color, ag = routes[rid]; M = MODES[m]; rail = M["id"] in ("metro", "marc", "vre", "amtrak", "bsub", "blr", "rail", "lrail", "train", "ferry")
            # stops inside the street network's coverage, longest contiguous run
            pts = []; run = []; best = []
            for i, sid in enumerate(seq):
                s = stops.get(sid)
                if s and X0 <= s[0] <= X1 and Y0 <= s[1] <= Y1 and covered(s[0], s[1]): run.append(i)
                else:
                    if len(run) > len(best): best = run
                    run = []
            if len(run) > len(best): best = run
            if len(best) < 2: continue
            # typical trip: the median by first departure
            tl.sort(key=lambda q: q[0][0]); typ = tl[len(tl) // 2]
            offs = typ[2]; i0 = best[0]
            tsec = [max(0, offs[i] - offs[i0]) for i in best]
            for i in range(1, len(tsec)):
                if tsec[i] < tsec[i - 1]: tsec[i] = tsec[i - 1]
            sidx = []
            for i in best:
                x, y, nm, parent, lt = stops[seq[i]]
                key = (tag, parent) if (rail and parent) else (tag, seq[i])
                if rail and parent and parent in stops: x, y, nm = stops[parent][0], stops[parent][1], stops[parent][2] or nm
                sidx.append(station(nm or ("Station" if rail else "Stop"), x, y, 0 if rail else 1, key))
            if len(set(sidx)) < 2: continue
            spts = [(stations[s][0], stations[s][1]) for s in sidx]
            shp = shapes.get(typ[4]); cut = shape_slice(shp, [(stops[seq[i]][0], stops[seq[i]][1]) for i in best]) if shp else None
            g = []; gi = []
            for k in range(len(best)):
                gi.append(len(g))
                if k == len(best) - 1: g.append(spts[k]); break
                seg = [spts[k]] + (shp[cut[k] + 1:cut[k + 1]] if cut else []) + [spts[k + 1]]
                seg = rdp(seg, 3.0); g.extend(seg[:-1])
            # how often: departures per band
            deps = [[], [], []]
            for s_, d, *_ in tl:
                for t0 in s_:
                    t = t0 + offs[i0]
                    for k in range(3):
                        if d[k]: deps[k].append(t / 3600)
            def hw(lst, a, b2):
                c = sum(1 for t in lst if a <= t < b2 or a <= t - 24 < b2 or a <= t + 24 < b2)
                return round((b2 - a) * 60 / c) if c else 0
            wkd = deps[0]
            npk = sum(1 for t in wkd if 6.5 <= t < 9.5 or 15.5 <= t < 18.5)
            pk = round(6 * 60 / npk) if npk else 0
            h = [pk, hw(wkd, 9.5, 15.5), hw(wkd, 18.5, 24) or hw(wkd, 5, 6.5)]
            sp = []
            for k, lst in enumerate(deps):
                if lst: sp += [round(min(lst), 2), round(max(lst) + 0.01, 2)]
                else: sp += [0, 0]
            for k in (1, 2):
                lst = deps[k]
                h.append(round((max(lst) - min(lst)) * 60 / max(1, len(lst) - 1)) if len(lst) > 1 else (60 if lst else 0))
            h = [max(2, min(180, x)) if x else 0 for x in h]
            if DC and M["id"] == "metro": line = (long_ or short).replace("Metrorail ", "").strip() or short
            elif rail: line = long_ or short
            else: line = ((ag + " ") if len(ag) < 18 and not DC else "") + (short or long_)
            if DC and M["id"] == "bus": line = "Metrobus " + short
            color = ("#" + color) if color and not color.startswith("#") else (color or {"rail": "#2a5bd7", "lrail": "#1f8a70", "train": "#6b3fa0", "ferry": "#1b6f9e"}.get(M["id"], "#5b6b7a"))
            to = typ[3] or stations[sidx[-1]][2]
            p = {"m": m, "n": line.strip(), "r": short, "c": color, "to": to, "s": sidx, "t": [round(x) for x in tsec], "gi": gi,
                 "g": [round(c, 1) for pt in g for c in pt], "h": h, "sp": sp}
            f = fares.get(rid, flat)
            if f is not None: p["f"] = round(f, 2)
            patterns.append(p); kept += 1
        print(tag, "patterns", kept, "from", len(groups), "trips", len(st))
    used = sorted({s for p in patterns for s in p["s"]}); remap = {o: i for i, o in enumerate(used)}
    for p in patterns: p["s"] = [remap[s] for s in p["s"]]
    st_out = [[round(stations[o][0], 1), round(stations[o][1], 1), stations[o][2], stations[o][3]] for o in used]
    with open(outfile, "w", encoding="utf-8") as fh:
        fh.write('{"src":"gtfs","modes":' + json.dumps(MODES, separators=(",", ":"), ensure_ascii=False) + ',\n"stops":' + json.dumps(st_out, separators=(",", ":"), ensure_ascii=False) +
                 ',\n"patterns":[\n' + ",\n".join(json.dumps(p, separators=(",", ":"), ensure_ascii=False) for p in patterns) + "]}\n")
    print("patterns", len(patterns), Counter(MODES[p["m"]]["id"] for p in patterns), "stations", len(st_out), os.path.getsize(outfile), "bytes")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
