"""Download the official GTFS timetables for one region from the Mobility Database catalog (MobilityData).
Usage: RF_REGION=regions/<id>.json python3 -E -s fetch_gtfs.py outdir/
Picks every active GTFS Schedule feed whose area overlaps the region and isn't far bigger than it (so national
and intercity feeds like Amtrak or Greyhound are left out), downloads each feed's latest copy (hosted by the
Mobility Database, no key needed), and writes outdir/feeds.json listing what was used and each feed's license.
A region file can force feeds in or out with "gtfs_include": ["mdb-123"] and "gtfs_exclude": ["mdb-456"]."""
import csv, io, json, os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from region_cfg import CFG

CATALOG = "https://files.mobilitydatabase.org/feeds_v2.csv"
MAX_AREA = 40          # a feed may cover at most 40x the region's area

def col(row, *names):
    for n in names:
        for k in row:
            if k == n or k.endswith("." + n) or k.endswith(n):
                if row[k]: return row[k]
    return ""

def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    b = CFG["bbox"]; area = (b[2] - b[0]) * (b[3] - b[1])
    inc = set(CFG.get("gtfs_include", [])); exc = set(CFG.get("gtfs_exclude", []))
    print("catalog", CATALOG)
    raw = urllib.request.urlopen(urllib.request.Request(CATALOG, headers={"User-Agent": "Rackfinder data build"}), timeout=120).read().decode("utf-8-sig")
    picked = []
    for row in csv.DictReader(io.StringIO(raw)):
        fid = row.get("id", "")
        if row.get("data_type") != "gtfs" or fid in exc: continue
        if row.get("status", "active") not in ("", "active") and fid not in inc: continue
        try:
            la0 = float(col(row, "minimum_latitude")); la1 = float(col(row, "maximum_latitude"))
            lo0 = float(col(row, "minimum_longitude")); lo1 = float(col(row, "maximum_longitude"))
        except ValueError:
            if fid not in inc: continue
            la0 = la1 = lo0 = lo1 = 0
        if fid not in inc:
            if lo1 < b[0] or lo0 > b[2] or la1 < b[1] or la0 > b[3]: continue
            if (lo1 - lo0) * (la1 - la0) > MAX_AREA * area: continue
            if "flex" in (row.get("features", "") + row.get("name", "")).lower(): continue
        url = col(row, "urls.latest", "latest") or col(row, "urls.direct_download", "direct_download")
        if not url: continue
        picked.append({"id": fid, "provider": row.get("provider", ""), "name": row.get("name", ""), "url": url, "license": col(row, "urls.license", "license")})
    got = []
    for f in picked:
        dest = os.path.join(outdir, f["id"] + ".zip")
        try:
            with urllib.request.urlopen(urllib.request.Request(f["url"], headers={"User-Agent": "Rackfinder data build"}), timeout=300) as r, open(dest, "wb") as fh:
                fh.write(r.read())
            f["file"] = dest; got.append(f); print("  ok", f["id"], f["provider"], os.path.getsize(dest) // 1024, "KB")
        except Exception as e:
            print("  skipped", f["id"], f["provider"], e)
    json.dump(got, open(os.path.join(outdir, "feeds.json"), "w"), indent=1)
    print(len(got), "feeds for", CFG["id"])

if __name__ == "__main__":
    main(sys.argv[1])
