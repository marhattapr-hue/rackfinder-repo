import json, math, sys

src, out = sys.argv[1], sys.argv[2]
R = 6378137.0
FIELDS = ["CONVENTIONAL", "BUFFERED", "PROTECTED", "DUAL_PROTECTED", "DUAL_BUFFERED", "CONTRAFLOW"]
CODE = {None: "0", "IB": "1", "OB": "2", "BD": "3"}

g = json.load(open(src, encoding="utf-8"))
lines = []
stats = {}
for f in g["features"]:
    p = f["properties"]
    codes = "".join(CODE.get(p.get("BIKELANE_" + k), "0") for k in FIELDS)
    pts = []
    for c in f["geometry"]["coordinates"]:
        lng, lat = c[0], c[1]
        pts.append(round(lng * math.pi / 180 * R, 1))
        pts.append(round(R * math.log(math.tan(math.pi / 4 + lat * math.pi / 360)), 1))
    rec = [
        p.get("ROUTENAME") or "",
        round(p.get("LENGTH") or 0, 1),
        p.get("TOTALBIKELANES") or 0,
        p.get("TOTALBIKELANEWIDTH") or 0,
        p.get("ANC_ID") or "",
        codes,
        pts,
    ]
    lines.append(json.dumps(rec, separators=(",", ":")))
    for i, k in enumerate(FIELDS):
        if codes[i] != "0":
            stats[k] = stats.get(k, 0) + (p.get("LENGTH") or 0)

with open(out, "w") as fh:
    fh.write("[\n" + ",\n".join(lines) + "\n]\n")
print(len(lines), "segments")
print({k: round(v / 1609.344, 1) for k, v in stats.items()}, "miles")
