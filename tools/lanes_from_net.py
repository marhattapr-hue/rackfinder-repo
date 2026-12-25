"""lanes.json (the bike-lane map layer) from the street network's OpenStreetMap bike tags, for cities without their own lane file.
Usage: python3 -I lanes_from_net.py network.json lanes.json
Rows: [street, length m, lanes, width, area, codes, flat x,y list]; codes are 6 digits for
conventional, buffered, protected, two-way protected, two-way buffered, contraflow (0 none, 1 with the line, 2 against it, 3 both)."""
import json, sys
net = json.load(open(sys.argv[1])); N = net["nodes"]; names = net["names"]
rows = []
for u, v, ln, nm, hw, perm, ff, fb, fl, g in net["edges"]:
    if hw in (6, 7): continue                      # paths draw from the street tiles
    lane = (ff == 2) * 1 + (fb == 2) * 2
    prot = (ff == 4) * 1 + (fb == 4) * 2
    two = 3 if fl & 12 else 0
    contra = (fl & 1) * 1 + ((fl & 2) >> 1) * 2
    if not (lane or prot or two or contra): continue
    if two: prot = 0
    px, py = N[2 * u], N[2 * u + 1]; pts = [round(px, 1), round(py, 1)]
    for k in range(0, len(g), 2): px += g[k] / 10; py += g[k + 1] / 10; pts += [round(px, 1), round(py, 1)]
    pts += [round(N[2 * v], 1), round(N[2 * v + 1], 1)]
    codes = "%d0%d%d0%d" % (lane, prot, two, contra)
    rows.append([names[nm] if isinstance(nm, int) else nm, ln, (lane > 0) + (lane == 3), 0, "", codes, pts])
with open(sys.argv[2], "w") as fh:
    fh.write("[\n" + ",\n".join(json.dumps(r, separators=(",", ":")) for r in rows) + "\n]\n")
print(len(rows), "bike lane segments")
