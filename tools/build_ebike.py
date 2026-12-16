"""E-bike extras for Rackfinder from OpenStreetMap: paths where e-bikes are not allowed (or explicitly allowed),
e-bike charging spots and bike shops. Output ebike.json:
 {"no":[[x,y,x,y,...],...], "yes":[...], "charge":[[x,y,name]], "shops":[[x,y,name,opening_hours]]}"""
import json, math, sys
sys.path.insert(0, ".")
from build_network import blocks, fields, packed, zz, R

NO = ("no", "private")
def ebike_rule(t):
    for k in ("electric_bicycle", "bicycle:electric", "ebike", "e_bike", "electric_bicycle:conditional"):
        v = t.get(k)
        if v in NO: return "no"
        if v in ("yes", "designated", "permissive"): return "yes"
    if t.get("motor_assist") in NO or t.get("bicycle:class3") in NO: return "no"
    return None

def main(src, out):
    nodes = {}; ways = []; pois = []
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
                            if tags: pois.append((xy, tags))
                elif f == 3:
                    keys = []; vals = []; refs = []
                    for ff, ww, vv in fields(v):
                        if ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: refs = packed(vv)
                    tags = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                    rule = ebike_rule(tags) if "highway" in tags else None
                    if rule or tags.get("shop") == "bicycle" or tags.get("amenity") == "charging_station":
                        r = []; cur = 0
                        for d in refs: cur += zz(d); r.append(cur)
                        ways.append((tags, r, rule))
    out_no = []; out_yes = []; charge = []; shops = []
    def ischarge(t):
        return t.get("amenity") == "charging_station" and (t.get("bicycle") in ("yes", "designated") or t.get("motorcar") == "no" or "e-bike" in t.get("name", "").lower() or "ebike" in t.get("name", "").lower())
    for xy, t in pois:
        if t.get("shop") == "bicycle": shops.append([int(xy[0]), int(xy[1]), t.get("name", "Bike shop"), t.get("opening_hours", "")])
        elif ischarge(t): charge.append([int(xy[0]), int(xy[1]), t.get("name", "E-bike charging")])
    for t, refs, rule in ways:
        pts = [nodes[r] for r in refs if r in nodes]
        if not pts: continue
        if rule:
            flat = []
            for x, y in pts: flat += [int(round(x)), int(round(y))]
            (out_no if rule == "no" else out_yes).append(flat)
        else:
            cx = sum(p[0] for p in pts) / len(pts); cy = sum(p[1] for p in pts) / len(pts)
            if t.get("shop") == "bicycle": shops.append([int(cx), int(cy), t.get("name", "Bike shop"), t.get("opening_hours", "")])
            elif ischarge(t): charge.append([int(cx), int(cy), t.get("name", "E-bike charging")])
    json.dump({"no": out_no, "yes": out_yes, "charge": charge, "shops": shops}, open(out, "w"), separators=(",", ":"))
    print("no", len(out_no), "yes", len(out_yes), "charge", len(charge), "shops", len(shops))

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
