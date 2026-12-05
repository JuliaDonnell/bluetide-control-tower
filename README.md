# BlueTide Global | Chile Salmon Control Tower

Supply chain control tower for the SCMT 467 International Transportation country project (Texas A&M University). It monitors 24 risk indicators across 8 categories for a hypothetical shipment of 10,000 lb of fresh Atlantic salmon fillets from AquaChile (Puerto Montt, Chile) to BlueTide Global (Philadelphia), via Santiago, with Miami as the contingency gateway.

Built with Python and Streamlit for free hosting on Streamlit Community Cloud. No paid software or APIs. The app starts and works with no API keys at all; keys only add more live feeds.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit entry point (the file you select when deploying) |
| `requirements.txt` | Python packages Streamlit Cloud installs |
| `indicators.json` | The 24-indicator framework: definitions, thresholds, owners, responses, notifications, sources |
| `manual_values.json` | Manual observations and dated historical fallbacks, all with source dates |
| `controltower/` | Core modules: risk logic, live data fetchers, caching, scenarios, styling |
| `OPERATOR_GUIDE.md` | Operator guide (also shown inside the app) |
| `secrets.toml.example` | Placeholder template for API keys. Never put real keys in GitHub |
| `.streamlit/config.toml` | Theme colors |
| `.gitignore` | Keeps secrets and runtime files out of GitHub |
| `tests/` | Automated tests for thresholds, calculations, parsing and failure handling |
| `requirements-dev.txt`, `pytest.ini` | Only needed to run the tests on a computer |

## Data sources

| Indicator | Source | Key needed |
| --- | --- | --- |
| 1.1 | World Bank WGI API (GOV_WGI_PV.SC) | No |
| 3.1 | USITC HTS REST API (9903.05.30) | No |
| 3.2 | Federal Register API | No |
| 3.3 | U.S. Census International Trade API | Yes (free; no keyless option) |
| 4.1 | Aviationstack (on-demand only), OpenSky (position only) | Yes (free) / optional |
| 4.2 | FAA NAS Status feed | No |
| 5.1 | NOAA Aviation Weather Center Data API | No |
| 5.2 | National Weather Service API | No (contact email recommended) |
| 5.3 | Open-Meteo | No |
| 6.1 | CISA KEV JSON feed | No |
| 6.2 | SEC EDGAR submissions and full-text search | No (contact email recommended) |
| 7.1 | Banco Central de Chile BDE API; keyless fallback: SII official dolar observado table | Optional (free) |
| 7.2 | EIA API v2; keyless fallback: EIA public weekly history page | Optional (free) |
| 1.2, 1.3, 2.1, 2.2, 2.3, 4.3, 6.3, 8.2, 8.3 | Authoritative pages, updated manually | n/a |
| 7.3, 8.1 | Team models (Milestones 3 and 7) | n/a |

## Data integrity rules built into the app

- Missing data is gray (UNAVAILABLE), never green.
- Failed feeds show the last genuinely retrieved value with its timestamp and a STALE tag, then a dated historical observation (kept with its original date and labeled MANUAL, not LIVE), then UNAVAILABLE. Nothing is invented.
- Critical rules are checked before Warning; everything else is Normal, so bands are mutually exclusive and exhaustive.
- Proposed management thresholds are labeled as such and never as regulatory or food-safety limits.
- The 12.5% tariff is shown in three tiers: project model assumption, published Section 301 policy rate (HTSUS 9903.05.30), and product-specific applicability (not determined; broker required). A published rate does not establish the shipment's legal liability.
- Agrosuper leverage is labeled a parent-company proxy; IATA load factor a regional capacity proxy; emissions a modeled estimate.
- Exceptions and scenarios are labeled SIMULATED; no emails or actions are ever sent.

## Verification status

**Tested in the build environment**

- 153 automated tests pass: every indicator's threshold boundaries, critical-over-warning priority, missing-data handling, staleness and expiry, category roll-up, landed-cost and emissions math (matches Milestone 3: $70,661.88, $75,161.88, $74,361.88), all four exception triggers, presets, response parsing for every source using sample responses, HTTP failures, malformed responses, the fallback chain, the Aviationstack budget guard and key redaction.
- Every page of `app.py` was executed end to end with a stand-in for Streamlit and Plotly, including presets, reset, manual edits and the download file.
- The dashboard's own card markup and CSS (KPI cards, summary counts, category panels, exception cards, tables) were rendered in headless Chrome at projector (1920 px), laptop (1366 px), tablet (820 px) and phone (390 px) widths, with automatic checks for text overflow, overlapping elements, column count (4 / 2 / 1) and equal card heights. Streamlit's own widgets and the Plotly map were not part of that render.
- Real responses checked during research on Dec 5, 2026: FAA NAS Status feed, Aviation Weather Center TAF/METAR for SCEL, USITC entry 9903.05.30 (field names and "+ 12.5%" text), World Bank GOV_WGI_PV.SC (response shape and values), SEC submissions for American Airlines Group (CIK 0000006201, `items` field), SEC full-text search for LATAM (CIK 0001047716), CISA KEV schema, Federal Register API results.

**Not tested here (no internet access from the build environment, and Streamlit could not be installed)**

- The real Streamlit rendering and the deployed app on Streamlit Community Cloud.
- Live calls from the app itself to any source. NWS and Open-Meteo could not be fetched by the research tools at all (their sites block automated page readers), so their parsers rely on official documentation.
- The keyless fallbacks for 7.1 (SII table) and 7.2 (EIA history page) were built from the page layouts observed on Dec 5, 2026 and tested with sample pages; they have not run against the live pages from the app.
- All keyed sources (Census, Aviationstack, Banco Central de Chile, EIA, OpenSky): response handling follows their documentation but was not run with real keys. The Census country code for Chile (3370) should be confirmed with the connection test.

Use **Operator Guide & Sources > Data connection test** after deploying to confirm each connection.

## Deployment (step by step, no programming needed)

### Step 1. Unzip
Unzip `bluetide-control-tower.zip`. You get a folder named `bluetide-control-tower`.

### Step 2. Create the GitHub repository
1. Sign in at https://github.com.
2. Click the **+** (top right) > **New repository**.
3. Name it `bluetide-control-tower`. Choose **Public** (free Streamlit hosting needs access; public is simplest and contains no secrets).
4. Leave everything else unchecked and click **Create repository**.

### Step 3. Upload the files
1. On the new repository page, click **uploading an existing file** (or **Add file > Upload files**).
2. Open the unzipped `bluetide-control-tower` folder on your computer. Select **everything inside it** (not the folder itself) and drag it into the browser window: `app.py`, `requirements.txt`, `indicators.json`, `manual_values.json`, `README.md`, `OPERATOR_GUIDE.md`, `secrets.toml.example`, `pytest.ini`, `requirements-dev.txt`, and the folders `controltower` and `tests`.
3. Click **Commit changes**.
4. Check that `app.py` and `requirements.txt` sit at the top level of the repository (not inside another folder), and that the `controltower` folder shows its Python files.

**Hidden files.** `.gitignore` and `.streamlit/config.toml` start with a dot, so your computer may hide them and they may not upload. Add them by hand:
1. **Add file > Create new file**. Name: `.gitignore`. Paste the contents of the `.gitignore` file (open it with Notepad or TextEdit). **Commit changes**.
2. **Add file > Create new file**. Name: `.streamlit/config.toml` (typing the slash creates the folder). Paste the contents of `config.toml`. **Commit changes**.
The app works without `config.toml`; it only sets theme colors.

**Never upload a file named `secrets.toml`.** Keys go in Streamlit's Secrets screen (Step 6).

### Step 4. Deploy on Streamlit Community Cloud
1. Go to https://share.streamlit.io and sign in with GitHub.
2. Click **Create app** > **Deploy a public app from GitHub** (wording may vary slightly).
3. Repository: `your-username/bluetide-control-tower`. Branch: `main`. **Main file path: `app.py`**.
4. Optional: **App URL** lets you choose a name such as `bluetide-chile-salmon`.
5. Open **Advanced settings** and choose Python **3.12** if offered.
6. Click **Deploy**. The first build takes a few minutes.

### Step 5. Get the public URL
When the app opens, the address in the browser bar (for example `https://bluetide-chile-salmon.streamlit.app`) is your public dashboard URL. Use it for the clickable link on your final slide. Check it in a private/incognito window to confirm it opens without signing in.

### Step 6. Add API keys (optional, recommended)
The dashboard runs without keys. Without keys, 7.1 and 7.2 use official keyless fallbacks and 3.3 stays UNAVAILABLE (the Census API has no keyless option). Keys make 7.1 and 7.2 use the primary APIs and turn on 3.3 and the reference-flight check.

| Key | Adds | Free registration |
| --- | --- | --- |
| `contact_email` | Identifies the app to NWS and SEC (both ask for it) | none needed: use your TAMU email |
| `CENSUS_API_KEY` | 3.3 salmon import trend | https://api.census.gov/data/key_signup.html |
| `EIA_API_KEY` | 7.2 jet fuel | https://www.eia.gov/opendata/register.php |
| `BCCH_TOKEN` | 7.1 peso rate | Create a free account in the Banco Central de Chile statistics database (https://si3.bcentral.cl/Siete), then enable API access and copy the token from "My Account" (see https://si3.bcentral.cl/estadisticas/Principal1/Web_Services/index_API_sec1_en.htm) |
| `AVIATIONSTACK_KEY` | 4.1 reference flight (on demand) | https://aviationstack.com/signup/free |
| `OPENSKY_CLIENT_ID` / `OPENSKY_CLIENT_SECRET` | Aircraft position on the map | https://opensky-network.org (create an account, then an API client) |

To add them without exposing them:
1. In Streamlit Community Cloud, open your app, click **⋮ / Manage app > Settings > Secrets**.
2. Open `secrets.toml.example` from the zip, copy its lines into the Secrets box, and replace each placeholder with your real key. Delete lines for keys you don't have. Keep the quotes.
3. Click **Save**. The app restarts with the keys. Keys stored there are never visible in GitHub or to visitors.

### Step 7. Test every connection
1. Open the app > **Operator Guide & Sources** > **Data connection test** > **Run connection test**.
2. Each source shows OK or FAIL with a reason. "Not configured" means that key is not in Secrets. "HTTP 403" from NWS or SEC usually means `contact_email` is missing.
3. To test Aviationstack, open **Indicator Register > 4.1** and click **Check reference flight now** (uses 1 of 100 monthly free requests). Confirm the flight number on FlightStats first.

### Updating later
Any change committed to GitHub (for example a new `manual_values.json` downloaded from the app) redeploys automatically within a minute or two.

## Running the tests (optional, on a computer with Python)

```
pip install -r requirements-dev.txt
pytest
```

## Rubric B mapping (50 points)

| Criterion | How the app meets it |
| --- | --- |
| Category coverage | 8 categories x 3 indicators, shown as 8 panels and in the register |
| Indicator design standards | Every indicator: named source with link, source publication and dashboard retrieval frequency, leading/lagging label, three numeric thresholds, owner, response and notification for each threshold |
| Leading vs lagging | 19 of 24 leading (79%), labeled on every row with a justification |
| Source authority | Government agencies, regulators, IATA, audited filings and Verisk CargoNet, each with a source date on screen |
| Presentation-readiness | Legend and tags on screen, presenter quick jump, in-app operator guide, 3-minute walkthrough, dated fallbacks if feeds fail |

## AI use and verification disclosure

Built for an SCMT 467 class project with the help of an AI assistant (Anthropic's Claude), which drafted the framework, code, tests and documentation from the team's milestones. The team reviewed, approved, deployed and is responsible for the content. External values are either live from the named source or dated manual observations with source links; unverifiable values are shown as UNAVAILABLE. See OPERATOR_GUIDE.md, section 14.
