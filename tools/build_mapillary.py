"""Street-photo map data from Mapillary for one region: painted lane arrows, bike symbols and turn signs.
Usage: MAPILLARY_TOKEN=MLY|... RF_REGION=regions/<id>.json python3 -E -s build_mapillary.py mapillary.json
Needs a free Mapillary access token (mapillary.com > Dashboard > Developers > Register application; the "client token").
Mapillary data is CC BY-SA 4.0: the app credits "Street photo data (c) Mapillary contributors".

Output {"a": [[x, y, kind, facing], ...], "s": [[x, y, kind, facing], ...]}
  a = painted arrows / symbols on the road: L R S SL SR LR U (left, right, straight, straight-or-left, ...), B (bike symbol), BL (bike lane text)
  s = signs: OL OR OS (only left/right/straight), NL NR (no left/right turn), BO (bicycles only), NB (no bicycles)
  facing = compass degrees the arrow/sign faces (Mapillary's aligned_direction), or -1 when unknown."""
import json, math, os, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from region_cfg import CFG

R = 6378137.0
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

def get(bbox, token, tries=4):
    q = {"fields": "id,object_value,geometry,aligned_direction", "bbox": ",".join("%.6f" % v for v in bbox),
         "object_values": ",".join(VALUES), "limit": str(LIMIT)}
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(q), headers={"Authorization": "OAuth " + token})
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r).get("data", [])
        except Exception as e:  # rate limits and timeouts: back off and retry
            wait = 2 ** k * 3
            print("  retry", bbox, e, "in", wait, "s"); time.sleep(wait)
    print("  gave up on", bbox); return []

def main(out):
    token = os.environ.get("MAPILLARY_TOKEN", "").strip()
    if not token: sys.exit("Set MAPILLARY_TOKEN to your Mapillary client token.")
    b = CFG["bbox"]; step = 0.05
    todo = []
    lo = b[0]
    while lo < b[2]:
        la = b[1]
        while la < b[3]:
            todo.append((lo, la, min(lo + step, b[2]), min(la + step, b[3]))); la += step
        lo += step
    seen = set(); A = []; S = []; calls = 0
    while todo:
        bb = todo.pop(); data = get(bb, token); calls += 1
        if len(data) >= LIMIT and bb[2] - bb[0] > 0.004:
            mx_, my_ = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
            todo += [(bb[0], bb[1], mx_, my_), (mx_, bb[1], bb[2], my_), (bb[0], my_, mx_, bb[3]), (mx_, my_, bb[2], bb[3])]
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
        if calls % 50 == 0: print(" ", calls, "requests,", len(todo), "areas left,", len(A), "markings,", len(S), "signs")
    with open(out, "w") as fh:
        json.dump({"src": "Mapillary contributors, CC BY-SA 4.0", "a": A, "s": S}, fh, separators=(",", ":"))
    print("mapillary", len(A), "road markings,", len(S), "signs,", calls, "requests")

if __name__ == "__main__":
    main(sys.argv[1])
