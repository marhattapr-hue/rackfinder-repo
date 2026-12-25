#!/usr/bin/env bash
# Rebuild every data file for Rackfinder (Washington and Baltimore region).
# Needs Python 3 with numpy (pip install numpy). Takes about 20 to 40 minutes and 4 GB of memory.
#
# Inputs you download first:
#   Public_Bike_Racks.csv           DC Open Data > Public Bike Racks (CSV)
#   dc_bicycle_lanes.geojson        DC Open Data > Bicycle Lanes (GeoJSON)
#   From https://download.geofabrik.de/north-america/us.html :
#     district-of-columbia-latest.osm.pbf  maryland-latest.osm.pbf  virginia-latest.osm.pbf  west-virginia-latest.osm.pbf
#
# Usage: ./refresh_data.sh Public_Bike_Racks.csv dc_bicycle_lanes.geojson OUTDIR dc.osm.pbf md.osm.pbf va.osm.pbf wv.osm.pbf
set -euo pipefail
CSV="$1"; LANES="$2"; OUT="$3"; shift 3
mkdir -p "$OUT"
python3 -I clip_pbf.py       "$OUT/region.osm.pbf" "$@"            # region box, only what the app uses
python3 -I build_data.py     "$CSV"   "$OUT/racks_dc.json"
python3 -I build_osm_racks.py "$OUT/region.osm.pbf" "$OUT/racks_dc.json" "$OUT/racks.json"
python3 -I build_lanes.py    "$LANES" "$OUT/lanes.json"
python3 -I build_network.py  "$OUT/region.osm.pbf" "$OUT/network.json" "$OUT/lanes.json"
python3 -I build_places.py   "$OUT/region.osm.pbf" "$OUT/places.json"
python3 -I build_base.py     "$OUT/region.osm.pbf" "$OUT/base.json"
python3 -I build_transit.py  "$OUT/region.osm.pbf" "$OUT/network.json" "$OUT/transit.json"
python3 -I tile_data.py      "$OUT/network.json" "$OUT/base.json" "$OUT"
echo "Done. Copy racks.json lanes.json places.json base0.json transit.json and the tiles folder into the site,"
echo "change VERSION in sw.js (for example rackfinder-v6), and upload the site folder again."
