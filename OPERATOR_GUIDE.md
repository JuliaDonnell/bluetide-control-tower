# Operator Guide

This guide lets someone new to the project run the control tower without the team present.

## 1. What the dashboard monitors

The control tower watches the risks around one hypothetical shipment: 10,000 lb of fresh Atlantic salmon fillets from AquaChile (Puerto Montt, Chile) to BlueTide Global (Philadelphia), trucked to Santiago and flown by LATAM Cargo. It tracks 24 indicators in 8 risk categories, 3 per category. 19 are leading (they warn before a disruption) and 5 are lagging (they report what already happened). Indicator 8.1 (projected emissions) is leading because it is calculated from the planned route before the shipment moves.

Nothing on the dashboard is a reading from a real shipment. Shipment-specific data (booking, logger temperatures, customs status) does not exist and is labeled SIMULATED or PRIVATE.

## 2. The five sections

Use the left sidebar to move between sections.

| Section | Use it to |
| --- | --- |
| Executive Control Tower | See overall status: KPIs, route map, required actions and the 8 category panels |
| Indicator Register | Open any indicator for its value, thresholds, source, owner and response protocol; update manual values |
| Exception Monitoring | Demonstrate the four established shipment triggers (E1-E4) with simulated inputs |
| Scenario Analysis | Test what-if cases (delay, cold chain, tariff, freight, weight, emissions) against the baseline |
| Operator Guide & Sources | Read this guide, see every source, and test each data connection |

**Presenter quick jump** (sidebar) opens the Indicator Register filtered to one presenter's two categories, with Warning and Critical indicators already expanded.

## 3. Reading colors and tags

**Status colors**

| Color | Status | Meaning |
| --- | --- | --- |
| Green | NORMAL | Value is inside the normal band |
| Amber | WARNING | Value is in the warning band; the owner acts within the stated deadline |
| Red | CRITICAL | Value is in the critical band; escalate within the stated deadline |
| Gray | UNAVAILABLE | No valid value. This means *unknown risk*, never "no risk" |

Critical conditions are always checked first, so a value can never be both Warning and Critical. Anything that is neither Critical nor Warning is Normal, so every valid value gets exactly one status.

**Data tags**

| Tag | Meaning |
| --- | --- |
| LIVE | Retrieved automatically from a public source |
| MANUAL | Entered by the owner from an authoritative page, or a dated historical record shown because a live feed failed |
| MODELED | Calculated from project assumptions (landed cost, emissions); an estimate, not a measurement |
| SIMULATED | Scenario or demonstration input, not real data |
| PRIVATE | Requires shipment data we do not have |
| STALE | Older than the indicator's freshness window; still shown, but check the source |
| UNAVAILABLE | Missing, failed, or too old to set a status |

On the Executive Control Tower, each **category card** shows the highest confirmed status among its three indicators. Each indicator row shows a short name, a key value, a status chip and data tags; hover over a row for the full value, and use the Indicator Register for full names and details.

- A gray dashed **NO DATA** chip means no valid current value (unknown risk). The key value then reads "No data", "Expired" (too old to set a status) or "Incomplete" (a sub-source failed).
- An amber-outlined **STALE** tag means the value is real but older than its freshness window.
- A dashed top border plus an **INCOMPLETE** label means the category has at least one indicator without data, so it cannot be confirmed as fully normal.

**Thresholds.** All thresholds are proposed management thresholds set by the team, except the Critical band of 4.1 (delay over 12 hours) and the four exception triggers, which are the team's established contingency rules. None is a regulatory, food-safety or carrier requirement.

## 4. Refreshing data

- Live feeds refresh automatically every 10 minutes, shared by all viewers.
- Click **Refresh live data** in the sidebar to fetch again now. The sidebar shows the last refresh time and how many automatic feeds responded.
- If a feed fails, the indicator shows, in order: the last value this deployment genuinely retrieved (tagged STALE once old), then a dated historical observation from the framework research (tagged MANUAL with its original date), then UNAVAILABLE. The app never fills in an invented value.
- Very time-sensitive indicators (FAA delays, NWS alerts, Santiago weather, the reference flight) stop setting a status once their last value expires. They then show gray with the old value kept for reference.

## 5. Reviewing an indicator and its source

Open the **Indicator Register** and expand an indicator. The detail panel shows:

- current or last verified value, status and the reason for any escalation
- the three numeric thresholds and their basis (proposed or established)
- leading or lagging, with a one-line justification
- data classification and where the value came from
- the source as a clickable link, the source's observation date, and the last successful retrieval time
- two frequencies: how often the **source publishes** (for example, IATA monthly) and how often the **dashboard retrieves** it (for example, automatic every 10 minutes, or manual after each release)
- owner, the required response now, and who to notify by when

Indicator 3.1 shows three tariff evidence tiers, kept separate:

1. **Project model assumption:** 12.5% used in the Milestone 3 landed-cost model.
2. **Published policy rate:** the rate for products of Chile in HTSUS heading 9903.05.30, imposed under Section 301 of the Trade Act of 1974 (USTR forced-labor actions; CBP CSMS #69326983), read live from the U.S. tariff schedule.
3. **Product-specific applicability:** not determined (PRIVATE). Only a licensed customs broker can confirm classification, origin and any exception at entry.

A published policy rate does not establish this shipment's legal tariff liability.

## 6. Updating manual observations

Nine indicators are manual (1.2, 1.3, 2.1, 2.2, 2.3, 4.3, 6.3, 8.2, 8.3).

1. Open the indicator in the Indicator Register.
2. Fill in **Update manual observation**: the value, the source's observation date, today's date as "Checked on", and a display text. Use the escalation field only for conditions the framework lists as owner escalations (for example an FDA import-alert listing).
3. Click **Save for this session**. The dashboard updates at once for you only.
4. **Changes are session-only.** They disappear when the browser tab closes or the app restarts. To keep them, click **Download manual_values.json** at the top of the register. Then, on GitHub, open the repository, click `manual_values.json`, click the pencil icon or "Upload files", and replace it with the downloaded file. Streamlit redeploys automatically within a minute or two.

Never enter an estimate as an observation. If a value is unknown, leave it blank: it shows as UNAVAILABLE.

## 7. Responding to alerts

The **Executive summary: required actions** box lists every Warning and Critical indicator with the owner, the action and the notification deadline. The same text appears in each indicator's detail panel.

The dashboard does **not** send emails or notifications. The owner carries out the stated response and notifies the listed people within the deadline.

## 8. Exception monitoring (E1-E4)

| Trigger | Condition | Owner |
| --- | --- | --- |
| E1 | Flight cancelled or expected delay over 12 hours | U.S. freight forwarder operations lead |
| E2 | Carrier capacity unconfirmed 24 hours before departure | U.S. freight forwarder operations lead |
| E3 | Product temperature outside 0-2 °C for 30 minutes | BlueTide seafood QA lead |
| E4 | Regulatory clearance issue | Customs broker with BlueTide QA |

Set the simulated inputs and each card turns CLEAR, WATCH (approaching the trigger) or TRIGGERED, with the owner, response, recipients and deadline. If the disruption point is the Miami gateway, E1 recommends checking contingency availability instead of rerouting through Miami again. The 30-minute temperature rule is an internal escalation point, not a food-safety limit.

## 9. Running scenarios

1. Open **Scenario Analysis**.
2. Pick a preset and click **Apply preset**, or adjust any input directly.
3. Read the landed-cost table (baseline vs scenario), the scenario statuses for 3.1, 4.1, 7.3 and 8.1, and the operational responses.
4. Click **Reset to baseline** to restore the standard project values (12.5% duty, $1.85/lb, 10,000 lb, 26,407 kg).

Scenario values never change the live indicators on other pages.

## 10. The comparable reference flight (4.1)

Indicator 4.1 follows a real LATAM Cargo Santiago-Miami freighter flight as a reference for lane reliability. It is never presented as carrying our salmon.

- The free Aviationstack plan allows 100 requests per month. The app makes **no automatic requests**. Use **Check reference flight now** in the 4.1 panel; a safety cap (default 60 per month) and a 4-hour minimum gap protect the allowance.
- Confirm the flight number for the presentation week on FlightStats first; freighter schedules change.
- The flight shows as identity-verified only when the record matches LATAM Cargo, Santiago-Miami, and contains an aircraft registration (matching the expected registration if you enter one).
- **Locate aircraft (OpenSky)** places the aircraft on the map. OpenSky gives position only and is never used to calculate delay. ADS-B coverage over South America is limited, so a position may not be available.

## 11. Three-minute presentation walkthrough

| Time | Presenter | Click path | Point to make |
| --- | --- | --- | --- |
| 0:00-0:25 | Any | Executive Control Tower | KPIs are labeled targets or modeled values; the dashed route is unconfirmed; point to the legend (NO DATA, STALE, INCOMPLETE) and the required-actions list |
| 0:25-1:05 | Person 1 | Sidebar: Person 1 \| Country & Supplier | 1.1 World Bank score (LIVE); 1.2 travel advisory (dated manual source); 2.2 SMA enforcement = WARNING (manual): open it to show the three thresholds, the owner, the response and the deadline |
| 1:05-1:45 | Person 2 | Sidebar: Person 2 \| Transport & Weather | 4.2 FAA status and 5.1 Santiago TAF (LIVE, raw TAF shown); 4.1 is a real reference flight, never our shipment (shows Expired or No data until a check is run); then sidebar: Exception Monitoring, set the delay slider to 14 h: E1 turns TRIGGERED with owner, response and deadline |
| 1:45-2:25 | Person 3 | Sidebar: Person 3 \| Tariff & Financial | 3.1 tariff evidence tiers (model assumption, published Section 301 rate, broker applicability not determined); 7.1 and 7.2 live rates: read the current status and its band; then sidebar: Scenario Analysis, choose "Tariff increase of 10 percentage points", click Apply preset: landed cost $75,161.88 and 3.1 CRITICAL; Reset to baseline |
| 2:25-3:00 | Person 4 | Sidebar: Person 4 \| Cyber & ESG | 6.3 fictitious pickups 25.2% = WARNING (manual) with the pickup-verification response; 6.1 (illustrative watchlist) and 6.2 live cyber feeds; 8.2 screening "not cleared"; 8.1 projected emissions (MODELED, leading) |

**Fallback if feeds fail during the presentation:** the app automatically shows dated observations with their original dates (for example the Dec 5, 2026 FAA and Santiago weather records, the Dec 1 peso rate, the Nov 27 jet fuel price, the 12.5% policy rate checked Dec 5). Say "this is the last verified observation, dated ..." and continue. Open the app 10 minutes before class so it is awake, and keep a screenshot as a last resort.

## 12. Testing data connections

Operator Guide & Sources > **Data connection test** > **Run connection test**. Each automatic source is called once and reported OK or FAIL with the reason (for example "Not configured: add EIA_API_KEY"). Aviationstack is excluded to protect its monthly allowance; test it with the 4.1 button.

## 13. Known limitations

- Values a deployment retrieves are kept only while the app is running; a restart clears them (dated fallbacks remain).
- Manual edits are session-only until the downloaded file is committed to GitHub.
- Free data sources have no service guarantee; Open-Meteo is free for non-commercial use with attribution.
- The CISA watchlist (6.1) is **illustrative**: BlueTide Global is hypothetical, so it has no real software inventory. The list holds common enterprise email, VPN, remote-access and file-transfer products for demonstration.
- Indicator 3.3 (Census) has no keyless option; it stays UNAVAILABLE until a free Census key is added.
- Indicators 7.1 and 7.2 use keyless official fallbacks (Chile's SII table and EIA's public history page) when no key is configured. These read web pages, so a page redesign could stop them; the app then shows a dated value or UNAVAILABLE rather than a guess.
- Indicator 8.3 is UNAVAILABLE because the ASC and BAP directories only answer interactive browser searches; the owner must count certified sites by hand.
- The LATAM 6-K check (6.2) is a keyword search; a hit needs owner review before it is treated as a confirmed incident.

## 14. AI use and verification disclosure

This dashboard was built for an SCMT 467 class project with the help of an AI assistant (Anthropic's Claude), which drafted the indicator framework, the application code, the tests and this guide from the team's milestones and instructions. The team reviewed and approved the framework, configured and deployed the application, and is responsible for the content.

Verification approach:

- Every external value is either retrieved live from the named source or recorded with its source URL and original observation date. Values that could not be verified are shown as UNAVAILABLE rather than estimated.
- Thresholds are proposed management thresholds unless marked ESTABLISHED, and are not regulatory or food-safety limits.
- Automated tests check every threshold boundary, the landed-cost and emissions calculations, the four exception triggers, data-failure handling and source parsing. Live connections are confirmed with the in-app Data connection test after each deployment.
- The shipment, booking, logger readings and clearance status are hypothetical. Exceptions and scenarios are labeled SIMULATED, and the comparable LATAM Cargo flight is a real reference flight that is not our shipment.
