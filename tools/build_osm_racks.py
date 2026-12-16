"""Add bike racks from OpenStreetMap (amenity=bicycle_parking) outside DC to racks.json.
DC racks keep coming from the city's dataset (build_data.py).

Usage: python3 -I build_osm_racks.py region.osm.pbf racks_dc.json racks.json
Rows: [x, y, anc, id, capacity, type, covered]; OSM racks have anc "" and ids from 900000000 up.
"""
import json, math, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_network import blocks, fields, packed, zz, R

# District of Columbia outline (the four corner stones), so city racks aren't doubled
from region_cfg import CFG
DC = [tuple(p) for p in CFG["official_racks_area"]]   # the area whose racks come from the city's own data

def in_dc(lon, lat):
    inside = False; n = len(DC)
    if n < 3: return False
    for i in range(n):
        (x1, y1), (x2, y2) = DC[i], DC[(i + 1) % n]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1: inside = not inside
    return inside

def main(src, dcf, out):
    nodes = {}; racks = []; ways = []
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
                        lat = (lat_off + gran * la) * 1e-9; lon = (lon_off + gran * lo) * 1e-9
                        nodes[nid] = (lon, lat)
                        if kv:
                            t = {}
                            while p < len(kv) and kv[p] != 0: t[strings[kv[p]]] = strings[kv[p + 1]]; p += 2
                            p += 1
                            if t.get("amenity") == "bicycle_parking": racks.append((t, lon, lat))
                elif f == 3:
                    keys = vals = refs = []
                    for ff, ww, vv in fields(v):
                        if ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: refs = packed(vv)
                    t = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                    if t.get("amenity") == "bicycle_parking":
                        r = []; cur = 0
                        for d in refs: cur += zz(d); r.append(cur)
                        ways.append((t, r))
    for t, r in ways:
        pts = [nodes[i] for i in r if i in nodes]
        if pts: racks.append((t, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)))
    import os
    rows = json.load(open(dcf)) if dcf and os.path.exists(dcf) and os.path.getsize(dcf) > 0 else []
    n0 = len(rows); k = 0; seen = set()
    # skip OpenStreetMap racks within 15 m of a rack from the city's own list
    near = set()
    for r in rows: near.add((int(r[0] // 20), int(r[1] // 20)))
    def dup(x, y):
        cx, cy = int(x // 20), int(y // 20)
        return any((cx + a, cy + b) in near for a in (-1, 0, 1) for b in (-1, 0, 1))
    for t, lon, lat in racks:
        if in_dc(lon, lat) or t.get("access") in ("private", "no", "customers"): continue
        key = (round(lon, 5), round(lat, 5))
        if key in seen: continue
        seen.add(key)
        x = math.radians(lon) * R; y = R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
        if n0 and dup(x, y): continue
        cap = t.get("capacity", ""); cap = int(cap) if cap.isdigit() else 0
        rows.append([round(x, 1), round(y, 1), "", 900000000 + k, cap, t.get("bicycle_parking", ""), t.get("covered", "")]); k += 1
    with open(out, "w") as fh:
        fh.write("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "\n]\n")
    print("city racks", n0, "OpenStreetMap racks added", k)

if __name__ == "__main__":
    main(*sys.argv[1:4])
