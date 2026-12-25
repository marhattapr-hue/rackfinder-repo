"""Split places.json so no file is over about 10 MB (hosts and the Claude preview cap file sizes).
Usage: python3 -I split_places.py places.json outdir"""
import json, os, sys
src, out = sys.argv[1], sys.argv[2]
j = json.load(open(src)); addr = j["addr"]; n = max(1, -(-len(addr) // 250000))
parts = []
for k in range(n):
    name = "places_addr%d.json" % (k + 1); parts.append(name)
    with open(os.path.join(out, name), "w") as fh: json.dump(addr[k::n], fh, separators=(",", ":"))
j["addr"] = []; j["parts"] = parts
with open(os.path.join(out, "places.json"), "w") as fh: json.dump(j, fh, separators=(",", ":"), ensure_ascii=False)
print({f: os.path.getsize(os.path.join(out, f)) for f in ["places.json"] + parts})
