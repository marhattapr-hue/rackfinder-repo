#!/bin/bash
# Build Rackfinder's data for one region from OpenStreetMap extracts.
# Usage:  bash build_region.sh <region-id> <osm1.pbf> [osm2.pbf ...]
#   e.g.  bash build_region.sh chicago ~/Downloads/illinois-latest.osm.pbf
# Region settings live in regions/<id>.json (bounding box, core city areas, downtown points).
# Output goes to out/<id>/; copy that folder to the site as regions/<id>/ (DC stays at the site's root).
# Needs python3 with numpy. Takes 10-40 minutes per region on a laptop.
set -e
cd "$(dirname "$0")"
ID="$1"; shift
[ -f "regions/$ID.json" ] || { echo "No regions/$ID.json"; exit 1; }
export RF_REGION="$PWD/regions/$ID.json"
OUT="out/$ID"; mkdir -p "$OUT/tiles"
echo "1/8 Clipping the map extracts to the region"
python3 -E -s clip_pbf.py "$OUT/region.pbf" "$@"
echo "2/8 Street and path network for bikes and walking"
python3 -E -s build_network.py "$OUT/region.pbf" "$OUT/network.json" "${CITY_LANES:-}"
echo "3/8 Background map: water, parks and rail"
python3 -E -s build_base.py "$OUT/region.pbf" "$OUT/base.json"
echo "4/8 Splitting the network into tiles"
python3 -E -s tile_data.py "$OUT/network.json" "$OUT/base.json" "$OUT"
echo "5/8 Transit lines and stops"
python3 -E -s build_transit.py "$OUT/region.pbf" "$OUT/network.json" "$OUT/transit.json" || echo "   (transit needs this region's agencies added to build_transit.py; see CITIES.md)"
echo "6/8 Roads for driving and park and ride"
python3 -E -s build_drive.py "$OUT/region.pbf" "$OUT/drive.json"
echo "7/8 E-bike charging, bike shops, lane arrows"
python3 -E -s build_ebike.py "$OUT/region.pbf" "$OUT/ebike.json"
python3 -E -s build_turnlanes.py "$OUT/region.pbf" "$OUT/turnlanes.json"
python3 -E -s lanes_from_net.py "$OUT/network.json" "$OUT/lanes.json"
echo "8/8 Bike racks and searchable places"
python3 -E -s build_osm_racks.py "$OUT/region.pbf" "${CITY_RACKS_JSON:-}" "$OUT/racks.json" || true
python3 -E -s build_places.py "$OUT/region.pbf" "$OUT/places.json"
python3 -E -s split_places.py "$OUT/places.json" "$OUT"
cp "regions/$ID.json" "$OUT/region.json"
echo "Done: $OUT"
