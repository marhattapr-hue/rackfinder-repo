"""Lane guidance: which lanes go where at each intersection, from OpenStreetMap turn:lanes tags.
Usage: python3 -I build_turnlanes.py region.osm.pbf turnlanes.json
Output {"r": [[x, y, bearing, "left|through|through;right", "bike lanes", "street"], ...]}:
one row for each road end that has lane arrows (x, y = where the road meets the intersection, Web Mercator meters;
bearing = direction of travel arriving there, degrees from north). "bike lanes" is bicycle:lanes / cycleway:lanes
("no|no|designated") or "" when not tagged."""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_network import blocks, fields, packed, zz, R
from region_cfg import COS0

ROADS = {"motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link", "secondary", "secondary_link",
         "tertiary", "tertiary_link", "unclassified", "residential"}

def bearing(a, b):
    return (math.degrees(math.atan2(b[0] - a[0], b[1] - a[1])) + 360) % 360

def main(src, out):
    nodes = {}; ways = []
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
                    keys = vals = refs = ()
                    for ff, ww, vv in fields(v):
                        if ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: refs = packed(vv)
                    t = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                    if t.get("highway") not in ROADS: continue
                    if not any(k.startswith(("turn:lanes", "bicycle:lanes", "cycleway:lanes")) for k in t): continue
                    r = []; cur = 0
                    for d in refs: cur += zz(d); r.append(cur)
                    ways.append((t, r))
    rows = []
    for t, r in ways:
        pts = [nodes[i] for i in r if i in nodes]
        if len(pts) < 2: continue
        oneway = t.get("oneway") in ("yes", "1", "true") or t.get("highway") in ("motorway", "motorway_link") or t.get("junction") == "roundabout"
        rev = t.get("oneway") == "-1"
        name = t.get("name") or t.get("ref") or ""
        def bike(sfx):
            return t.get("bicycle:lanes" + sfx) or t.get("cycleway:lanes" + sfx) or ""
        fwd = (t.get("turn:lanes:forward") or (t.get("turn:lanes") if oneway and not rev else None), bike(":forward") or (bike("") if oneway else ""))
        bwd = (t.get("turn:lanes:backward") or (t.get("turn:lanes") if rev else None), bike(":backward") or (bike("") if rev else ""))
        for (tl, bl), seq in ((fwd, pts), (bwd, pts[::-1])):
            if not tl and not bl: continue
            a, b = seq[-2], seq[-1]
            # the arriving direction over the last ~25 m
            k = len(seq) - 2; L = math.hypot(b[0] - a[0], b[1] - a[1])
            while k > 0 and L < 25 / COS0:
                k -= 1; L += math.hypot(seq[k + 1][0] - seq[k][0], seq[k + 1][1] - seq[k][1]); a = seq[k]
            rows.append([round(b[0], 1), round(b[1], 1), round(bearing(a, b)), tl or "", bl, name])
    with open(out, "w") as fh:
        fh.write('{"r":[\n' + ",\n".join(json.dumps(x, separators=(",", ":"), ensure_ascii=False) for x in rows) + "]}\n")
    print("lane rows", len(rows), "from", len(ways), "roads")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
