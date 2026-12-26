#!/bin/bash
# Get the OpenStreetMap data for one region, cut to its box, into <work>/raw.pbf.
# Usage: bash tools/fetch_osm.sh <region-id> <bbox> <work-folder> <download-folder> <extract> [<extract> ...]
# Tries Geofabrik first. Geofabrik refuses connections from some shared cloud addresses (GitHub runners included),
# so if it can't be reached the same area comes from the OpenStreetMap France mirror (also updated daily).
# One source is used for the whole region, so two copies of a street never mix.
set -uo pipefail
ID="$1"; BBOX="$2"; W="$3"; C="$4"; shift 4
MIRROR="https://download.openstreetmap.fr/extracts/north-america"

get() {  # url file attempts
  local url="$1" f="$2" n="$3" k
  if [ -s "$f" ] && [ -z "$(find "$f" -mmin +1200)" ]; then return 0; fi   # ours is less than 20 hours old
  for k in $(seq 1 "$n"); do
    if curl -fsSL --connect-timeout 20 --speed-limit 20000 --speed-time 90 -o "$f.tmp" "$url" && osmium fileinfo "$f.tmp" >/dev/null 2>&1; then mv "$f.tmp" "$f"; return 0; fi
    rm -f "$f.tmp"; echo "  try $k of $n failed: $url"
    [ "$k" -lt "$n" ] && sleep $((k * ${RF_RETRY_WAIT:-15}))
  done
  return 1
}
cut_out() {  # big file -> small file
  osmium extract -b "$BBOX" -s smart --overwrite -o "$2" "$1"
}
geofabrik() {
  local e f parts=()
  for e in "$@"; do
    f="$C/$(echo "$e" | tr / _).osm.pbf"
    get "https://download.geofabrik.de/north-america/us/$e-latest.osm.pbf" "$f" 3 || return 1
    cut_out "$f" "$W/part_$(basename "$f")" || return 1
    parts+=("$W/part_$(basename "$f")")
  done
  if [ ${#parts[@]} -gt 1 ]; then osmium merge --overwrite -o "$W/raw.pbf" "${parts[@]}"; else cp "${parts[0]}" "$W/raw.pbf"; fi
}
mirror() {
  local p f
  case "$ID" in
    chicago) p=us-midwest/illinois ;;
    minneapolis) p=us-midwest ;;
    denver) p=us-west/colorado ;;
    sfbay|losangeles) p=us-west/california ;;
    seattle|portland) p=us-west ;;
    nyc|philadelphia|pittsburgh|boston) p=us-northeast ;;
    dc) p=us-south ;;
    *) echo "  no mirror listed for $ID"; return 1 ;;
  esac
  f="$C/mirror_$(echo "$p" | tr / _).osm.pbf"
  get "$MIRROR/$p-latest.osm.pbf" "$f" 5 && cut_out "$f" "$W/raw.pbf"
}
geofabrik "$@" && { echo "  map data from Geofabrik"; exit 0; }
echo "  Geofabrik isn't reachable from here; using the OpenStreetMap France mirror"
mirror && { echo "  map data from the mirror"; exit 0; }
echo "  no map data could be downloaded"; exit 1
