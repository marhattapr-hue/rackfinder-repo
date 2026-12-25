#!/bin/bash
# Rebuild one region's data from the official sources, straight into the site folder.
# Usage: bash tools/refresh_region.sh <region-id> <site-folder>
# Needs: python3, osmium-tool (sudo apt-get install osmium-tool), curl. Optional: MAPILLARY_TOKEN in the environment.
# What it does, in order:
#   1. downloads the region's states from Geofabrik (OpenStreetMap, refreshed daily) and cuts out the region with osmium (seconds)
#   2. streets, bike lanes, map, tiles, racks, address search          (skipped for Washington, which uses DC's own open data)
#   3. transit: the agencies' official GTFS timetables from the Mobility Database; OpenStreetMap routes if none can be fetched
#   4. driving roads and park and ride, e-bike charging and shops, lane arrows
#   5. lane arrows from Mapillary street photos where OpenStreetMap has none (only with MAPILLARY_TOKEN)
set -euo pipefail
ID="$1"; SITE="$(cd "$2" && pwd)"; T="$(cd "$(dirname "$0")" && pwd)"
W="${RF_WORK:-$HOME/rf-work}/$ID"; C="${RF_WORK:-$HOME/rf-work}/geofabrik"; mkdir -p "$W" "$C"
export RF_REGION="$T/regions/$ID.json"
OUT="$SITE"; [ "$ID" != "dc" ] && OUT="$SITE/regions/$ID"; mkdir -p "$OUT"
PY="python3 -E -s"
log(){ echo "[$(date +%H:%M:%S)] $ID: $*"; }
read -r BBOX EXTS < <($PY -c "import json,sys; c=json.load(open('$RF_REGION')); b=c['bbox']; print(','.join(map(str,b)), ' '.join(c['osm_extracts']))")
log "map data for $EXTS"
parts=()
for e in $EXTS; do
  f="$C/$(echo $e | tr / _).osm.pbf"
  # Geofabrik updates daily; download only if ours is older than 20 hours
  if [ ! -s "$f" ] || [ -n "$(find "$f" -mmin +1200)" ]; then curl -fsSL --retry 3 -o "$f.tmp" "https://download.geofabrik.de/north-america/us/$e-latest.osm.pbf" && mv "$f.tmp" "$f"; fi
  osmium extract -b "$BBOX" -s smart --overwrite -o "$W/$(basename "$f")" "$f"; parts+=("$W/$(basename "$f")")
done
if [ ${#parts[@]} -gt 1 ]; then osmium merge --overwrite -o "$W/raw.pbf" "${parts[@]}"; else cp "${parts[0]}" "$W/raw.pbf"; fi
$PY "$T/clip_pbf.py" "$W/region.pbf" "$W/raw.pbf"
log "streets"
$PY "$T/build_network.py" "$W/region.pbf" "$W/network.json"
if [ "$ID" != "dc" ]; then
  $PY "$T/lanes_from_net.py" "$W/network.json" "$OUT/lanes.json"
  $PY "$T/build_base.py" "$W/region.pbf" "$W/base.json"
  rm -rf "$OUT/tiles"; $PY "$T/tile_data.py" "$W/network.json" "$W/base.json" "$OUT"
  CR=""; [ -s "$T/data/${ID}_racks_city.json" ] && CR="$T/data/${ID}_racks_city.json"
  $PY "$T/build_osm_racks.py" "$W/region.pbf" "$CR" "$OUT/racks.json"
  $PY "$T/build_places.py" "$W/region.pbf" "$W/places.json"
  rm -f "$OUT"/places_addr*.json; $PY "$T/split_places.py" "$W/places.json" "$OUT"
  cp "$RF_REGION" "$OUT/region.json"
fi
log "transit"
rm -rf "$W/gtfs"
if $PY "$T/fetch_gtfs.py" "$W/gtfs" && ls "$W"/gtfs/*.zip >/dev/null 2>&1; then
  $PY "$T/build_gtfs.py" "$W/network.json" "$W/transit.json" "$W"/gtfs/*.zip
  cp "$W/gtfs/feeds.json" "$OUT/feeds.json"
else
  $PY "$T/build_transit.py" "$W/region.pbf" "$W/network.json" "$W/transit.json"
fi
# never replace good timetables with an empty file
if [ "$($PY -c "import json;print(len(json.load(open('$W/transit.json'))['patterns']))")" -gt 0 ]; then cp "$W/transit.json" "$OUT/transit.json"; fi
log "driving, e-bikes, lane arrows"
$PY "$T/build_drive.py" "$W/region.pbf" "$OUT/drive.json"
$PY "$T/build_ebike.py" "$W/region.pbf" "$OUT/ebike.json"
$PY "$T/build_turnlanes.py" "$W/region.pbf" "$OUT/turnlanes.json"
if [ -n "${MAPILLARY_TOKEN:-}" ]; then
  log "Mapillary street photos"
  $PY "$T/build_mapillary.py" "$W/mapillary.json" && $PY "$T/merge_mly_lanes.py" "$W/network.json" "$W/mapillary.json" "$OUT/turnlanes.json"
fi
log "done"
