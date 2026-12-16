"""Split the regional network and basemap into square tiles the app loads as you move around.

Usage: python3 -I tile_data.py network.json base.json outdir
Writes outdir/tiles/n_<i>_<j>.json (streets and paths), outdir/tiles/b_<i>_<j>.json (small parks and water),
outdir/tiles/index.json, outdir/base0.json (large water and parks, rail, main roads for the zoomed-out view).
Tile size TS metres (web mercator), origin at the region's south-west corner.
"""
import json, math, os, sys
R = 6378137.0
TS = 11000.0
from region_cfg import CFG
X0 = math.radians(CFG["bbox"][0]) * R
Y0 = R * math.log(math.tan(math.pi / 4 + math.radians(CFG["bbox"][1]) / 2))

def tix(x, y): return int((x - X0) // TS), int((y - Y0) // TS)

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

def dump(path, obj):
    with open(path, "w") as fh: json.dump(obj, fh, separators=(",", ":"), ensure_ascii=False)

def main(netf, basef, out):
    os.makedirs(os.path.join(out, "tiles"), exist_ok=True)
    net = json.load(open(netf)); N = net["nodes"]; names = net["names"]
    tiles = {}
    roads = []
    for e in net["edges"]:
        u, v, ln, nm, hw, perm, ff, fb, fl, g = e
        # tile by the edge's midpoint so each edge lives in exactly one tile
        px, py = N[2 * u], N[2 * u + 1]; pts = [(px, py)]
        for k in range(0, len(g), 2): px += g[k] / 10; py += g[k + 1] / 10; pts.append((px, py))
        pts.append((N[2 * v], N[2 * v + 1]))
        mx, my = pts[len(pts) // 2]
        t = tiles.setdefault(tix(mx, my), {"nodes": {}, "names": {}, "e": []})
        for n in (u, v): t["nodes"][n] = 1
        ni = t["names"].setdefault(nm, len(t["names"]))
        t["e"].append([u, v, ln, ni, hw, perm, ff, fb, fl, g])
        if hw in (4, 5, 9):
            s = rdp(pts, 12.0)
            roads.append([hw, nm, [round(c) for p in s for c in p]])
    TT = {}
    for (i, j), t in tiles.items():
        nl = []
        for n in t["nodes"]: nl += [n, N[2 * n], N[2 * n + 1]]
        nmz = [names[k] for k, _ in sorted(t["names"].items(), key=lambda kv: kv[1])]
        TT[(i, j)] = {"n": nl, "names": nmz, "e": t["e"]}
    # basemap: big features stay global, small ones go to tiles
    base = json.load(open(basef)); b0 = {"water": [], "park": [], "rail": base.get("rail", []), "roads": [], "names": []}
    bt = {}
    def bb(flat):
        xs = flat[0::2]; ys = flat[1::2]; return min(xs), min(ys), max(xs), max(ys)
    for k in ("water", "park"):
        for rs in base[k]:
            a, b, c, d = bb(rs[0])
            if (c - a) > TS * 0.8 or (d - b) > TS * 0.8:
                b0[k].append([[round(v) for v in r] for r in rs])
            else:
                bt.setdefault(tix((a + c) / 2, (b + d) / 2), {"water": [], "park": []})[k].append(rs)
    for key, t in bt.items():
        TT.setdefault(key, {}).update(t)
    import shutil; shutil.rmtree(os.path.join(out, "tiles")); os.makedirs(os.path.join(out, "tiles"))
    idx = []
    for (i, j), t in TT.items():
        dump(os.path.join(out, "tiles", "t_%d_%d.json" % (i, j)), t)
        idx.append([i, j, len(t.get("e", []))])
    nmix = {}
    for hw, nm, p in roads:
        b0["roads"].append([hw, nmix.setdefault(names[nm], len(nmix)), p])
    b0["names"] = [k for k, _ in sorted(nmix.items(), key=lambda kv: kv[1])]
    dump(os.path.join(out, "base0.json"), b0)
    dump(os.path.join(out, "tiles", "index.json"), {"ts": TS, "x0": X0, "y0": Y0, "t": sorted(idx)})
    tot = sum(os.path.getsize(os.path.join(out, "tiles", f)) for f in os.listdir(os.path.join(out, "tiles")))
    print("tiles", len(TT), "with streets", len(tiles), "total %.1f MB" % (tot / 1e6), "base0 %.1f MB" % (os.path.getsize(os.path.join(out, "base0.json")) / 1e6),
          "largest %.0f KB" % (max(os.path.getsize(os.path.join(out, "tiles", "t_%d_%d.json" % (i, j))) for i, j, _ in idx) / 1e3))

if __name__ == "__main__":
    main(*sys.argv[1:4])
