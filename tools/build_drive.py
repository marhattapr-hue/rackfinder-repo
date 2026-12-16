"""Driving network for Rackfinder: motorways down to tertiary roads, with one-way rules and speed limits,
plus park-and-ride lots. Pure python, reads the same clipped .pbf as build_network.py.

Output drive.json:
 {"nodes":[x,y,...] (metres, rounded), "names":[...],
  "edges":[[u,v,len_m,cls,oneway(0 both,1 forward only),speed_dm_s,name,geom dx,dy...]],
  "pr":[[x,y,name,capacity,fee(0 free,1 paid,-1 unknown)],...]}
 cls: 0 motorway 1 motorway_link 2 trunk 3 trunk_link 4 primary 5 primary_link 6 secondary 7 secondary_link 8 tertiary 9 tertiary_link
"""
import json, math, sys, re
from collections import defaultdict
sys.path.insert(0, ".")
from build_network import blocks, fields, packed, zz, simplify, R

CLS = {"motorway": 0, "motorway_link": 1, "trunk": 2, "trunk_link": 3, "primary": 4, "primary_link": 5,
       "secondary": 6, "secondary_link": 7, "tertiary": 8, "tertiary_link": 9}
DEF_MPH = [60, 40, 50, 35, 35, 25, 30, 25, 25, 25]

def mph(t, c):
    v = t.get("maxspeed", "")
    m = re.match(r"(\d+)\s*(mph)?", v)
    if m:
        n = int(m.group(1))
        if "km" in v: n = n * 0.621
        if 10 <= n <= 75: return n
    return DEF_MPH[c]

def main(src, out):
    nodes = {}; ways = []; lots = []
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
                    nid = la = lo = 0; ki = 0
                    for a, b, c in zip(ids, lats, lons):
                        nid += zz(a); la += zz(b); lo += zz(c)
                        lat = (lat_off + gran * la) * 1e-9 * math.pi / 180
                        lon = (lon_off + gran * lo) * 1e-9 * math.pi / 180
                        xy = (round(lon * R, 1), round(R * math.log(math.tan(math.pi / 4 + lat / 2)), 1))
                        nodes[nid] = xy
                        if kv is not None:
                            tags = {}
                            while ki < len(kv) and kv[ki] != 0:
                                tags[strings[kv[ki]]] = strings[kv[ki + 1]]; ki += 2
                            ki += 1
                            if tags.get("amenity") == "parking" and (tags.get("park_ride", "no") != "no"):
                                lots.append((xy, tags))
                elif f == 3:
                    wid = 0; keys = []; vals = []; refs = []
                    for ff, ww, vv in fields(v):
                        if ff == 1: wid = vv
                        elif ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: refs = packed(vv)
                    tags = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                    hw = tags.get("highway")
                    isLot = tags.get("amenity") == "parking" and (tags.get("park_ride", "no") != "no" or re.search(r"park\s*(&|and|n)\s*ride", tags.get("name", ""), re.I))
                    if hw in CLS or isLot:
                        r = []; cur = 0
                        for d in refs: cur += zz(d); r.append(cur)
                        ways.append((tags, r, bool(isLot)))
    print("nodes", len(nodes), "ways", len(ways), "node lots", len(lots), flush=True)
    roads = []
    for tags, refs, isLot in ways:
        refs = [r for r in refs if r in nodes]
        if isLot:
            if refs:
                xs = [nodes[r][0] for r in refs]; ys = [nodes[r][1] for r in refs]
                lots.append(((sum(xs) / len(xs), sum(ys) / len(ys)), tags))
            continue
        if len(refs) < 2: continue
        if tags.get("access") in ("no", "private") or tags.get("motor_vehicle") in ("no", "private"): continue
        roads.append((tags, refs))
    count = defaultdict(int)
    for t, refs in roads:
        for r in refs: count[r] += 1
    names = []; nix = {}; edges = []
    for t, refs in roads:
        c = CLS[t["highway"]]
        ow = 0; v = t.get("oneway")
        if v in ("yes", "true", "1") or c in (0, 1) and v != "no" or t.get("junction") in ("roundabout", "circular"): ow = 1
        elif v in ("-1", "reverse"): ow = -1
        if ow == -1: refs = refs[::-1]; ow = 1
        nm = t.get("ref") if c <= 3 and t.get("ref") else (t.get("name") or t.get("ref") or "")
        if c <= 3 and t.get("ref") and t.get("name"): nm = t["ref"] + " (" + t["name"] + ")"
        if nm not in nix: nix[nm] = len(names); names.append(nm)
        sp = mph(t, c) * 0.44704
        seg = [refs[0]]
        for r in refs[1:]:
            seg.append(r)
            if count[r] > 1 or r == refs[-1]:
                if seg[0] != seg[-1]:
                    pts = [nodes[n] for n in seg]
                    L = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))
                    L *= math.cos(math.atan(math.sinh(pts[0][1] / R)))
                    mid = simplify(pts, 6)[1:-1]
                    edges.append([seg[0], seg[-1], L, c, ow, sp, nix[nm], mid, pts[0]])
                seg = [r]
    # largest connected component
    adj = defaultdict(list)
    for e in edges: adj[e[0]].append(e[1]); adj[e[1]].append(e[0])
    seen = {}; sizes = []
    for n in list(adj):
        if n in seen: continue
        st = [n]; seen[n] = len(sizes); s = 0
        while st:
            x = st.pop(); s += 1
            for y in adj[x]:
                if y not in seen: seen[y] = len(sizes); st.append(y)
        sizes.append(s)
    big = max(range(len(sizes)), key=lambda i: sizes[i])
    edges = [e for e in edges if seen[e[0]] == big]
    jn = {}
    for e in edges:
        for n in (e[0], e[1]):
            if n not in jn: jn[n] = len(jn)
    flat = [0] * (2 * len(jn))
    for n, i in jn.items(): flat[2 * i] = int(round(nodes[n][0])); flat[2 * i + 1] = int(round(nodes[n][1]))
    lines = []
    for u, v, L, c, ow, sp, nm, mid, p0 in edges:
        g = []; px, py = p0
        for x, y in mid: g += [int(round(x - px)), int(round(y - py))]; px, py = x, y
        lines.append(json.dumps([jn[u], jn[v], int(round(L)), c, ow, int(round(sp * 10)), nm] + g, separators=(",", ":")))
    pr = []; seenp = set()
    for (x, y), t in lots:
        k = (int(x // 60), int(y // 60))
        if k in seenp: continue
        seenp.add(k)
        cap = t.get("capacity", "")
        fee = 1 if t.get("fee") == "yes" else 0 if t.get("fee") == "no" else -1
        pr.append([int(round(x)), int(round(y)), t.get("name", ""), int(cap) if cap.isdigit() else 0, fee])
    with open(out, "w") as fh:
        fh.write('{"nodes":' + json.dumps(flat, separators=(",", ":")) + ',\n"names":' + json.dumps(names, separators=(",", ":")) + ',\n"pr":' + json.dumps(pr, separators=(",", ":")) + ',\n"edges":[\n' + ",\n".join(lines) + "\n]}\n")
    print("edges", len(edges), "nodes", len(jn), "lots", len(pr), "components", len(sizes), flush=True)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
