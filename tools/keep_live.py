"""For any region missing from this build, copy its files from the live site (so one failed city doesn't vanish).
Usage: python3 keep_live.py <site url> <site folder> <region ids...>"""
import json, os, sys, urllib.request
base, site, ids = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3:]
if not base: sys.exit(0)
try: man = json.load(urllib.request.urlopen(base + "/manifest.json", timeout=60))
except Exception as e: print("no live manifest:", e); sys.exit(0)
for rid in ids:
    if rid == "dc": continue
    if os.path.exists(os.path.join(site, "regions", rid, "region.json")): continue
    files = [f for f in man["files"] if f.startswith("regions/%s/" % rid)]
    print(rid, "missing from this build: copying", len(files), "files from the live site")
    for f in files:
        dest = os.path.join(site, f); os.makedirs(os.path.dirname(dest), exist_ok=True)
        with urllib.request.urlopen(base + "/" + f, timeout=120) as r, open(dest, "wb") as fh: fh.write(r.read())
