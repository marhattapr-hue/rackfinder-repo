"""For any region missing from this build, copy its files from the live site (so one failed city doesn't vanish).
If the live site can't be read, this stops with an error and nothing is published, so the live site stays as it is.
Usage: python3 keep_live.py <site url> <site folder> <region ids...>"""
import hashlib, json, os, subprocess, sys, time, urllib.error, urllib.request
UA = "Mozilla/5.0 (compatible; UrbaNavi-data-build/1.0)"   # Cloudflare turns away Python's default name with a 403

def get(url):
    err = None
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r: return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404: raise
            err = e
        except Exception as e: err = e
        p = subprocess.run(["curl", "-fsSL", "--max-time", "120", url], capture_output=True)   # a second way in
        if p.returncode == 0: return p.stdout
        time.sleep(float(os.environ.get("RF_RETRY_WAIT", 5)) * (k + 1))
    raise err

def main(base, site, ids):
    base = base.strip().rstrip("/")
    missing = [r for r in ids if r != "dc" and not os.path.exists(os.path.join(site, "regions", r, "region.json"))]
    if not missing: print("every city is in this build"); return
    if not base: sys.exit("SITE_URL isn't set, so these cities can't be kept: " + " ".join(missing))
    try: files = json.loads(get(base + "/manifest.json"))["files"]
    except (urllib.error.HTTPError, ValueError) as e:
        if isinstance(e, ValueError) or e.code == 404: print("new site, nothing to keep yet"); return
        sys.exit("Couldn't read the live site (%s). Not publishing, so its cities aren't lost." % e)
    except Exception as e: sys.exit("Couldn't read the live site (%s). Not publishing, so its cities aren't lost." % e)
    for rid in missing:
        fs = [f for f in files if f.startswith("regions/%s/" % rid)]
        print(rid, "isn't in this build:", "keeping %d files from the live site" % len(fs) if fs else "not on the live site either")
        for f in fs:
            try: b = get(base + "/" + f)
            except Exception as e: sys.exit("Couldn't copy %s (%s). Not publishing, so the live site stays as it is." % (f, e))
            if hashlib.sha1(b).hexdigest()[:12] != files[f]: sys.exit("%s didn't arrive intact. Not publishing, so the live site stays as it is." % f)
            dest = os.path.join(site, f); os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as fh: fh.write(b)

if __name__ == "__main__": main(sys.argv[1], sys.argv[2], sys.argv[3:])
