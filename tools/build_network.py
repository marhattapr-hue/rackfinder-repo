"""Build a compact bike routing graph for DC from an OSM .pbf (pure python, no OSM libraries).

Output network.json:
 {"nodes":[x,y,...],            # junction coords, web-mercator metres
  "names":[...],
  "edges":[[u,v,len,name,hw,perm,ff,fb,flags,geom],...]}
 edge orientation is the OSM way direction u->v.
 perm: bit0 = bikes may ride u->v, bit1 = bikes may ride v->u
 ff/fb: bike facility when riding forward/backward
        0 none (mixed with cars) 1 shared lane / advisory 2 bike lane 3 shared footpath 4 protected track 5 path / cycleway
 flags: 1 contraflow lane/provision when riding u->v, 2 same for v->u,
        4 two-way track (adjacent lanes) u->v, 8 same v->u, 16 contraflow with no marked lane u->v, 32 same v->u
 geom: intermediate points as decimetre deltas [dx,dy,...] from the previous point (starting at u)
"""
from region_cfg import COS0
import json, math, struct, sys, zlib
from collections import defaultdict

R = 6378137.0


# ---------- minimal protobuf reader ----------
def varint(b, i):
    r = 0; s = 0
    while True:
        c = b[i]; i += 1
        r |= (c & 0x7F) << s
        if c < 0x80:
            return r, i
        s += 7


def fields(b):
    i = 0; n = len(b)
    while i < n:
        k, i = varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = varint(b, i)
        elif w == 2:
            l, i = varint(b, i)
            v = b[i:i + l]; i += l
        elif w == 1:
            v = b[i:i + 8]; i += 8
        elif w == 5:
            v = b[i:i + 4]; i += 4
        else:
            raise ValueError("wire type %d" % w)
        yield f, w, v


def packed(b):
    i = 0; n = len(b); out = []
    while i < n:
        v, i = varint(b, i)
        out.append(v)
    return out


def zz(v):
    return (v >> 1) ^ -(v & 1)


def blocks(path):
    data = open(path, "rb").read()
    i = 0
    while i < len(data):
        hl = struct.unpack(">I", data[i:i + 4])[0]; i += 4
        hdr = data[i:i + hl]; i += hl
        btype = None; dsize = 0
        for f, w, v in fields(hdr):
            if f == 1: btype = v.decode()
            elif f == 3: dsize = v
        blob = data[i:i + dsize]; i += dsize
        raw = None
        for f, w, v in fields(blob):
            if f == 1: raw = bytes(v)
            elif f == 3: raw = zlib.decompress(bytes(v))
        yield btype, raw


def main(src, out):
    nodes = {}
    ways = []           # (id, tags dict, refs)
    for btype, raw in blocks(src):
        if btype != "OSMData":
            continue
        strings = []; groups = []; gran = 100; lat_off = 0; lon_off = 0
        for f, w, v in fields(raw):
            if f == 1:
                strings = [bytes(s).decode("utf-8", "replace") for ff, ww, s in fields(v) if ff == 1]
            elif f == 2: groups.append(v)
            elif f == 17: gran = v
            elif f == 19: lat_off = v
            elif f == 20: lon_off = v
        for g in groups:
            for f, w, v in fields(g):
                if f == 2:  # dense nodes
                    ids = lats = lons = None
                    for ff, ww, vv in fields(v):
                        if ff == 1: ids = packed(vv)
                        elif ff == 8: lats = packed(vv)
                        elif ff == 9: lons = packed(vv)
                    nid = la = lo = 0
                    for a, b, c in zip(ids, lats, lons):
                        nid += zz(a); la += zz(b); lo += zz(c)
                        lat = (lat_off + gran * la) * 1e-9 * math.pi / 180
                        lon = (lon_off + gran * lo) * 1e-9 * math.pi / 180
                        nodes[nid] = (round(lon * R, 1), round(R * math.log(math.tan(math.pi / 4 + lat / 2)), 1))
                elif f == 3:  # way
                    wid = 0; keys = []; vals = []; refs = []
                    for ff, ww, vv in fields(v):
                        if ff == 1: wid = vv
                        elif ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: refs = packed(vv)
                    tags = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                    if "highway" in tags:
                        r = []; cur = 0
                        for d in refs:
                            cur += zz(d); r.append(cur)
                        ways.append((wid, tags, r))
    print("nodes", len(nodes), "highway ways", len(ways))
    build(ways, nodes, out)


# ---------- OSM bike tag interpretation ----------
HW = {"residential": 0, "service": 1, "unclassified": 2, "tertiary": 3, "secondary": 4, "primary": 5,
      "cycleway": 6, "path": 7, "footway": 7, "pedestrian": 7, "track": 7, "living_street": 8,
      "trunk": 9, "road": 2, "primary_link": 5, "secondary_link": 4, "tertiary_link": 3, "trunk_link": 9}
CAR_HW = {"residential", "service", "unclassified", "tertiary", "secondary", "primary", "living_street",
          "trunk", "road", "primary_link", "secondary_link", "tertiary_link", "trunk_link"}
LANE_TYPES = {"lane": 2, "track": 4, "shared_lane": 1, "share_busway": 1, "buffered_lane": 2,
              "opposite_lane": 2, "opposite_track": 4, "opposite": 0, "opposite_share_busway": 1}


def usable(t):
    hw = t.get("highway")
    if hw not in HW:
        return False
    if t.get("access") in ("no", "private") and t.get("bicycle") not in ("yes", "designated", "permissive"):
        return False
    if t.get("bicycle") in ("no", "dismount", "use_sidepath"):
        return False
    if hw == "service" and t.get("service") in ("driveway", "parking_aisle", "emergency_access", "drive-through"):
        return False
    if hw in ("trunk", "trunk_link", "footway", "path", "pedestrian", "track"):
        return t.get("bicycle") in ("yes", "designated", "permissive")
    if hw == "footway" and t.get("footway") in ("crossing",) and t.get("bicycle") not in ("yes", "designated"):
        return False
    return True


def bike_attrs(t):
    hw = t["highway"]
    off_street = hw not in CAR_HW
    ow = 0
    v = t.get("oneway")
    if v in ("yes", "true", "1"): ow = 1
    elif v in ("-1", "reverse"): ow = -1
    if t.get("junction") in ("roundabout", "circular") and ow == 0: ow = 1
    ob = t.get("oneway:bicycle")
    fac = {"f": 0, "b": 0}
    allow = {"f": True, "b": True}
    contra = {"f": False, "b": False}
    two = {"f": False, "b": False}
    contra_free = {"f": False, "b": False}
    if off_street:
        base = 5 if hw == "cycleway" or t.get("bicycle") == "designated" else 3
        fac = {"f": base, "b": base}
        if ow == 1: allow["b"] = False
        if ow == -1: allow["f"] = False
        return ow, fac, allow, contra, two, contra_free
    if ow == 1: allow["b"] = False
    if ow == -1: allow["f"] = False
    if ob == "yes" and ow == 0:
        allow["b"] = False
    carflow = "b" if ow == -1 else "f"
    opp = {"f": "b", "b": "f"}
    # bicycle direction overrides
    if ob == "no" and ow != 0:
        d = opp[carflow]; allow[d] = True; contra[d] = True; contra_free[d] = True
    if t.get("bicycle:backward") == "yes" and ow == 1:
        allow["b"] = True; contra["b"] = True; contra_free["b"] = True
    if t.get("bicycle:forward") == "yes" and ow == -1:
        allow["f"] = True; contra["f"] = True; contra_free["f"] = True
    # cycleway tags
    for key, side in (("cycleway", "both"), ("cycleway:both", "both"), ("cycleway:left", "left"), ("cycleway:right", "right")):
        val = t.get(key)
        if val is None or val not in LANE_TYPES:
            continue
        ty = LANE_TYPES[val]
        if t.get(key + ":lane") == "advisory" and ty == 2: ty = 1
        sub = t.get(key + ":oneway")
        is_contra = val.startswith("opposite")
        if is_contra:
            dirs = [opp[carflow]] if ow != 0 else ["f", "b"]
        elif sub == "no":
            dirs = ["f", "b"]
        elif sub == "-1":
            dirs = ["b"]
        elif sub == "yes":
            dirs = ["f"]
        elif ow != 0:
            dirs = [carflow]
        elif side == "right":
            dirs = ["f"]
        elif side == "left":
            dirs = ["b"]
        else:
            dirs = ["f", "b"]
        for d in dirs:
            if ty > fac[d]: fac[d] = ty
            allow[d] = True
            if ow != 0 and d == opp[carflow]:
                contra[d] = True; contra_free[d] = False
        if sub == "no" and side in ("left", "right") and ty >= 2:
            two["f"] = two["b"] = True
    # an explicit lane on the contra side of a one-way means it is not just "free" contraflow
    for d in ("f", "b"):
        if contra[d] and fac[d] >= 2:
            contra_free[d] = False
    return ow, fac, allow, contra, two, contra_free


def simplify(pts, tol):
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts); keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]; bx, by = pts[b]
        dx, dy = bx - ax, by - ay; l2 = dx * dx + dy * dy
        best = -1; bd = 0
        for i in range(a + 1, b):
            px, py = pts[i]
            if l2 == 0:
                d = math.hypot(px - ax, py - ay)
            else:
                t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / l2))
                d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
            if d > bd: bd = d; best = i
        if bd > tol:
            keep[best] = True
            stack.append((a, best)); stack.append((best, b))
    return [p for p, k in zip(pts, keep) if k]


def build(ways, nodes, out):
    good = [(wid, t, [r for r in refs if r in nodes]) for wid, t, refs in ways if usable(t)]
    good = [w for w in good if len(w[2]) >= 2]
    print("usable ways", len(good))
    count = defaultdict(int)
    for wid, t, refs in good:
        for r in refs: count[r] += 1
    names = []; name_ix = {}
    edges = []
    for wid, t, refs in good:
        ow, fac, allow, contra, two, cfree = bike_attrs(t)
        nm = t.get("name") or t.get("ref") or ""
        if nm not in name_ix:
            name_ix[nm] = len(names); names.append(nm)
        perm = (1 if allow["f"] else 0) | (2 if allow["b"] else 0)
        if perm == 0:
            continue
        flags = (1 if contra["f"] else 0) | (2 if contra["b"] else 0) | (4 if two["f"] else 0) | (8 if two["b"] else 0) \
            | (16 if cfree["f"] else 0) | (32 if cfree["b"] else 0)
        hw = HW[t["highway"]]
        seg = [refs[0]]
        for r in refs[1:]:
            seg.append(r)
            if count[r] > 1 or r == refs[-1]:
                if seg[0] != seg[-1]:
                    pts = [nodes[n] for n in seg]
                    length = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))
                    length *= COS0  # ground metres
                    mid = simplify(pts, 1.5)[1:-1]
                    edges.append([seg[0], seg[-1], length, name_ix[nm], hw, perm, fac["f"], fac["b"], flags, mid, pts[0], ow, pts, nm])
                seg = [r]
    merge_ddot(edges, LANES_PATH)
    used = set()
    for e in edges: used.add(e[0]); used.add(e[1])
    # largest connected component (undirected)
    adj = defaultdict(list)
    for i, e in enumerate(edges):
        adj[e[0]].append(e[1]); adj[e[1]].append(e[0])
    seen = {}; comps = []
    for n in used:
        if n in seen: continue
        stack = [n]; seen[n] = len(comps); size = 0
        while stack:
            x = stack.pop(); size += 1
            for y in adj[x]:
                if y not in seen:
                    seen[y] = len(comps); stack.append(y)
        comps.append(size)
    big = max(range(len(comps)), key=lambda i: comps[i])
    edges = [e for e in edges if seen[e[0]] == big]
    jn = {}
    for e in edges:
        for n in (e[0], e[1]):
            if n not in jn: jn[n] = len(jn)
    nodelist = [None] * len(jn)
    for n, i in jn.items(): nodelist[i] = nodes[n]
    lines = []
    for e in edges:
        u, v, length, nm, hw, perm, ff, fb, flags, mid, p0 = e[:11]
        geom = []; px, py = p0
        for (x, y) in mid:
            geom += [int(round((x - px) * 10)), int(round((y - py) * 10))]; px, py = x, y
        lines.append(json.dumps([jn[u], jn[v], int(round(length)), nm, hw, perm, ff, fb, flags, geom], separators=(",", ":")))
    flat = []
    for (x, y) in nodelist: flat += [x, y]
    with open(out, "w") as fh:
        fh.write('{"nodes":' + json.dumps(flat, separators=(",", ":")) + ',\n"names":' + json.dumps(names, separators=(",", ":"), ensure_ascii=True) + ',\n"edges":[\n' + ",\n".join(lines) + "\n]}\n")
    st = defaultdict(int)
    for e in edges:
        st["edges"] += 1
        if e[8] & 3: st["contraflow_edges"] += 1
        if e[8] & 12: st["twoway_track_edges"] += 1
        if e[8] & 48: st["contra_no_lane_edges"] += 1
        if e[6] >= 2 or e[7] >= 2: st["edges_with_bike_facility"] += 1
    print(dict(st), "nodes", len(nodelist), "components", len(comps))


LANES_PATH = None


ABBR = [("NORTHWEST", "NW"), ("NORTHEAST", "NE"), ("SOUTHWEST", "SW"), ("SOUTHEAST", "SE"), ("STREET", "ST"), ("AVENUE", "AVE"),
        ("ROAD", "RD"), ("PLACE", "PL"), ("DRIVE", "DR"), ("BOULEVARD", "BLVD"), ("COURT", "CT"), ("LANE", "LN"),
        ("CIRCLE", "CIR"), ("TERRACE", "TER"), ("PARKWAY", "PKWY"), ("NORTH", "N"), ("SOUTH", "S"), ("EAST", "E"), ("WEST", "W")]


def norm(n):
    n = " " + n.upper().replace(".", "") + " "
    for a, b in ABBR:
        n = n.replace(" " + a + " ", " " + b + " ")
    return n.strip()


def merge_ddot(edges, path):
    import os
    if not path or not os.path.exists(path):
        print("no city bike-lane file; using OpenStreetMap lane tags only"); return
    lanes = json.load(open(path))
    cell = 24.0
    grid = defaultdict(list)
    for si, rec in enumerate(lanes):
        nm, codes, P = norm(rec[0]), rec[5], rec[6]
        pts = list(zip(P[0::2], P[1::2]))
        for i in range(len(pts) - 1):
            ax, ay = pts[i]; bx, by = pts[i + 1]
            L = math.hypot(bx - ax, by - ay); n = max(1, int(L / 8))
            for k in range(n + 1):
                x = ax + (bx - ax) * k / n; y = ay + (by - ay) * k / n
                grid[(int(x // cell), int(y // cell))].append((x, y, si))
    names = [norm(r[0]) for r in lanes]
    stats = defaultdict(int)
    for e in edges:
        pts = e[12]; nm = norm(e[13]) if e[13] else ""
        samples = []
        for i in range(len(pts) - 1):
            ax, ay = pts[i]; bx, by = pts[i + 1]
            L = math.hypot(bx - ax, by - ay); n = max(1, int(L / 8))
            for k in range(n + (1 if i == len(pts) - 2 else 0)):
                samples.append((ax + (bx - ax) * k / n, ay + (by - ay) * k / n))
        if not samples: continue
        votes = defaultdict(int); matched = 0
        cls = defaultdict(int)
        for (x, y) in samples:
            best = None; bd = 1e9
            cx, cy = int(x // cell), int(y // cell)
            for gx in (cx - 1, cx, cx + 1):
                for gy in (cy - 1, cy, cy + 1):
                    for (qx, qy, si) in grid.get((gx, gy), ()):
                        d = math.hypot(qx - x, qy - y)
                        ok = (names[si] == nm and nm != "" and d <= 16) or d <= 6
                        if ok and d < bd: bd = d; best = si
            if best is None: continue
            matched += 1
            c = lanes[best][5]
            if c[5] != "0": cls["contra"] += 1
            if c[3] != "0": cls["dualP"] += 1
            if c[4] != "0": cls["dualB"] += 1
            if c[2] != "0": cls["prot"] += 1
            if c[0] != "0" or c[1] != "0": cls["lane"] += 1
            if c[0] == "3" or c[1] == "3" or c[2] == "3": cls["both"] += 1
        N = len(samples)
        if matched / N < 0.5: continue
        ow = e[11]
        perm, ff, fb, flags = e[5], e[6], e[7], e[8]
        facc = 4 if cls["prot"] >= N * 0.3 else 2
        if cls["contra"] >= N * 0.5:
            if ow == 1:
                perm |= 2; flags |= 2; flags &= ~32; fb = max(fb, facc); stats["contra_added_from_ddot"] += 1
            elif ow == -1:
                perm |= 1; flags |= 1; flags &= ~16; ff = max(ff, facc); stats["contra_added_from_ddot"] += 1
            else:
                stats["contra_on_two_way_street_skipped"] += 1
        if cls["dualP"] + cls["dualB"] >= N * 0.5:
            f2 = 4 if cls["dualP"] >= cls["dualB"] else 2
            perm = 3; ff = max(ff, f2); fb = max(fb, f2); flags |= 12
            if ow == 1: flags |= 2
            elif ow == -1: flags |= 1
            stats["twoway_from_ddot"] += 1
        elif cls["lane"] + cls["prot"] >= N * 0.5:
            if cls["both"] >= N * 0.4:
                ff = max(ff, facc); fb = max(fb, facc); stats["lane_both_from_ddot"] += 1
            elif ow == 1 and perm & 1:
                ff = max(ff, facc); stats["lane_withflow_from_ddot"] += 1
            elif ow == -1 and perm & 2:
                fb = max(fb, facc); stats["lane_withflow_from_ddot"] += 1
        e[5], e[6], e[7], e[8] = perm, ff, fb, flags
    print(dict(stats))


if __name__ == "__main__":
    LANES_PATH = sys.argv[3] if len(sys.argv) > 3 else None
    main(sys.argv[1], sys.argv[2])
