"""Street-photo map data from Mapillary for one region: painted lane arrows, bike symbols and turn signs.
Usage: MAPILLARY_TOKEN=MLY|... RF_REGION=regions/<id>.json python3 -E -s build_mapillary.py mapillary.json [network.json]
Needs a free Mapillary access token (mapillary.com > Dashboard > Developers > Register application; the "client token").
Mapillary data is CC BY-SA 4.0: the app credits "Street photo data (c) Mapillary contributors".

Output {"a": [[x, y, kind, facing], ...], "s": [[x, y, kind, facing], ...]}
  a = painted arrows / symbols on the road: L R S SL SR LR U (left, right, straight, straight-or-left, ...), B (bike symbol), BL (bike lane text)
  s = signs: OL OR OS (only left/right/straight), NL NR (no left/right turn), BO (bicycles only), NB (no bicycles)
  facing = compass degrees the arrow/sign faces (Mapillary's aligned_direction), or -1 when unknown."""
import json, math, os, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from region_cfg import CFG

R = 6378137.0
CAR = {0, 2, 3, 4, 5, 8, 9}   # street classes with cars, as in merge_mly_lanes.py
ARROWS = {
    "marking--discrete--arrow--left": "L", "marking--discrete--arrow--right": "R", "marking--discrete--arrow--straight": "S",
    "marking--discrete--arrow--split-left-or-straight": "SL", "marking--discrete--arrow--split-right-or-straight": "SR",
    "marking--discrete--arrow--split-left-or-right": "LR", "marking--discrete--arrow--u-turn": "U",
    "marking--discrete--symbol--bicycle": "B", "marking--discrete--text": None,
}
SIGNS = {
    "regulatory--turn-left--g1": "OL", "regulatory--turn-left--g2": "OL", "regulatory--turn-right--g1": "OR", "regulatory--turn-right--g2": "OR",
    "regulatory--go-straight--g1": "OS", "regulatory--no-left-turn--g1": "NL", "regulatory--no-left-turn--g2": "NL",
    "regulatory--no-right-turn--g1": "NR", "regulatory--no-right-turn--g2": "NR", "regulatory--bicycles-only--g1": "BO",
    "regulatory--bicycles-only--g2": "BO", "regulatory--no-bicycles--g1": "NB", "regulatory--no-bicycles--g2": "NB",
}
VALUES = [k for k, v in ARROWS.items() if v] + list(SIGNS)
API = "https://graph.mapillary.com/map_features"
LIMIT = 2000
STEP = 0.005           # degrees. Bigger squares time out on Mapillary's side; these answer in a few seconds
THREADS = 24
MINUTES = float(os.environ.get("MAPILLARY_MINUTES") or 30)

class Refused(Exception): pass

def get(bbox, token):
    """Features in one square, or None if Mapillary couldn't answer."""
    q = {"fields": "id,object_value,geometry,aligned_direction", "bbox": ",".join("%.6f" % v for v in bbox),
         "object_values": ",".join(VALUES), "limit": str(LIMIT)}
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(q), headers={"Authorization": "OAuth " + token})
    for k in range(2):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r).get("data", [])
        except urllib.error.HTTPError as e:
            if e.code in (401, 403): raise Refused("Mapillary refused the token (HTTP %d)" % e.code)
            if k == 0: time.sleep(10 if e.code == 429 else 2)
        except Exception:
            if k == 0: time.sleep(2)
    return None

def squares(b, netf):
    """The squares to ask for: those with car intersections, busiest first (or all of them without a network file)."""
    if not netf:
        nx = math.ceil((b[2] - b[0]) / STEP); ny = math.ceil((b[3] - b[1]) / STEP)
        return [(i, j) for i in range(nx) for j in range(ny)]
    net = json.load(open(netf)); N = net["nodes"]; deg = {}
    for e in net["edges"]:
        if e[4] in CAR: deg[e[0]] = deg.get(e[0], 0) + 1; deg[e[1]] = deg.get(e[1], 0) + 1
    count = {}
    for n, d in deg.items():
        if d < 3: continue
        lo = math.degrees(N[2 * n] / R); la = math.degrees(2 * math.atan(math.exp(N[2 * n + 1] / R)) - math.pi / 2)
        if not (b[0] <= lo < b[2] and b[1] <= la < b[3]): continue
        c = (int((lo - b[0]) / STEP), int((la - b[1]) / STEP)); count[c] = count.get(c, 0) + 1
    return sorted(count, key=lambda c: -count[c])

def main(out, netf=None):
    token = os.environ.get("MAPILLARY_TOKEN", "").strip()
    if not token: sys.exit("Set MAPILLARY_TOKEN to your Mapillary client token.")
    b = CFG["bbox"]; todo = squares(b, netf); end = time.time() + MINUTES * 60
    print(" ", len(todo), "squares to check, up to", round(MINUTES), "minutes")
    seen = set(); A = []; S = []; done = failed = 0

    def one(c):
        if time.time() > end: return "late"
        x0 = b[0] + c[0] * STEP; y0 = b[1] + c[1] * STEP
        d = get((x0, y0, x0 + STEP, y0 + STEP), token)
        if d is not None and len(d) < LIMIT: return d
        h = STEP / 2; res = []; ok = False      # too much or no answer: ask for its four quarters
        for qx in (x0, x0 + h):
            for qy in (y0, y0 + h):
                if time.time() > end: break
                q = get((qx, qy, qx + h, qy + h), token)
                if q is not None: ok = True; res += q
        return res if ok else None

    pool = ThreadPoolExecutor(THREADS)
    try:
        for data in pool.map(one, todo):
            if data == "late": continue
            done += 1
            if data is None:
                failed += 1
                if failed >= 60 and failed == done: print("  Mapillary isn't answering; stopping"); break
                continue
            for f in data:
                if f.get("id") in seen: continue
                seen.add(f.get("id"))
                v = f.get("object_value", ""); g = (f.get("geometry") or {}).get("coordinates")
                if not g: continue
                x = math.radians(g[0]) * R; y = R * math.log(math.tan(math.pi / 4 + math.radians(g[1]) / 2))
                d = f.get("aligned_direction"); d = round(d) % 360 if isinstance(d, (int, float)) else -1
                if v in ARROWS and ARROWS[v]: A.append([round(x, 1), round(y, 1), ARROWS[v], d])
                elif v in SIGNS: S.append([round(x, 1), round(y, 1), SIGNS[v], d])
            if done % 500 == 0: print(" ", done, "of", len(todo), "squares,", len(A), "markings,", len(S), "signs")
    except Refused as e:
        sys.exit("  " + str(e))
    finally:
        end = 0; pool.shutdown(wait=True, cancel_futures=True)
    with open(out, "w") as fh:
        json.dump({"src": "Mapillary contributors, CC BY-SA 4.0", "a": A, "s": S}, fh, separators=(",", ":"))
    print("mapillary", len(A), "road markings,", len(S), "signs;", done, "of", len(todo), "squares checked,", failed, "without an answer")

if __name__ == "__main__":
    main(*sys.argv[1:3])
