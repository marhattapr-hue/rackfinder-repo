# UrbaNavi: accounts, fee waivers and discounts for launch

Checked December 2026. Prices and programs change, so confirm on each official page before you pay. Open every account yourself.

## What launching costs if you pay full price

| Item | Cost | Notes |
|---|---|---|
| Apple Developer Program | $99 a year | Needed for TestFlight, the App Store, CarPlay and Watch distribution. Building and testing on your own iPhone with Xcode is free. |
| Google Play (only if you make an Android version later) | $25 once | No yearly renewal. |
| Domain (e.g. urbanavi.app or .com) | roughly $10–20 a year | Cheapest at a registrar that charges what the registry charges (Cloudflare). |
| Website (Cloudflare Pages) | $0 | Already set up. |
| Community server and database (Worker + D1) | $0 on the free plan | Free plan: 100,000 Worker requests and 5 million D1 rows read a day. Paid plan from $5 a month only if you outgrow it. |
| Data refresh (GitHub Actions) | $0 | Free for public repos. |
| Map data and street photos | $0 | OpenStreetMap, agencies' GTFS feeds, Mapillary and Open-Meteo are free. |

**Realistic total for year one: about $110–120** (Apple plus a domain). Everything else is free at your size.

## 1. Apple Developer fee waiver ($99 a year → $0)

- **Who qualifies:** a legal entity that is a **nonprofit, an accredited school or college, or a government agency**. Individuals, sole proprietors and one-person businesses don't qualify.
- **The catch:** a waived account can only publish **free apps with no in-app purchases**. UrbaNavi is free with sponsors, which fits, but you couldn't add paid features later on that account.
- **What you'd need:** the organization's legal name, an EIN, and a D-U-N-S number, which is free from Dun & Bradstreet through Apple's lookup tool. Allow about 5 business days for a new D-U-N-S number, then about 2 more days for Apple to receive it.
- **Realistic routes for you:**
  - **Partner with an organization.** A local bike advocacy nonprofit, a transportation planning nonprofit, a university lab or a city or county transportation department could publish UrbaNavi under its own developer account with a waiver. Your app's origins (RackSpotter was made for BikeArlington) make this a natural pitch.
  - **Form a nonprofit** for UrbaNavi. This takes state incorporation plus IRS 501(c)(3) approval: months of work and filing fees that cost more than $99, so it's only worth it if you want a nonprofit anyway.
- **Students:** if you're a student, the **Swift Student Challenge** (submissions February 8–28, 2027) gives each winner a free year of individual Apple Developer Program membership.
- Apply at: developer.apple.com/support/fee-waiver

## 2. Keep more of any app income: App Store Small Business Program

If you ever sell something in the app, Apple's commission drops from 30% to **15%** for developers who earned under $1 million in proceeds the previous year. Enroll in App Store Connect. It costs nothing, so enroll once you have an account.

## 3. Domains

- **Cloudflare Registrar** (your site is already on Cloudflare): domains at the registry's price with no markup, and renewals at the same price. Free WHOIS privacy and DNSSEC. It supports `.app`, `.com` and `.dev`. Connecting the domain to your Pages site takes one click.
- **If you're a student:** the **GitHub Student Developer Pack** includes a free year of a `.me` domain from Namecheap and a free year of selected domains from Name.com (not `.com`), plus other credits. Note that renewals after the first year are at normal price, and moving a domain later adds hassle, so for your main brand domain, at-cost Cloudflare is usually the better long-term choice.
- Apply at: education.github.com/pack

## 4. Hosting and database credits (if you outgrow the free plans)

| Program | What you get | Who qualifies |
|---|---|---|
| **Cloudflare for Startups** | Credits for one year, starting at $10,000, with no funding required for the first tier. Covers Workers, D1, R2 and Pages usage. | An early-stage company with a website and a matching work email. Best fit, because everything already runs on Cloudflare. |
| **Google for Startups Cloud Program, Start tier** | $2,000 in Google Cloud credits | A technology startup founded within the last five years that hasn't taken institutional investment. Only useful if you add Google Cloud services. |
| **Microsoft for Startups** | Starts at $1,000 in Azure credits, more as you grow, plus GitHub and Microsoft 365 benefits | A registered company building a software product. Only useful if you add Azure services. |

Honest advice: on the free Cloudflare plans you're unlikely to need any of these until UrbaNavi has thousands of daily riders. Apply to **Cloudflare for Startups** first when traffic grows, because it covers exactly what you use. The applications go better with your own domain and a matching email address (e.g. you@urbanavi.app).

## 5. Business basics that unlock most programs

Most waivers and credits want a company, not a person:

1. **Form an LLC** in your state. The fee varies by state.
2. Get a free **EIN** from the IRS (irs.gov, about 15 minutes online).
3. Get a free **D-U-N-S number** through Apple's lookup tool during enrollment.
4. Enroll in Apple's developer program **as an organization**. The App Store then shows your company name instead of your personal name.

## Suggested order

1. Buy the domain on Cloudflare and point the site at it.
2. Decide: publish yourself ($99) or under a partner nonprofit or agency (waiver).
3. If publishing yourself, form an LLC, get an EIN and D-U-N-S, then enroll as an organization.
4. Enroll in the Small Business Program as soon as the account exists.
5. When traffic grows, apply to Cloudflare for Startups.
6. Trademark search for "UrbaNavi", "Wayscore" and "Citypoints" at tmsearch.uspto.gov before you spend on branding.
