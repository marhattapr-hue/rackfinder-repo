# UrbaNavi (formerly Rackfinder): put it on your iPhone

> New here, or setting up again as UrbaNavi? Start with **URBANAVI-SETUP.md**: it lists every step that worked, in order. This file has the details behind each step.

UrbaNavi covers the Washington and Baltimore region: DC, Maryland, Northern Virginia and the eastern tip of West Virginia, from Fredericksburg to north of Baltimore and from Martinsburg to Annapolis.

This folder is a complete static website. There is nothing to install or run on a server.

## 1. Publish it (about 10 minutes, free)

Pick one. All three give you an `https://` address, which Safari needs before it will share your location.

**Cloudflare Pages (recommended)**
1. Make a free account at dash.cloudflare.com, then Workers & Pages, Create, Pages, Upload assets.
2. Name the project, then drag this whole folder in (the files, not a zip). It has about 380 files. Every file is under the 25 MB limit Cloudflare Pages sets per file.
3. Deploy. You get an address like `https://rackfinder-site.pages.dev`.

**Netlify**: go to app.netlify.com/drop and drag the folder onto the page.

**GitHub Pages**: put the folder contents in a repository, then Settings, Pages, deploy from the main branch.

A custom domain is optional. Each host has a "Custom domains" setting.

## 2. Install it on the iPhone

1. Open your address in **Safari** (not Chrome, because only Safari can add web apps on iOS).
2. Tap the Share button, then **Add to Home Screen**, then Add.
3. Open it from the Home Screen. It runs full screen.
4. Tap the target button on the map (or choose "My location" in the start box) and allow **Location** when asked. Pick **Allow While Using App**.
5. Open it once on Wi-Fi. The first load saves about 35 MB: transit, places, racks and the overview map. Street detail for the whole region is about 80 MB in 350 tiles. Tiles are downloaded as you look at an area or plan a trip, and kept for offline use. An area you've never opened needs a connection the first time.

## 3. Navigating

Search or tap to set A and B, pick a route, press **Start**. The map turns to face your direction of travel and the banner shows the next turn.

- **Keep the screen on.** The app asks iOS to keep the screen awake, but iOS still pauses web pages if the phone locks or you switch apps. Mount the phone and leave UrbaNavi open.
- **Auto-lock.** If the screen dims anyway, set Settings, Display & Brightness, Auto-Lock to 5 minutes for rides.
- **Voice** is the "Sound" button. It speaks through the phone's speaker or your headphones. Turn the ring switch to ring, since silent mode can mute it.

## 4. Updating the data

The city and OpenStreetMap change over time. About every month or two:

1. Download the inputs listed at the top of `tools/refresh_data.sh`: the two DC Open Data files and the four Geofabrik extracts.
2. Run that script (needs Python 3 only). It rewrites the data files and the `tiles` folder. You need Python 3 with numpy, about 4 GB of free memory, and 20 to 40 minutes. See the comments at the top of the script.
3. Open `sw.js` and change `VERSION` (for example to `urbanavi-v14`).
4. Upload the folder again. Phones pick up the new data the next time they open the app online.

## 5. Walking, transit and bike + transit

Directions has four trip types: **Walk**, **Bike**, **Transit** and **Bike+Transit**.

- **Transit** walks you to a stop or station, rides, and walks the rest. It can combine Metrorail, Metrobus, other local buses (Ride On) and commuter rail (MARC, VRE), with transfers. Each option shows the split between walking and each line, and Walk only is listed for comparison.
- **Bike+Transit** rides to a stop, brings the bike on board, and rides the rest. It only uses services whose bike rules were checked (Metrorail, Metrobus, MARC, VRE), and shows those rules with a link to the agency page.
- You can turn services on or off and leave now or at a set time.

**Fares.** Each option shows an estimated fare for the whole trip, and each ride shows its share. The estimate assumes an adult paying with SmarTrip, a contactless card or the agency app. It applies the transfer rules each agency publishes:
- Metrobus to Metrobus, and Metrorail to Metrobus, are free within two hours.
- Metrobus to Metrorail takes $2.25 off.
- A line change inside a Metrorail station counts as one trip.
- Baltimore buses, Light RailLink and Metro SubwayLink share one $2.00 fare for 90 minutes.

Ride On, TheBus and DASH are free. Metrorail and MARC fares depend on distance and VRE fares on zone, so the app approximates them. Amtrak prices change with the date, so it shows a range. The fare logic is `baseFare` and `tripFare` in `index.html`; update the numbers there when agencies change fares.

**Amtrak.** Amtrak is a Transit option. On Bike+Transit it carries a warning that bikes need their own reservation. Amtrak stations in the region include Union Station, New Carrollton, BWI, Baltimore Penn, Alexandria, Woodbridge, Quantico, Fredericksburg, Rockville, Harpers Ferry and Martinsburg.

**Where the transit data comes from.** `transit.json` is built from OpenStreetMap route relations by `tools/build_transit.py`, using the same extract as the other data.

**What it is and is not.**
- Without live data, waits and ride times are **estimates** from typical frequencies by time of day. To change them, edit the `MODES` list in `tools/build_transit.py` (`hw` is minutes between vehicles for rush hour, midday, evening and weekend), then run the refresh script.
- Lines are complete inside the region box. A few long-distance routes (Amtrak, MARC's far ends) stop at the edge of the box, for example Amtrak south of Fredericksburg or north of Baltimore. Commuter buses (MTA Commuter Bus, OmniRide) and intercity buses aren't included. DC Circulator has ended.
- Walking uses the street and path network. Footpaths that ban bikes aren't in it, so a walking route can be a little longer than the shortest one.

**Coverage.** The data is built from the Geofabrik DC, Maryland, Virginia and West Virginia extracts, clipped to the region box in `tools/clip_pbf.py` (`REGION`). Metro, MARC, VRE and Amtrak are complete inside that box. So are Baltimore's Metro SubwayLink, Light RailLink and MTA buses, and local buses such as Ride On, TheBus, Fairfax Connector, ART, DASH, RTA, TransIT and the Charm City Circulator. Racks and bike lanes outside DC come from OpenStreetMap. House-number search covers DC, Arlington, Alexandria and Baltimore City (`ADDR_AREAS`); elsewhere you can search places, streets and intersections. Bike-only trips are planned up to about 45 miles and walking trips up to about 15 miles.

## 6. Live buses and trains (optional, free)

Live data comes from WMATA (Metrorail and Metrobus only). It gives:
- the next real departure at your first stop, which re-times the trip;
- the next few departures for each ride;
- service alerts for your lines;
- a map layer with live buses and trains.

MARC, VRE and Ride On keep using typical frequencies. For those, check MARC Train Tracker, VRE Train Talk or the operator's app.

**Get a key.**
1. Make a free account at developer.wmata.com.
2. Open Products and subscribe to **Default Tier**. It's free and allows 10 calls a second and 50,000 a day.
3. Copy your **Primary key** from your profile page.

**Option A, simplest: paste the key in the app.**
1. Open Directions and choose Transit.
2. Tap **Live arrivals**, paste the key, and tap **Save and test**.

The key is saved only in that browser on that phone. If the test says the request was blocked, the browser won't let the page call WMATA directly, so use option B.

**Option B, recommended if you share the site: a free proxy.** `tools/wmata-proxy.js` is a Cloudflare Worker that adds your key on Cloudflare's side, so the key is never in the website. Setup steps are at the top of that file, about 5 minutes in the Cloudflare dashboard:
1. Create a Worker and paste the file in.
2. Add the secret `WMATA_KEY`.
3. In the app, paste the Worker's address into the proxy box of **Live arrivals**.

Read WMATA's developer license before you share a site that shows its data. Live data doesn't work inside the Claude preview, which blocks outside requests.

## 7. Speedometer

Tap the gauge button on the map, or **Speed** in the navigation bar, to turn it on or off.

- **What it shows:** your current speed and whether you're walking, biking or on transit, with average and top speed.
- **During directions** it records the whole trip. When you arrive or tap End, it shows a summary with:
  - total time, distance, average speed (including stops and waits), moving average and top speed;
  - a speed chart;
  - a line each for walking, biking and transit.
- **Without directions,** it tracks any trip and guesses the mode from your speed. Tap **Stop and see summary** to finish.
- **Units:** tap mph to switch to km/h.
- **Limits:**
  - Speed comes from the phone's GPS, which drops out underground, so Metro tunnels show as gaps or stops.
  - iOS pauses the page when the phone locks, so the screen has to stay on, the same as for navigation.

## 8. Community changes and riders' live vehicles (optional, free)

Riders can move rack pins, set rack types, add racks, report missing ones, draw street layouts and add new paths, and share the bus or train they're on. Without a server these stay on each phone. To share them with everyone, set up a free Cloudflare Worker with a D1 database. You only paste files; nothing needs installing.

1. **Make the database.** In the Cloudflare dashboard, go to **Storage & Databases > D1 SQL Database**, select **Create Database**, and name it `rackfinder-community`. Open it, select **Console**, paste everything in `tools/community-schema.sql`, and run it.
2. **Make the Worker.** Go to **Workers & Pages > Create > Start with Hello World**, name it `rackfinder-community`, and select **Deploy**. Then **Edit code**, replace all of it with `tools/community-worker.js`, and select **Deploy** again.
3. **Connect them.** On the Worker, open **Bindings** (or **Settings > Bindings**), select **Add binding > D1 database**, enter the variable name `DB`, and pick `rackfinder-community`.
4. **Set a moderator key.** In **Settings > Variables and Secrets**, add a **Secret** named `ADMIN_KEY` with a long random value only you know. Optionally add a text variable `ORIGINS` with your site's exact address, starting with `https://` (for example `https://rackfinder-site.pages.dev`), so only your site can use the server. It must be a web address: anything else (a password, say) blocks the website from the server. Leave it out until the site is published.
5. **Clear old positions (optional).** In **Settings > Triggers**, add a Cron Trigger `*/10 * * * *`. The Worker also deletes old positions whenever someone shares one.
6. **Turn it on in UrbaNavi.** Open the side panel, **Community > Community settings**, paste the Worker's address (`https://rackfinder-community.<you>.workers.dev`) and tap **Save and test**. On your own phone also paste the moderator key: you'll get **Approve** and **Reject** buttons. Everyone else's phone can get the address built in: in `index.html` search for `cm.url = s.url || ""` and put your address between the last two quotes.

**How review works.** A change shows at once for the person who sent it. It goes live for everyone, including in directions, when two other phones tap **Looks right** and confirmations outnumber reports, or when you approve it. Three reports that outnumber confirmations hide it. Each phone is limited to 40 changes and 300 votes a day. Phones are told apart only by a random ID, so a determined person with several phones could still confirm their own change: check new changes now and then with your moderator key.

**What riders can send:**
- **Racks:** open a rack and choose **Move the pin**, **Change type or spaces**, or **Rack is gone**; or **Community > Add a rack** and tap the spot.
- **Street layouts:** **Community > Fix a street layout** (or **Street looks different?** in a direction step), tap a block, then build the cross-section like Streetmix: sidewalks, trees, parking, bike lanes, protected and two-way bike lanes, buffers, posts, car, bus and turn lanes, medians. Each lane gets a direction and a width. Accepted layouts change which way bikes may ride, how much a street is favored, the contraflow and two-way rules, and the lane diagram with the rider in each step.
- **New paths:** **Community > Draw a new path**, tap along it, then pick shared-use path, two-way bike lane or footpath. Paths join the network at their ends and wherever a tap lands on an intersection.

**Riders sharing vehicles ("I'm on board").** In a ride step during directions, or in **Community**, tap **I'm on board** and pick the line. The phone sends its position, line, direction and speed every 15 seconds with no name. Other riders see a dashed ring moving on the map, and ride steps show how many riders share that line and how far the nearest is from your stop. Positions show for 3 minutes and are deleted within 5. Sharing stops on **Stop**, at the end of directions it was started from, or after 2 hours. iOS pauses web apps when the phone locks, so sharing pauses too: the native app below fixes that.

**On the Claude-hosted page** the same features use the page's own shared database, so they work for the people you share that page with, without a Worker. Its data is separate from your Worker's. Location isn't available inside Claude, so "I'm on board" can't send positions there.

## 8b. Driving and park and ride

**Drive** plans a car trip on the main-road network (`drive.json`, built by `tools/build_drive.py` from the same OpenStreetMap file) with typical traffic for the time you leave. **Drive+Transit** compares driving the whole way, parking at a commuter rail or Metro station's park-and-ride lot and riding in, and transit from your door. Each option shows time, minutes lost to traffic, fuel, wear and maintenance, parking and fares, and what it saves compared with driving. Riders set their vehicle, gas price, destination parking and the value of their time under **Car and costs**.

Traffic is a model of a typical weekday (slower toward downtown in the morning rush and away from it in the evening), not live traffic. Gas defaults come from the EIA weekly regional average; update `GAS` in `index.html` when you refresh the data. Tolls are not included.

## 9. What this does not do yet

- **No locked-screen navigation or ride sharing.** iOS does not allow it for web apps. The native app below fixes that.
- **Personal notes stay on one phone.** "Save to this browser" keeps notes private on that phone; use **Share with everyone** to send the type and spaces to the community.
- **No turn restrictions or traffic signals** in the routing, and no live closures. Always follow signs.
- **Driving times use a typical-traffic model**, not live traffic, and tolls aren't counted.
- **Times are estimates** from fixed walking and riding speeds. Transit times are estimates from typical frequencies unless live data is on (sections 5 and 6). Rider-shared vehicles show where buses are, but don't change the estimated times.
- Edit the placeholder contact address in the About, Contact dialog (search `Replace this note` in `index.html`).

## 10. Later: a real App Store app

You need a Mac with Xcode and an Apple Developer account ($99 a year). The same site can be wrapped with Capacitor:

```
npm init -y && npm i @capacitor/core @capacitor/cli @capacitor/ios @capacitor-community/background-geolocation
npx cap init UrbaNavi org.example.urbanavi --web-dir=.
npx cap add ios && npx cap sync ios && npx cap open ios
```

In Xcode, turn on the Location background mode and add the usage text. Apple rejects apps that are only a web page in a shell, so the background location, spoken directions and offline data are what make it acceptable. Expect a privacy policy and screenshots to be required.

## Credits and licenses

- Map data © OpenStreetMap contributors (ODbL), via Geofabrik.
- Bike lanes and bike racks: DC Open Data (Government of the District of Columbia).
- Transit lines and stops: OpenStreetMap contributors (ODbL). Bike rules: Metro, MARC and VRE web pages (linked in the app).
- Live arrivals, alerts and vehicle positions: WMATA (with your own key, under WMATA's developer license).
- Keep the credit line on the map when you publish.

## 8c. E-bikes

- `ebike.json` (from `tools/build_ebike.py`) holds e-bike charging spots and bike shops from OpenStreetMap. Re-run it with the other builders when you refresh data.
- Trail rules that OpenStreetMap doesn't carry are written into the app: Montgomery Parks trails (Class 1 only) and the W&OD Trail (no Class 3). Riders can turn off "Avoid trails where my class isn't allowed"; routes that then use those trails show a warning. Check these rules about once a year.
- The battery check calls Open-Meteo (elevation and current temperature; free, no key, credit Copernicus DEM and Open-Meteo). Capital Bikeshare live stations come from its public GBFS feed. Both are fetched straight from the browser; if a network blocks them, the app still routes and estimates the battery on flat ground.

## 8d. More cities (built in December 2026)

See `tools/CITIES.md`. Region settings are in `tools/regions/`; build one with `bash tools/build_region.sh <id> <extract.osm.pbf>` and copy `tools/out/<id>/` to the site as `regions/<id>/`. The region picker in About turns a city on once its files exist. Open a city directly with `?region=<id>`.

## 8e. Trip builder

Transit and Bike+Transit trips have a "Build your trip, leg by leg" button. It needs nothing new on the server: it reuses `transit.json` and the street tiles, loading extra tiles along the suggested trips when it opens. Suggestions are the planner's options plus versions that walk or ride instead of a short ride when that saves time (or costs at most 5 minutes and skips a wait). Each leg can be changed: walk or bike instead, another line between the same stops, other boarding or exit stops, or the fastest transit for that part. "Use this trip" adds the result to the trip options as "Your trip".

## 8f. Lane guidance

`turnlanes.json` (from `tools/build_turnlanes.py`, one per region) holds the lane arrows OpenStreetMap has for each road end: where the road meets the intersection, the direction of travel, the arrows per lane (`turn:lanes`) and bike lanes per lane (`bicycle:lanes`, `cycleway:lanes`). Directions and navigation look up the lanes before each turn and highlight the ones to use. Coverage is as good as OpenStreetMap's: mostly main roads. Riders can add missing lane arrows on openstreetmap.org, and the next data refresh picks them up.

## 8g. Updating the regions

Each city is one folder in `regions/<id>/`. To refresh one: download its state files from Geofabrik again and run `bash tools/build_region.sh <id> <files>` (city rack lists: `tools/city_racks.py nyc|sf|chicago file.csv out.json`, then pass it as `CITY_RACKS_JSON`). Then replace that folder on the site and change VERSION in `sw.js`. The app checks for new data when it starts.

## 9. Keeping the data fresh automatically (recommended)

The data comes from the official sources:

| What | Source | How often it changes |
|---|---|---|
| Streets, paths, bike lanes, lane arrows, racks, places | OpenStreetMap, through Geofabrik's daily state files | daily |
| Transit lines, stops, travel times, how often each line runs, fares | Each agency's official GTFS timetable, found and mirrored by the Mobility Database (MobilityData) | weekly to monthly |
| Lane arrows where OpenStreetMap has none | Mapillary street photos (map features) | as people upload photos |
| City bike racks | City open-data portals (NYC, SF, Chicago lists are saved in `tools/data/`) | a few times a year |

`.github/workflows/refresh.yml` rebuilds everything once a month on GitHub (free for public repositories) and publishes straight to Cloudflare Pages:

1. Create a free GitHub account and a **public** repository. Put the contents of `rackfinder-repo.zip` in it (GitHub Desktop is the easiest way: clone the empty repository, copy the files in, Commit, Push).
2. In Cloudflare: My Profile > API Tokens > Create Token > "Edit Cloudflare Workers" template, or a custom token with Account > Cloudflare Pages > Edit. Copy it. Your account ID is on the Workers & Pages overview page.
3. In the GitHub repository: Settings > Secrets and variables > Actions:
   - Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, and optionally `MAPILLARY_TOKEN`.
   - Variables: `PAGES_PROJECT` (your Pages project's name) and `SITE_URL` (its address).
4. Actions tab > "Refresh UrbaNavi data" > Run workflow. The first run takes about an hour (four cities at a time). After that it runs by itself on the 3rd of each month.

Each city builds on its own; if one fails, the site keeps that city's previous data. Each run's log lists the GTFS feeds used (also saved as `feeds.json` in each city's folder, with their licenses).

To run it on your own computer instead: install `osmium-tool` and Python 3, then `bash tools/refresh_region.sh <city> <site folder>` and `python3 tools/make_manifest.py <site folder>`.

## 10. Mapillary street photos

1. Sign up at mapillary.com (free), then Dashboard > Developers > Register application. Copy the **client token** (starts with `MLY|`).
2. For lane arrows from street photos: add it as the `MAPILLARY_TOKEN` secret (section 9).
3. For the "Street photo of this spot" button: put it in `config.json` next to `index.html` (copy `config.example.json`), or each rider can paste their own in Community settings. Client tokens are made for apps and web pages; Mapillary limits what they can do.
Photos and data are CC BY-SA 4.0; the app credits Mapillary contributors under each photo. The Claude-hosted copy can't reach Mapillary, so photos show only on your own site and in the app.

## 11. How loading stays fast and cheap

- `manifest.json` lists a fingerprint of every file. The app keeps every file it downloads and fetches one again only when its fingerprint changes, so a repeat visit downloads almost nothing. `tools/make_manifest.py` writes it; the workflow runs it for you.
- `_headers` tells Cloudflare how long browsers may reuse files. Cloudflare compresses JSON automatically (about a third of the size).
- Street tiles load only around the map view and along a planned trip; transit, driving and city data load only when needed.
- The community server answers the "I'm on board" map from memory for 8 seconds at a time and only sends riders inside the map area, and the app stops checking when it's in the background. Paste the new `tools/community-worker.js` into your Worker.

## 12. Points (gamification)

1. In the D1 console, run the new part at the end of `tools/community-schema.sql` (the `points`, `ledger` and `helps` tables). Running the whole file again is safe.
2. Paste the new `tools/community-worker.js` into your Worker and Deploy.

How points work (the server decides every award, so they can't just be claimed):
- Finished trips with directions and real GPS: walk 10 a km, bike 8, e-bike 6, bus or train 6 a km plus 5 per boarding, drive 1; transit mixed with walking or biking +25%; a streak bonus once a day. A trip faster than its modes allow earns nothing. Caps: 150 a trip, 400 a day.
- Sharing a bus or train ("I'm on board"): 1 a minute, up to 60 a day.
- Helping: when a rider's directions show your shared bus or train coming to their stop and they then ride that line, you get 10 and they get 2 (once per rider and line every 6 hours, up to 10 a day per rider).
- Map fixes: 15 when your change goes live, 1 per change you review (up to 20 a day).
- Levels from Rookie (0) to Legend (12,000), badges, and an opt-in weekly leaderboard that shows only nicknames.

Each award adds a few database rows; even a thousand active riders stay well inside D1's free daily limits.

## 13. Ads and sponsors

The site shows at most one small ad or sponsor line on calm screens only: Points, By neighborhood, and About. Never during directions or navigation, and never inside the Claude-hosted copy.
- **Local sponsor (easiest, no approval):** fill `sponsor` in `config.json`, for example a bike shop's offer and link. You set the price with the sponsor directly.
- **Google AdSense:** apply at adsense.google.com with your own domain (a custom domain on Cloudflare Pages). After approval, create three display ad units, put your publisher ID (`ca-pub-...`) and the unit IDs in `config.json` under `ads`, and rename `ads.txt.example` to `ads.txt` with your ID. Add a cookie and consent notice if you get visitors from Europe (AdSense requires a certified consent tool there).
- A sponsor line, when filled in, is shown instead of AdSense.
