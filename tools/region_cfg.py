"""Which region the data builders work on. Set RF_REGION to a config file (tools/regions/<id>.json);
without it the builders use Washington and Baltimore, as before."""
import json, os, math
DEFAULT = {"id": "dc", "name": "Washington and Baltimore", "bbox": [-78.05, 38.25, -76.30, 39.75], "lat0": 38.9,
           "addr_areas": [[-77.125, 38.79, -76.905, 38.996], [-77.175, 38.785, -77.03, 38.94], [-76.715, 39.195, -76.525, 39.375]],
           "official_racks_area": [[-77.0410, 38.9955], [-76.9094, 38.8929], [-77.0391, 38.7916], [-77.1199, 38.9343]],
           "cores": [[-77.03, 38.900, 1], [-76.613, 39.288, 0.7]]}
def load():
    p = os.environ.get("RF_REGION")
    if not p: return DEFAULT
    c = dict(DEFAULT); c.update(json.load(open(p)))
    if "official_racks_area" not in json.load(open(p)): c["official_racks_area"] = []
    return c
CFG = load()
COS0 = math.cos(math.radians(CFG["lat0"]))
def in_poly(lon, lat, Q=None):
    Q = CFG["official_racks_area"] if Q is None else Q
    c = False; j = len(Q) - 1
    for i in range(len(Q)):
        if ((Q[i][1] > lat) != (Q[j][1] > lat)) and lon < (Q[j][0] - Q[i][0]) * (lat - Q[i][1]) / (Q[j][1] - Q[i][1]) + Q[i][0]: c = not c
        j = i
    return c
