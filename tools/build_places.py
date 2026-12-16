"""Extract addresses and named places from an OSM .pbf into places.json (pure python).
Usage: python3 -I build_places.py in.pbf places.json
Output: {"streets":[names], "cats":[names], "addr":[[streetIdx, "num", x, y],...],
         "poi":[[name, catIdx, x, y, streetIdx or -1, "num"],...]}   (x,y web-mercator metres, integers)
"""
import json, math, sys
sys.path.insert(0, __import__("os").path.dirname(__file__) or ".")
from build_network import blocks, fields, packed, zz, R

POI_KEYS = ["amenity", "shop", "tourism", "leisure", "historic", "office", "railway", "public_transport", "craft", "healthcare"]
SKIP = {"bench", "waste_basket", "bicycle_parking", "parking_space", "parking_entrance", "vending_machine", "post_box",
        "recycling", "telephone", "shelter", "drinking_water", "toilets", "clock", "bbq", "fountain", "loading_dock",
        "motorcycle_parking", "parking", "bus_stop", "bicycle_repair_station", "waste_disposal", "give_box", "device_charging_station",
        "charging_station", "atm", "public_bookcase", "grit_bin", "lounger", "picnic_table", "table", "dog_toilet", "bollard", "stop", "platform", "stop_position", "halt"}
SKIP_LEISURE = {"pitch", "picnic_table", "playground", "fitness_station", "bleachers", "slipway", "marina", "dog_park", "garden", "track", "swimming_pool", "firepit", "bird_hide", "outdoor_seating", "common"}

def main(src, out):
    nodes = {}
    items = []   # (kind, tags, x, y) kind 'n' node, 'w' way(centroid later)
    ways = []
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
                        lat = (lat_off + gran * la) * 1e-9 * math.pi / 180
                        lon = (lon_off + gran * lo) * 1e-9 * math.pi / 180
                        x = lon * R; y = R * math.log(math.tan(math.pi / 4 + lat / 2))
                        nodes[nid] = (x, y)
                        tags = None
                        if kv:
                            tags = {}
                            while p < len(kv) and kv[p] != 0:
                                tags[strings[kv[p]]] = strings[kv[p + 1]]; p += 2
                            p += 1
                            if not tags: tags = None
                        if tags: items.append((tags, x, y))
                elif f == 3:
                    wid = 0; keys = []; vals = []; refs = []
                    for ff, ww, vv in fields(v):
                        if ff == 1: wid = vv
                        elif ff == 2: keys = packed(vv)
                        elif ff == 3: vals = packed(vv)
                        elif ff == 8: refs = packed(vv)
                    tags = {strings[k]: strings[x] for k, x in zip(keys, vals)}
                    if "addr:housenumber" in tags or ("name" in tags and any(k in tags for k in POI_KEYS + ["building", "place"])):
                        r = []; cur = 0
                        for d in refs:
                            cur += zz(d); r.append(cur)
                        ways.append((tags, r))
    for tags, r in ways:
        pts = [nodes[i] for i in r if i in nodes]
        if not pts: continue
        items.append((tags, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)))
    print("tagged items", len(items))

    streets = {}; cats = {}
    def sidx(n):
        if n not in streets: streets[n] = len(streets)
        return streets[n]
    def cidx(n):
        if n not in cats: cats[n] = len(cats)
        return cats[n]
    addr = []; poi = []; seen = set()
    from build_osm_racks import in_dc
    def town(tags, x, y):
        lon = math.degrees(x / R); lat = math.degrees(2 * math.atan(math.exp(y / R)) - math.pi / 2)
        if in_dc(lon, lat): return ""
        c = tags.get("addr:city")
        if c: return c
        from region_cfg import CFG
        if CFG["id"] != "dc": return ""
        if -76.715 <= lon <= -76.525 and 39.195 <= lat <= 39.375: return "Baltimore"
        return "Alexandria" if lat < 38.835 else "Arlington"
    for tags, x, y in items:
        st = tags.get("addr:street"); num = tags.get("addr:housenumber")
        if st:
            tw = town(tags, x, y)
            if tw: st = st + ", " + tw
        name = tags.get("name")
        if st and num and not name:
            key = (st, num)
            if key in seen: continue
            seen.add(key)
            addr.append([sidx(st), num, round(x), round(y)])
            continue
        if not name: continue
        cat = None
        for k in POI_KEYS:
            v = tags.get(k)
            if k == "railway" and v not in ("station", "subway_entrance"): continue
            if v and v not in SKIP and not (k == "leisure" and v in SKIP_LEISURE) and v != "yes":
                cat = v if k in ("amenity", "shop", "tourism", "leisure", "historic") else k + ":" + v; break
        if cat is None and tags.get("place") in ("neighbourhood", "suburb", "quarter", "square"): cat = "neighborhood"
        if cat is None and tags.get("building") and st and num: cat = "building"
        if cat is None: continue
        if cat == "building" and not (st and num): continue
        key = (name, round(x / 30), round(y / 30))
        if key in seen: continue
        seen.add(key)
        poi.append([name, cidx(cat), round(x), round(y), sidx(st) if st else -1, num or ""])
        if st and num and (st, num) not in seen:
            seen.add((st, num)); addr.append([sidx(st), num, round(x), round(y)])
    o = {"streets": [k for k, _ in sorted(streets.items(), key=lambda kv: kv[1])], "cats": [k for k, _ in sorted(cats.items(), key=lambda kv: kv[1])], "addr": addr, "poi": poi}
    with open(out, "w") as fh:
        fh.write('{"streets":' + json.dumps(o["streets"], separators=(",", ":")) + ',\n"cats":' + json.dumps(o["cats"], separators=(",", ":")) +
                 ',\n"addr":[\n' + ",\n".join(json.dumps(a, separators=(",", ":")) for a in addr) +
                 '],\n"poi":[\n' + ",\n".join(json.dumps(a, separators=(",", ":"), ensure_ascii=False) for a in poi) + "]}\n")
    print("streets", len(streets), "addr", len(addr), "poi", len(poi))
    from collections import Counter
    print(Counter(p[1] for p in poi).most_common(0), [ (cats_k, c) for cats_k, c in Counter(o["cats"][p[1]] for p in poi).most_common(25)])

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
