# Adding more cities

Rackfinder's data builders now read a region file (`regions/<id>.json`) instead of being fixed to Washington and Baltimore. Twelve regions are set up: Washington and Baltimore (live) plus New York, Chicago, Boston, Philadelphia, the San Francisco Bay Area, Seattle, Portland, Los Angeles, Minneapolis–St. Paul, Denver and Pittsburgh.

## What each city needs

1. **OpenStreetMap extract** (free, from Geofabrik's North America pages): the state files listed under `osm_extracts` in the region file, for example `illinois-latest.osm.pbf` for Chicago. Put them in Downloads.
2. **Run the builder:** `bash build_region.sh chicago ~/Downloads/illinois-latest.osm.pbf`. It clips the region, builds the bike/walk network and tiles, the background map, transit, the driving network, e-bike extras, racks and the address search.
3. **City bike racks and lanes (optional but better):** most cities publish rack locations and bike lanes as open data (`racks` in the region file). They need converting to Rackfinder's format (`racks.json` rows `[x, y, area, id]`, `lanes.json` like DC's) and passing as `CITY_RACKS_JSON=...` and `CITY_LANES=...`. Without them, racks and lane types come from OpenStreetMap, and the lane overlay layer still needs building from the network (to do).
4. **Transit agencies:** add the region's networks (agency names as they appear in OpenStreetMap) to `mode_of()` in `build_transit.py`, with each mode's bike and e-bike rules and source links.
5. **Fares:** add the agencies' fare rules to the fare code in the app (`tripFare`); until then fares show as "not estimated".
6. **Live data:** each city's live transit API is listed under `live` (most need a free key, entered in the app like the WMATA key). Bikeshare live data uses GBFS (`gbfs`).
7. **Publish:** copy `out/<id>/` to the site as `regions/<id>/`. The app's region picker (About > Region) turns the city on once its files are there.

Gas prices and the traffic model's downtown points (`cores`) come from the region file too.
