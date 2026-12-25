import csv, json, sys

src, out = sys.argv[1], sys.argv[2]
rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
lines = []
for x in rows:
    rec = [round(float(x["X"]), 1), round(float(x["Y"]), 1), x["ANC_ID"], int(x["OBJECTID"])]
    lines.append(json.dumps(rec, separators=(",", ":")))
with open(out, "w") as f:
    f.write("[\n" + ",\n".join(lines) + "\n]\n")
print(len(lines), "records")
