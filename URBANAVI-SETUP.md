# UrbaNavi: set up and publish, step by step

This is everything that worked when setting up **UrbaNavi**, with **Citypoints** (what riders earn and keep) and **Wayscore** (a 0 to 100 score each week). Follow it top to bottom. Each step says where to click.

## What you have

| Piece | Where it lives | Name now |
|---|---|---|
| Code and map data | GitHub repo | `marhattapr-hue/urbanavi` |
| Monthly data rebuild | GitHub Actions workflow | "Refresh UrbaNavi data" (`.github/workflows/refresh.yml`) |
| The website | Cloudflare **Pages** project | `urbanavi` → `https://urbanavi.pages.dev` |
| Community server (edits, live riders, Citypoints, Wayscore) | Cloudflare **Worker** + D1 database | `urbanavi-community` → `https://urbanavi-community.marhattapr.workers.dev` |
| iPhone, Watch and CarPlay app | Xcode on your Mac | project "UrbaNavi" |

The names in this guide are the final ones. If your repo, website or server still has its earlier name, everything keeps working; part 7 moves each one over.

---

## Part 1: Update the GitHub repo to UrbaNavi

1. Unzip **urbanavi-repo-update.zip**. Its files are already arranged like your repo (no wrapper folder).
2. Copy everything into your local copy of the repo and **replace** files when asked. It doesn't include `config.json`, so yours (with your community address, Mapillary token and sponsor) stays as it is.
   - **GitHub Desktop:** copy the files in, write "Rename to UrbaNavi, add Wayscore" as the summary, then **Commit to main** and **Push origin**.
   - **Only github.com:** open the repo, then **Add file > Upload files**, drag in the files and folders, and **Commit changes**. The `.github` folder is hidden on a Mac, so for `refresh.yml`, open `.github/workflows/refresh.yml` on GitHub, tap the pencil, paste the new file's contents and commit.
3. Don't delete the repo or the `regions/` and `tiles/` folders. The workflow keeps those up to date. On a Mac, choosing Replace on a folder deletes files that aren't in the new one, so copy the files *inside* a folder rather than the folder itself.

What changed: the new name and the "UN" logo (an upside-down U bike rack over the route line) on the site, a simpler layout with five tabs (Go, Explore, Ride, Citypoints, More), security headers, the Citypoints button and screen with the Wayscore ring and a leaderboard ranked by Wayscore, new app icons, a privacy page at `/privacy.html` (the App Store asks for one), the numpy fix in the workflow, and the new community server code.

## Part 2: GitHub settings (already done, check once)

**Settings > Secrets and variables > Actions**

- **Secrets** tab:
  - `CLOUDFLARE_API_TOKEN`: in Cloudflare, go to **My Profile > API Tokens > Create Token > Custom token** and give it the permission **Account · Cloudflare Pages · Edit**.
  - `CLOUDFLARE_ACCOUNT_ID`: the long ID in your Cloudflare dashboard address (`dash.cloudflare.com/<this part>/...`).
  - `MAPILLARY_TOKEN`: your Mapillary client token, for lane arrows from street photos.
- **Variables** tab:
  - `PAGES_PROJECT` = `urbanavi`. It has to be a **Pages** project. A Worker with the same name doesn't count.
  - `SITE_URL` = `https://urbanavi.pages.dev`. Change it to your own domain after part 6.

## Part 3: Run the workflow

1. Go to **Actions > Refresh UrbaNavi data > Run workflow**, leave the branch on `main`, and press **Run workflow**.
2. It takes about 2 to 3 hours, building four cities at a time. A green check on all 12 builds and on **publish** means the site is live.
3. If one city fails, the others still publish, and that city keeps the copy that's already live.

**Problems we hit and their fixes**

| Error in the log | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'numpy'` | Already fixed in this `refresh.yml` (it installs `python3-numpy`). |
| `Project not found ... [code: 8000007]` | `PAGES_PROJECT` doesn't match a **Pages** project. Create one (part 4) and copy its exact name. |
| The map is blank, but the files are on Cloudflare | An old saved copy in the browser. This version throws it away and reloads the right file by itself. |
| `Failed to connect to download.geofabrik.de` | The script retries, then uses the OpenStreetMap France mirror. |
| Only **publish** failed | Use **Re-run jobs > Re-run failed jobs** within 3 days. After that the built data is gone, so start a new run. |
| "Node.js 20 is deprecated" warnings | Harmless. |

## Part 4: The Cloudflare Pages project

For reference, or to make a new one:

1. Go to **Workers & Pages > Create application**. At the bottom, choose **"Looking to deploy Pages? Get started"**, then **Drag and drop your files**.
2. Name it, using lowercase letters, numbers and hyphens only.
3. Upload `urbanavi-site-full.zip` (or any small file) to finish. The workflow replaces it.
4. Copy the `.pages.dev` address it shows into `SITE_URL`. If the name was taken, Cloudflare adds a few letters; use the address it actually shows.

## Part 5: Update the community server

1. Go to **Workers & Pages > urbanavi-community > Edit code**. Select all, paste the new `tools/community-worker.js`, and press **Deploy**.
2. **Wayscore storage** is added by the server the first time it's used, so you don't need any SQL. If you'd rather add it yourself, open **Storage & Databases > D1 > urbanavi-community > Console** and run the three lines in `tools/urbanavi-wayscore.sql`. They contain no comments, which avoids the "No SQL statements detected" error. "Duplicate column" means it's already done.
3. **Fix ORIGINS** (this caused the "146 requests, 146 errors"). Go to **Settings > Variables and Secrets** and set `ORIGINS` to your site address, e.g. `https://urbanavi.pages.dev`. For more than one address, separate them with commas, like `https://urbanavi.pages.dev,https://urbanavi.app`. It's a list of web addresses, not a password.
4. **Change ADMIN_KEY.** The old one was pasted into a chat, so replace it with a new long random secret only you know.
5. **Check it:** open `https://urbanavi-community.marhattapr.workers.dev/leaderboard`. You should see `"by":"wayscore"`. The address ending in `/health` should show `"urbanavi-community"`.

## Part 6: Your own domain (recommended before launch)

1. Check whether `urbanavi.app` or `urbanavi.com` is free at **Cloudflare > Domain Registration > Register Domains**. Cloudflare sells domains at cost with free WHOIS privacy. `.app` domains always use HTTPS, which Pages handles for you.
2. Go to **Workers & Pages > urbanavi > Custom domains > Set up a custom domain** and enter it. Since the domain is on Cloudflare, the DNS record is added for you.
3. Update GitHub `SITE_URL` and the Worker's `ORIGINS` to include the new address.

## Part 7: Move the behind-the-scenes pieces to the new name

Do these in order. The site keeps working the whole time.

1. **Website.** Repeat part 4 with the name `urbanavi` and upload `urbanavi-site-full.zip`. Use the exact address Cloudflare shows, and add it to `ORIGINS` on your current community server (separate addresses with commas) so the new site can reach it.
2. **Community server, keeping all its data.**
   - Go to **Workers & Pages > Create > Start with Hello World**, name it `urbanavi-community` and press **Deploy**.
   - Press **Edit code**, paste `tools/community-worker.js` and press **Deploy**.
   - Under **Settings > Bindings**, add a **D1 database** with the variable name `DB` and pick the database you already have. Both servers then share the same data, so nothing is copied or lost.
   - Under **Settings > Variables and Secrets**, add `ADMIN_KEY` (a secret, at least 16 characters) and `ORIGINS` (your new site address).
   - Open `https://urbanavi-community.<you>.workers.dev/health`. It should show `"ok":true`.
3. **Point the app at it.** Change `communityURL` in the repo's `config.json` to the new server address. Riders switch over by themselves the next time they open the site.
4. **GitHub.** Under **Settings > Secrets and variables > Actions > Variables**, set `PAGES_PROJECT` to `urbanavi` and `SITE_URL` to the new address. Then under **Settings > General**, rename the repository to `urbanavi`. GitHub forwards the old address.
5. **Run the workflow** and check the new site.
6. **Clean up.** After a week or two, delete the old Pages project and the old Worker. **Don't delete the D1 database**: the new server uses it. A D1 database can't be renamed, and only you can see its name.

People who added the old site to their Home Screen need to add the new one. Settings saved on their device, including their Citypoints ID, don't move to a new web address, so do this before you share the app widely.

## Part 8: The iPhone app

1. In your Xcode project folder, replace the old `Handoff` folder with the new **UrbaNavi-Handoff** folder, renamed to `Handoff`.
2. Paste **XCODE-URBANAVI-PROMPT.txt** into the Xcode coding assistant. To give it everything at once, paste **XCODE-FULL-HANDOFF-AND-PROMPT.txt** instead. It renames the app to UrbaNavi (display name, icon, all text) including the project itself, rewrites About for any urban area, adds Citypoints and Wayscore, and adds sponsor cards.
3. **Bundle ID:** this permanent ID is something like `com.yourname.urbanavi`. Choose it before the first upload to App Store Connect, because it can't change afterwards.
4. In **App Store Connect > Apps > +**, create the app named **UrbaNavi** soon. App names are unique on the App Store, and creating the app record holds the name.

## Part 9: Before you publish

- [ ] Workflow green, site opens on your phone, header says UrbaNavi, the Citypoints button works.
- [ ] `/leaderboard` shows `"by":"wayscore"`, and a short walk with directions adds Citypoints.
- [ ] `ORIGINS` set, `ADMIN_KEY` changed.
- [ ] Contact email added in `privacy.html` and in the site's Contact box.
- [ ] Trademark check: search "UrbaNavi", "Wayscore" and "Citypoints" at the USPTO's trademark search (tmsearch.uspto.gov).
- [ ] Apple Developer Program membership (see DISCOUNTS-AND-ACCOUNTS.md), App Store screenshots, a TestFlight build, and the privacy policy URL `https://<your site>/privacy.html`.
- [ ] CarPlay: request the CarPlay navigation entitlement from Apple (HANDOFF.md, Phase 13).

## Part 10: Security and sign-in

### Your own accounts (do this now)

| Account | What to turn on |
|---|---|
| GitHub | **Settings > Password and authentication**: add a **passkey** and turn on two-factor authentication with an authenticator app. Avoid SMS. Save the recovery codes somewhere offline. |
| Cloudflare | **My Profile > Authentication**: two-factor with a security key or authenticator app. Keep the API token you made for GitHub limited to **Cloudflare Pages: Edit**, and delete it and make a new one if it's ever pasted anywhere. |
| Apple ID / developer account | Two-factor is required already. Use a strong unique password, and add a recovery key or recovery contact. |
| Email used for all of these | Two-factor plus a passkey, because whoever controls the email can reset everything else. |

- Never paste keys or tokens into chats, code, `config.json` or commits. They belong in GitHub **Secrets**, Cloudflare **Variables and Secrets**, or the app's Keychain field.
- On GitHub, open **Settings > Code security** and keep **Secret scanning** and **Push protection** on (both free for public repos). They stop a key from being committed by mistake.

### The website and the server (already in these files)

- **The site** (`_headers`): it can't be framed by other sites, browsers can't misread file types, other sites are told less about where visitors came from, and location is only available to your own site. HTTPS is enforced.
- **The community server:**
  - **Moderator key:** only accepted in a request header, and ignored unless it's at least 16 characters, so make it long.
  - **ORIGINS:** set it to your site addresses only.
  - **Fair use:** daily limits per device and the Citypoints speed checks stop people from flooding it with fake data.
- **Optional, for a moderator page later:** put it behind **Cloudflare Access** (Zero Trust), so only your email can open it, using a one-time code or passkey.

### Riders: no login needed, and that's a feature

UrbaNavi doesn't ask riders to sign up. A random ID on each device is enough for Citypoints, the leaderboard and map fixes, and the privacy page says so. That's also the easiest way through App Review.

If you later want riders to keep Citypoints across their phone and the website, add **optional** sign-in (Phase 19 in HANDOFF.md):

- Use **Sign in with Apple** in the iPhone app and **passkeys** on the website. Don't add Google, Facebook or other social logins. Apple's rule 4.8 says an app that offers those must also offer an equivalent option that limits data collection, and Sign in with Apple is the option Apple names.
- Once accounts exist, Apple requires that people can **delete their account from inside the app** (rule 5.1.1(v)). The handoff includes it.
- Keep every feature working while signed out.

## How the scores work (for your store listing)

**Citypoints:**

- Per km: walking 10, biking 8, e-biking 6, transit 6 (plus 5 for each boarding), driving 1.
- Mixing transit with walking or biking adds 25%.
- Sharing your bus or train earns 1 Citypoint a minute.
- When a rider catches a bus or train they saw from your shared position, you get 10 Citypoints.
- Map fixes earn 15 when they go live, and reviews earn 1.
- Caps: 150 a trip and 400 a day. Levels go from Rookie to Legend.

**Wayscore** (0 to 100, starts fresh every Monday):

- Green travel: up to 40 points, for your share of distance walked, biked or on transit.
- Days active: 5 points per day you take a trip, up to 25.
- On foot or bike: up to 15 points, full at 20 km a week.
- Community: up to 20 points, for helping riders, sharing rides, map fixes and reviews.

The weekly leaderboard ranks Wayscore, so a short walking commute can beat a long drive.
