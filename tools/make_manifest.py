"""manifest.json: a short fingerprint of every file on the site, so the app downloads a file again only when it changed.
Usage: python3 make_manifest.py <site folder>   (run after every data update, before publishing)"""
import hashlib, json, os, sys, time
site = sys.argv[1]; files = {}
for a, _, fs in os.walk(site):
    if "/tools" in a.replace(site, "", 1) or "/.git" in a: continue
    for f in fs:
        p = os.path.join(a, f); r = os.path.relpath(p, site).replace(os.sep, "/")
        if r in ("manifest.json", "sw.js", "_headers") or r.startswith((".", "tools/")): continue
        files[r] = hashlib.sha1(open(p, "rb").read()).hexdigest()[:12]
v = hashlib.sha1(json.dumps(files, sort_keys=True).encode()).hexdigest()[:12]
json.dump({"v": v, "built": time.strftime("%Y-%m-%d"), "files": files}, open(os.path.join(site, "manifest.json"), "w"), separators=(",", ":"))
print("manifest", v, len(files), "files")
