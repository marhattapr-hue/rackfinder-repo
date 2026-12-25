"""Add lane guidance from Mapillary street photos where OpenStreetMap has no lane arrows.
Usage: RF_REGION=regions/<id>.json python3 -E -s merge_mly_lanes.py network.json mapillary.json turnlanes.json
For each street arriving at an intersection, painted arrows seen 8-50 m before it (facing the same way) are sorted
across the road into lanes. Those rows are added to turnlanes.json with a 7th field "mly", so the app can say
"from street photos". Rows OpenStreetMap already has are left alone."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from region_cfg import COS0

CAR = {0, 2, 3, 4, 5, 8, 9}
TOK = {"L": "left", "R": "right", "S": "through", "SL": "left;through", "SR": "through;right", "LR": "left;right", "U": "reverse"}

def angd(a, b): return abs((a - b + 540) % 360 - 180)

def main(netf, mlyf, tlf):
    net = json.load(open(netf)); N = net["nodes"]; names = net["names"]; E = net["edges"]
    mly = json.load(open(mlyf)); tl = json.load(open(tlf)); rows = tl["r"]
    grid = {}
    for a in mly.get("a", []): grid.setdefault((int(a[0] // 60), int(a[1] // 60)), []).append(a)
    have = {}
    for r in rows: have.setdefault((int(r[0] // 30), int(r[1] // 30)), []).append(r)
    deg = {}
    for e in E:
        if e[4] in CAR: deg[e[0]] = deg.get(e[0], 0) + 1; deg[e[1]] = deg.get(e[1], 0) + 1
    def osm_has(x, y, b):
        cx, cy = int(x // 30), int(y // 30)
        return any(math.hypot(r[0] - x, r[1] - y) * COS0 < 20 and angd(r[2], b) < 35
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1) for r in have.get((cx + dx, cy + dy), ()))
    added = 0
    for u, v, ln, nm, hw, perm, ff, fb, fl, g in E:
        if hw not in CAR or ln < 20: continue
        pts = [(N[2 * u], N[2 * u + 1])]; px, py = pts[0]
        for k in range(0, len(g), 2): px += g[k] / 10; py += g[k + 1] / 10; pts.append((px, py))
        pts.append((N[2 * v], N[2 * v + 1]))
        for node, seq in ((v, pts), (u, pts[::-1])):
            if deg.get(node, 0) < 3: continue
            ex, ey = seq[-1]; ax, ay = seq[-2]
            if math.hypot(ex - ax, ey - ay) < 1: continue
            dx, dy = (ex - ax), (ey - ay); L = math.hypot(dx, dy); dx /= L; dy /= L
            b = (math.degrees(math.atan2(dx, dy)) + 360) % 360
            if osm_has(ex, ey, b): continue
            near = []
            cx, cy = int(ex // 60), int(ey // 60)
            for gx in (-1, 0, 1):
                for gy in (-1, 0, 1):
                    for a in grid.get((cx + gx, cy + gy), ()):
                        vx, vy = ex - a[0], ey - a[1]
                        along = (vx * dx + vy * dy) * COS0; lat = (vx * dy - vy * dx) * COS0 * -1
                        if 8 < along < 50 and abs(lat) < 12 and (a[3] < 0 or angd(a[3], b) < 40): near.append((lat, a[2]))
            if not near: continue
            near.sort(); lanes = []
            for lat, k in near:
                if lanes and lat - lanes[-1][0] < 2.0: lanes[-1][1].append(k); lanes[-1][0] = lat
                else: lanes.append([lat, [k]])
            toks = []; bikes = []
            for _, ks in lanes:
                bk = ks.count("B") > len(ks) / 2
                car = [k for k in ks if k != "B"]
                toks.append(TOK.get(max(set(car), key=car.count), "none") if car else "none"); bikes.append("designated" if bk else "no")
            if len(toks) < 2 and not any(t in ("left", "right", "left;through", "through;right") for t in toks): continue
            rows.append([round(ex, 1), round(ey, 1), round(b), "|".join(toks), "|".join(bikes) if "designated" in bikes else "",
                         names[nm] if isinstance(nm, int) and nm < len(names) else "", "mly"])
            added += 1
    with open(tlf, "w") as fh:
        fh.write('{"r":[\n' + ",\n".join(json.dumps(x, separators=(",", ":"), ensure_ascii=False) for x in rows) + "]}\n")
    print("lane rows from street photos:", added, "total", len(rows))

if __name__ == "__main__":
    main(*sys.argv[1:4])
