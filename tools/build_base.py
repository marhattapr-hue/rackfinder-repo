"""Build base.json (water, parks, rail) for the map background from an OSM .pbf.
Usage: python3 -I build_base.py in.pbf base.json"""
from region_cfg import COS0
import json, math, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_network import blocks, fields, packed, zz, R

def klass(t):
    if t.get("natural") in ("water", "bay", "strait") or t.get("waterway") == "riverbank" or t.get("landuse") in ("reservoir", "basin"):
        return "water"
    if t.get("leisure") in ("park", "nature_reserve", "garden", "golf_course", "recreation_ground", "common") or \
       t.get("landuse") in ("grass", "forest", "recreation_ground", "cemetery", "village_green", "meadow") or t.get("natural") in ("wood", "scrub", "grassland"):
        return "park"
    return None

def rdp(pts, eps):
    if len(pts) < 3: return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    st = [(0, len(pts) - 1)]
    while st:
        a, b = st.pop()
        ax, ay = pts[a]; bx, by = pts[b]; dx, dy = bx - ax, by - ay; L = math.hypot(dx, dy) or 1e-9
        md = -1; mi = -1
        for i in range(a + 1, b):
            d = abs(dy * (pts[i][0] - ax) - dx * (pts[i][1] - ay)) / L
            if d > md: md = d; mi = i
        if md > eps: keep[mi] = True; st.append((a, mi)); st.append((mi, b))
    return [p for p, k in zip(pts, keep) if k]

def join_rings(segs):
    segs = [list(s) for s in segs if len(s) > 1]
    out = []
    while segs:
        cur = segs.pop()
        while cur[0] != cur[-1]:
            for i, s in enumerate(segs):
                if s[0] == cur[-1]: cur += s[1:]
                elif s[-1] == cur[-1]: cur += s[::-1][1:]
                elif s[-1] == cur[0]: cur = s[:-1] + cur
                elif s[0] == cur[0]: cur = s[::-1][:-1] + cur
                else: continue
                segs.pop(i); break
            else:
                break
        out.append(cur)
    return out

def main(src, out):
    nodes = {}; ways = {}; wtags = {}; rels = []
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
                    ids = lats = lons = None
                    for ff, ww, vv in fields(v):
                        if ff == 1: ids = packed(vv)
                        elif ff == 8: lats = packed(vv)
                        elif ff == 9: lons = packed(vv)
                    nid = la = lo = 0
                    for a, b, c in zip(ids, lats, lons):
                        nid += zz(a); la += zz(b); lo += zz(c)
                        lat = (lat_off + gran * la) * 1e-9 * math.pi / 180; lon = (lon_off + gran * lo) * 1e-9 * math.pi / 180
                        nodes[nid] = (lon * R, R * math.log(math.tan(math.pi / 4 + lat / 2)))
                elif f == 3:
                    wid = 0; keys = []; vals = []; refs = []
                    for ff, ww, vv in fields(v):
                        if ff == 1: wid = vv
                        elif ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: refs = packed(vv)
                    r = []; cur = 0
                    for d in refs: cur += zz(d); r.append(cur)
                    ways[wid] = r
                    if keys: wtags[wid] = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                elif f == 4:
                    rid = 0; keys = []; vals = []; roles = []; mem = []; types = []
                    for ff, ww, vv in fields(v):
                        if ff == 1: rid = vv
                        elif ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: roles = packed(vv)
                        elif ff == 9: mem = packed(vv)
                        elif ff == 10: types = packed(vv)
                    tags = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                    if tags.get("type") in ("multipolygon", "boundary") and klass(tags):
                        m = []; cur = 0
                        for d, ro, ty in zip(mem, roles, types):
                            cur += zz(d)
                            if ty == 1: m.append((cur, strings[ro]))
                        rels.append((tags, m))
    print("nodes", len(nodes), "ways", len(ways), "relations", len(rels))
    res = {"water": [], "park": [], "rail": []}
    used = set()
    def pts(r): return [nodes[i] for i in r if i in nodes]
    def ring_pts(r):
        P = pts(r)
        if len(P) < 4: return None
        m = max(range(len(P)), key=lambda i: math.hypot(P[i][0] - P[0][0], P[i][1] - P[0][1]))
        p = rdp(P[:m + 1], 1.5)[:-1] + rdp(P[m:], 1.5)
        return p if len(p) >= 4 else None
    def flat(p): return [round(c, 1) for xy in p for c in xy]
    for tags, m in rels:
        k = klass(tags); outer = []; inner = []
        for wid, role in m:
            if wid not in ways: continue
            used.add(wid)
            (inner if role == "inner" else outer).append(ways[wid])
        rs = []
        for r in join_rings(outer) + join_rings(inner):
            if r[0] != r[-1]: r = r + [r[0]]
            q = ring_pts(r)
            if q: rs.append(flat(q))
        if rs: res[k].append(rs)
    for wid, t in wtags.items():
        r = ways[wid]
        k = klass(t)
        if k and r[0] == r[-1] and wid not in used:
            q = ring_pts(r)
            if q: res[k].append([flat(q)])
        elif t.get("railway") in ("rail", "light_rail") and t.get("service") is None and t.get("tunnel") is None:
            p = rdp(pts(r), 2.0)
            if len(p) > 1: res["rail"].append(flat(p))
    def area(rs):
        a = 0; f = rs[0]
        for i in range(0, len(f) - 2, 2): a += f[i] * f[i + 3] - f[i + 2] * f[i + 1]
        return abs(a) / 2 * COS0 * COS0   # ground square metres
    res["park"] = [r for r in res["park"] if area(r) > 1500]
    res["water"] = [r for r in res["water"] if area(r) > 200]
    with open(out, "w") as fh:
        fh.write("{" + ",\n".join('"%s":%s' % (k, json.dumps(v, separators=(",", ":"))) for k, v in res.items()) + "}\n")
    print({k: len(v) for k, v in res.items()}, os.path.getsize(out), "bytes")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
