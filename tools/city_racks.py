"""A city's own bike-rack list (CSV from its open-data portal) as racks rows [x, y, neighborhood, id, spaces].
Usage: python3 -I city_racks.py <nyc|sf|chicago> racks.csv out.json
Known formats: NYC Open Data "Bicycle Parking", DataSF "Bicycle Parking Racks", Chicago "Bike Racks - Historical"."""
import csv, json, math, sys
R = 6378137.0
kind, src, out = sys.argv[1:4]
rows = []; seen = set()
for i, x in enumerate(csv.DictReader(open(src, encoding="utf-8-sig"))):
    try:
        if kind == "nyc": lat, lon, area, cap = float(x["Latitude"]), float(x["Longitude"]), x.get("NTAName", ""), 0
        elif kind == "sf":
            if x.get("LAT"): lat, lon = float(x["LAT"]), float(x["LON"])
            else: lon, lat = [float(c) for c in x["shape"].split("(")[1].split(")")[0].split()]
            area = x.get("analysis_neighborhood", ""); cap = int(x.get("SPACES") or 0)
        elif kind == "chicago": lat, lon, area, cap = float(x["Latitude"]), float(x["Longitude"]), x.get("Community Name", "").title(), 2 * int(x.get("TotInstall") or 1)
        else: sys.exit("unknown kind " + kind)
    except (ValueError, KeyError, IndexError):
        continue
    if not (-180 < lon < 180 and -85 < lat < 85) or abs(lat) < 1: continue
    k = (round(lon, 5), round(lat, 5))
    if k in seen: continue
    seen.add(k)
    rows.append([round(math.radians(lon) * R, 1), round(R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)), 1), area, len(rows) + 1, cap])
with open(out, "w") as fh:
    fh.write("[\n" + ",\n".join(json.dumps(r, separators=(",", ":"), ensure_ascii=False) for r in rows) + "\n]\n")
print(kind, len(rows), "city racks")
