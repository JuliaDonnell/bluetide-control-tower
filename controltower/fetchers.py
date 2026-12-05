"""Live data fetchers. Each fetcher returns an observation dict or raises FetchError.

An observation never contains invented numbers: if a source fails or returns something
unexpected, the fetcher raises and the app falls back (last genuinely retrieved value ->
dated historical observation -> UNAVAILABLE).

Endpoints and response shapes were checked against official documentation and, where this
build environment allowed, against real responses (see README "Verification status").
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from .config import NWS_POINTS, RUTA5_POINTS, USER_AGENT_BASE
from .http import http_get


class FetchError(Exception):
    pass


# ------------------------------------------------------------------ HTML table helper (keyless fallbacks)
from html.parser import HTMLParser


class _TableParser(HTMLParser):
    """Collects every <table> as a list of rows; each row is a list of cell texts (empty cells kept)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self._stack = [], []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._stack.append([])
        elif tag == "tr" and self._stack:
            self._stack[-1].append([])
        elif tag in ("td", "th") and self._stack and self._stack[-1]:
            self._stack[-1][-1].append("")

    def handle_endtag(self, tag):
        if tag == "table" and self._stack:
            self.tables.append(self._stack.pop())

    def handle_data(self, data):
        if self._stack and self._stack[-1] and self._stack[-1][-1]:
            self._stack[-1][-1][-1] += data


def html_tables(text):
    p = _TableParser()
    p.feed(text)
    return [[[c.replace("\xa0", " ").strip() for c in row] for row in t] for t in p.tables]


def _now(now=None):
    return now or datetime.now(timezone.utc)


def make_obs(value, display, observed, now=None, details=None, partial=False, note="", escalation=None,
             escalation_reason="", data_class="LIVE"):
    return {
        "value": value, "display": display, "observed": observed,
        "retrieved": _now(now).isoformat(timespec="seconds"),
        "data_class": data_class, "source_kind": "live",
        "details": details or {}, "partial": partial, "note": note,
        "escalation": escalation, "escalation_reason": escalation_reason, "error": None,
    }


def _json(res, what):
    if not res.ok:
        raise FetchError(f"{what}: {res.error}")
    try:
        return res.json()
    except ValueError:
        raise FetchError(f"{what}: response was not valid JSON")


def _ua(cfg):
    contact = (cfg.get("contact_email") or "").strip()
    return f"{USER_AGENT_BASE} {contact}".strip() if contact else USER_AGENT_BASE


# ======================================================================== 1.1 World Bank
def fetch_wb_wgi(cfg, get=http_get, now=None):
    url = "https://api.worldbank.org/v2/country/CHL/indicator/GOV_WGI_PV.SC"
    data = _json(get(url, params={"format": "json", "mrv": 5}), "World Bank API")
    if not isinstance(data, list) or len(data) < 2 or not isinstance(data[1], list):
        msg = data[0].get("message") if isinstance(data, list) and data and isinstance(data[0], dict) else None
        raise FetchError(f"World Bank API: unexpected response {msg or ''}".strip())
    rows = [r for r in data[1] if r.get("value") is not None]
    if not rows:
        raise FetchError("World Bank API: no non-null values returned")
    rows.sort(key=lambda r: str(r.get("date")), reverse=True)
    r = rows[0]
    val = round(float(r["value"]), 2)
    prev = rows[1] if len(rows) > 1 else None
    disp = f"{val:.2f} (reference year {r['date']})"
    if prev:
        disp += f"; {float(prev['value']):.2f} in {prev['date']}"
    return make_obs(val, disp, str(r["date"]), now, details={"series": [(x["date"], x["value"]) for x in rows]})


# ======================================================================== 3.1 USITC
def fetch_usitc_301(cfg, get=http_get, now=None):
    data = _json(get("https://hts.usitc.gov/reststop/search", params={"keyword": "9903.05.30"}), "USITC HTS API")
    if not isinstance(data, list):
        raise FetchError("USITC HTS API: unexpected response shape")
    entry = next((e for e in data if str(e.get("htsno", "")).strip() == "9903.05.30"), None)
    if not entry:
        raise FetchError("USITC HTS API: heading 9903.05.30 not found")
    desc = str(entry.get("description", ""))
    if "chile" not in desc.lower():
        raise FetchError("USITC HTS API: 9903.05.30 no longer describes products of Chile; manual review needed")
    general = str(entry.get("general", ""))
    m = re.search(r"\+\s*([0-9]+(?:\.[0-9]+)?)\s*%", general)
    if not m:
        raise FetchError("USITC HTS API: could not read the additional rate from the 'general' column")
    rate = float(m.group(1))
    return make_obs(rate, f"{rate:g}% additional (HTSUS 9903.05.30, policy level)", _now(now).date().isoformat(), now,
                    details={"htsno": "9903.05.30", "general": general, "description": desc[:400]},
                    note="Policy-level rate from the current HTS revision. Product-level applicability to 0304.41.00.10 requires broker confirmation.")


# ======================================================================== 3.2 Federal Register
FR_AGENCIES = ["trade-representative-office-of-united-states", "u-s-customs-and-border-protection",
               "international-trade-administration"]


def fetch_fr_notices(cfg, get=http_get, now=None):
    now = _now(now)
    since = (now - timedelta(days=7)).date().isoformat()
    found = {}
    for term in ("Chile", "salmon"):
        params = [("conditions[term]", term), ("conditions[publication_date][gte]", since),
                  ("per_page", "50"), ("order", "newest")]
        params += [("conditions[agencies][]", a) for a in FR_AGENCIES]
        params += [("fields[]", f) for f in ("title", "publication_date", "html_url", "type", "document_number")]
        data = _json(get("https://www.federalregister.gov/api/v1/documents.json", params=params), "Federal Register API")
        if "results" not in data and "count" not in data:
            raise FetchError("Federal Register API: unexpected response shape")
        for r in data.get("results") or []:
            found[r.get("document_number")] = r
    docs = sorted(found.values(), key=lambda r: r.get("publication_date", ""), reverse=True)
    n = len(docs)
    disp = f"{n} matching notice{'s' if n != 1 else ''} since {since}"
    return make_obs(n, disp, now.date().isoformat(), now, details={"documents": docs[:10], "since": since})


# ======================================================================== 3.3 Census
def fetch_census_salmon(cfg, get=http_get, now=None):
    key = cfg.get("CENSUS_API_KEY")
    if not key:
        raise FetchError("Not configured: the Census API requires a free key for every request (no keyless option). Add CENSUS_API_KEY in Streamlit Secrets")
    now = _now(now)
    cty = str(cfg.get("CENSUS_CHILE_CODE") or "3370")
    url = "https://api.census.gov/data/timeseries/intltrade/imports/hs"

    def month_value(ym):
        res = get(url, params={"get": "CTY_CODE,CTY_NAME,I_COMMODITY,GEN_VAL_MO", "time": ym,
                               "I_COMMODITY": "030441", "CTY_CODE": cty, "key": key}, timeout=(5, 20))
        if not res.ok:
            if res.status == 204:
                return None
            raise FetchError(f"Census API: {res.error}")
        try:
            rows = res.json()
        except ValueError:
            raise FetchError("Census API: invalid JSON")
        if not rows or len(rows) < 2:
            return None
        hdr = rows[0]
        i = hdr.index("GEN_VAL_MO")
        return float(rows[1][i])

    d = now.replace(day=1)
    for back in range(1, 8):
        y, m = d.year, d.month - back
        while m <= 0:
            m += 12
            y -= 1
        ym = f"{y:04d}-{m:02d}"
        cur = month_value(ym)
        if cur is not None:
            prior = month_value(f"{y-1:04d}-{m:02d}")
            if not prior:
                raise FetchError(f"Census API: no prior-year value for {y-1}-{m:02d}")
            yoy = (cur / prior - 1) * 100
            return make_obs(round(yoy, 1), f"{yoy:+.1f}% YoY ({ym}: ${cur/1e6:,.1f}M vs ${prior/1e6:,.1f}M)",
                            f"{ym}-01", now, details={"month": ym, "value": cur, "prior": prior, "country_code": cty})
    raise FetchError("Census API: no monthly data found in the last 7 months")


# ======================================================================== 4.1 Aviationstack
def _parse_iso(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_aviationstack_ref(cfg, get=http_get, now=None):
    """Called ONLY from an explicit button (budget-protected by the app)."""
    key = cfg.get("AVIATIONSTACK_KEY")
    if not key:
        raise FetchError("Not configured: add AVIATIONSTACK_KEY in Streamlit Secrets")
    ref = cfg.get("reference_flight") or {}
    flight = (ref.get("flight_iata") or "").strip()
    if not flight:
        raise FetchError("No reference flight number configured")
    params = {"access_key": key, "flight_iata": flight, "limit": 10}
    res = get("https://api.aviationstack.com/v1/flights", params=params)
    data = None
    try:
        if res.ok:
            data = res.json()
            if isinstance(data, dict) and data.get("error") and str(cfg.get("AVIATIONSTACK_ALLOW_HTTP", "")).lower() == "true":
                if "https" in str(data["error"].get("code", "")).lower():
                    res = get("http://api.aviationstack.com/v1/flights", params=params)
                    data = res.json() if res.ok else None
    except ValueError:
        raise FetchError("Aviationstack: response was not valid JSON")
    if data is None:
        raise FetchError(f"Aviationstack: {res.error or 'no data'}")
    if isinstance(data, dict) and data.get("error"):
        raise FetchError(f"Aviationstack error: {data['error'].get('code', 'unknown')}")
    rows = data.get("data") or []
    want_dep, want_arr = ref.get("dep_iata", "SCL"), ref.get("arr_iata", "MIA")
    rows = [r for r in rows if (r.get("departure") or {}).get("iata") == want_dep
            and (r.get("arrival") or {}).get("iata") == want_arr]
    if not rows:
        raise FetchError(f"Aviationstack: no {flight} record found for {want_dep}-{want_arr}")
    rows.sort(key=lambda r: r.get("flight_date") or "", reverse=True)
    r = rows[0]
    dep, airline, aircraft = r.get("departure") or {}, r.get("airline") or {}, r.get("aircraft") or {}
    status = (r.get("flight_status") or "").lower()
    sched, act, est = _parse_iso(dep.get("scheduled")), _parse_iso(dep.get("actual")), _parse_iso(dep.get("estimated"))
    delay_h = None
    if dep.get("delay") is not None:
        delay_h = float(dep["delay"]) / 60.0
    elif sched and (act or est):
        delay_h = max(0.0, ((act or est) - sched).total_seconds() / 3600.0)
    elif status in ("scheduled", "active", "landed") and sched and not (act or est):
        delay_h = None
    identity = {
        "airline_ok": airline.get("iata") == ref.get("airline_iata", "UC") or airline.get("icao") == ref.get("airline_icao", "LCO"),
        "route_ok": True,
        "registration": aircraft.get("registration"), "icao24": aircraft.get("icao24"),
    }
    expected_reg = (ref.get("registration") or "").strip().upper()
    reg_ok = bool(identity["registration"]) and (not expected_reg or identity["registration"].upper() == expected_reg)
    verified = identity["airline_ok"] and identity["route_ok"] and reg_ok
    esc, esc_reason = (None, "")
    if status == "cancelled":
        esc, esc_reason = "CRITICAL", "Reference flight cancelled"
    if delay_h is None and esc is None:
        raise FetchError(f"Aviationstack: {flight} on {r.get('flight_date')} has no departure delay information yet (status: {status or 'unknown'})")
    disp = f"{flight} {want_dep}-{want_arr} on {r.get('flight_date')}: " + (
        "CANCELLED" if status == "cancelled" else f"{delay_h:.1f} h departure delay ({status})")
    return make_obs(round(delay_h, 2) if delay_h is not None else None, disp, r.get("flight_date"), now,
                    escalation=esc, escalation_reason=esc_reason,
                    details={"flight_status": status, "scheduled": dep.get("scheduled"), "actual": dep.get("actual"),
                             "estimated": dep.get("estimated"), "airline": airline, "aircraft": aircraft,
                             "identity_verified": verified, "identity": identity},
                    note=("Identity verified: airline, route and aircraft registration present in the record." if verified
                          else "Identity NOT fully verified (aircraft registration missing or mismatched). Shown as a candidate reference flight."))


# ======================================================================== OpenSky (map only)
def fetch_opensky_position(cfg, icao24, get=http_get, now=None):
    if not icao24:
        raise FetchError("No aircraft icao24 address available for the reference flight")
    headers = {}
    cid, csec = cfg.get("OPENSKY_CLIENT_ID"), cfg.get("OPENSKY_CLIENT_SECRET")
    if cid and csec:
        tok = get("https://auth.opensky-network.org/auth/realms/opensky-network/protocol/openid-connect/token",
                  method="POST", data={"grant_type": "client_credentials", "client_id": cid, "client_secret": csec})
        if tok.ok:
            try:
                headers["Authorization"] = f"Bearer {tok.json()['access_token']}"
            except (ValueError, KeyError):
                pass
    data = _json(get("https://opensky-network.org/api/states/all", params={"icao24": icao24.lower()}, headers=headers),
                 "OpenSky API")
    states = data.get("states") or []
    if not states:
        raise FetchError("OpenSky: aircraft not currently seen by the ADS-B network (coverage over South America is limited)")
    s = states[0]
    lon, lat = s[5], s[6]
    if lat is None or lon is None:
        raise FetchError("OpenSky: no position in latest state vector")
    ts = datetime.fromtimestamp(s[4] or s[3], tz=timezone.utc).isoformat()
    return {"lat": lat, "lon": lon, "callsign": (s[1] or "").strip(), "on_ground": s[8], "time": ts,
            "icao24": s[0], "retrieved": _now(now).isoformat(timespec="seconds")}


# ======================================================================== 4.2 FAA
def _minutes(text):
    if not text:
        return 0
    t = text.lower()
    h = re.search(r"(\d+)\s*hour", t)
    m = re.search(r"(\d+)\s*minute", t)
    return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0)


GA_ONLY_WORDS = ("general aviation", "transient", "ppr", "vtol", "v-22", "f-35", " ga ")


def parse_faa_xml(xml_text, airports=("MIA", "PHL")):
    root = ET.fromstring(xml_text)
    if root.tag != "AIRPORT_STATUS_INFORMATION":
        raise FetchError("FAA feed: unexpected root element")
    update = (root.findtext("Update_Time") or "").strip()
    events = []
    for dt in root.findall("Delay_type"):
        name = (dt.findtext("Name") or "").strip()
        lname = name.lower()
        for el in dt.iter():
            arpt = el.find("ARPT")
            if arpt is None or (arpt.text or "").strip().upper() not in airports:
                continue
            code = arpt.text.strip().upper()
            reason = (el.findtext("Reason") or "").strip()
            sev, desc = 0, name
            if "ground stop" in lname:
                sev, desc = 2, f"Ground stop ({reason})"
            elif "ground delay" in lname:
                avg = _minutes(el.findtext("Avg"))
                sev = 2 if avg > 90 else 1
                desc = f"Ground delay program, average {avg} min ({reason})"
            elif "closure" in lname:
                ga_only = any(w in f" {reason.lower()} " for w in GA_ONLY_WORDS)
                sev = 0 if ga_only else 2
                desc = f"Closure{' (general-aviation restriction only)' if ga_only else ''}: {reason[:120]}"
            elif "arrival" in lname or "departure" in lname or "delay" in lname:
                mx = max([_minutes(x.text) for x in el.iter("Max")] or [0])
                sev = 2 if mx > 90 else (1 if mx >= 30 else 0)
                desc = f"Arrival/departure delays up to {mx} min ({reason})"
            events.append({"airport": code, "type": name, "severity": sev, "description": desc})
    return update, events


def fetch_faa_status(cfg, get=http_get, now=None):
    res = get("https://nasstatus.faa.gov/api/airport-status-information")
    if not res.ok:
        raise FetchError(f"FAA NAS Status: {res.error}")
    try:
        update, events = parse_faa_xml(res.text)
    except ET.ParseError:
        raise FetchError("FAA NAS Status: response was not valid XML")
    sev = max([e["severity"] for e in events] or [0])
    obs_time = None
    try:
        obs_time = datetime.strptime(update.replace(" GMT", ""), "%a %b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        obs_time = _now(now).isoformat(timespec="seconds")
    if events:
        disp = "; ".join(f"{e['airport']}: {e['description']}" for e in events)
    else:
        disp = "No delays, ground stops or closures at MIA or PHL"
    return make_obs(sev, disp, obs_time, now, details={"feed_update_time": update, "events": events})


# ======================================================================== 5.1 SCEL
def _vis_m(v):
    if v is None or v == "":
        return None
    s = str(v).strip()
    plus = s.endswith("+")
    s = s.rstrip("+")
    try:
        sm = float(eval_fraction(s))
    except ValueError:
        return None
    m = sm * 1609.34
    return 10000.0 if plus and m >= 9000 else round(m)


def eval_fraction(s):
    s = s.strip()
    if " " in s:
        whole, frac = s.split(" ", 1)
        return float(whole) + eval_fraction(frac)
    if "/" in s:
        a, b = s.split("/", 1)
        return float(a) / float(b)
    return float(s)


def _ceiling(clouds):
    bases = []
    for c in clouds or []:
        cover = str(c.get("cover", "")).upper()
        if cover in ("BKN", "OVC", "OVX", "VV") and c.get("base") is not None:
            bases.append(int(c["base"]))
    return min(bases) if bases else None


def parse_scel(taf_json, metar_json=None):
    if not isinstance(taf_json, list) or not taf_json:
        raise FetchError("Aviation Weather API: no TAF returned for SCEL")
    taf = taf_json[0]
    fcsts = taf.get("fcsts") or []
    if not fcsts:
        raise FetchError("Aviation Weather API: TAF has no forecast periods")
    vis_vals, ceils, ts = [], [], False
    for f in fcsts:
        v = _vis_m(f.get("visib"))
        if v is not None:
            vis_vals.append(v)
        c = _ceiling(f.get("clouds"))
        if c is not None:
            ceils.append(c)
        if "TS" in str(f.get("wxString") or "").upper():
            ts = True
    value = {"visibility_m": min(vis_vals) if vis_vals else None,
             "ceiling_ft": min(ceils) if ceils else None, "thunderstorm": ts}
    raw_taf = taf.get("rawTAF", "")
    raw_metar = metar_json[0].get("rawOb", "") if isinstance(metar_json, list) and metar_json else ""
    issue = taf.get("issueTime") or taf.get("bulletinTime")
    return value, issue, raw_taf, raw_metar


def fetch_awc_scel(cfg, get=http_get, now=None):
    hdr = {"User-Agent": _ua(cfg)}
    taf = _json(get("https://aviationweather.gov/api/data/taf", params={"ids": "SCEL", "format": "json"}, headers=hdr),
                "Aviation Weather API (TAF)")
    metar_res = get("https://aviationweather.gov/api/data/metar", params={"ids": "SCEL", "format": "json"}, headers=hdr)
    metar = None
    if metar_res.ok:
        try:
            metar = metar_res.json()
        except ValueError:
            metar = None
    value, issue, raw_taf, raw_metar = parse_scel(taf, metar)
    vis = value["visibility_m"]
    ceil = value["ceiling_ft"]
    disp = (f"Min visibility {'>= 10 km' if vis and vis >= 10000 else (str(int(vis)) + ' m' if vis is not None else 'n/a')}; "
            f"ceiling {str(ceil) + ' ft' if ceil is not None else 'none (no BKN/OVC layer)'}"
            f"{'; thunderstorm forecast' if value['thunderstorm'] else ''}")
    observed = issue if issue else _now(now).isoformat(timespec="seconds")
    return make_obs(value, disp, observed, now, details={"raw_taf": raw_taf, "raw_metar": raw_metar})


# ======================================================================== 5.2 NWS
SEVERITY = {"Extreme": 4, "Severe": 3, "Moderate": 2, "Minor": 1, "Unknown": 1}


def fetch_nws_alerts(cfg, get=http_get, now=None):
    hdr = {"User-Agent": _ua(cfg), "Accept": "application/geo+json"}
    worst, alerts = 0, []
    for code, (lat, lon) in NWS_POINTS.items():
        data = _json(get("https://api.weather.gov/alerts/active", params={"point": f"{lat},{lon}"}, headers=hdr),
                     f"NWS API ({code})")
        if "features" not in data:
            raise FetchError(f"NWS API ({code}): unexpected response shape")
        for f in data["features"]:
            p = f.get("properties") or {}
            s = SEVERITY.get(p.get("severity", "Unknown"), 1)
            worst = max(worst, s)
            alerts.append({"airport": code, "event": p.get("event"), "severity": p.get("severity"),
                           "onset": p.get("onset"), "ends": p.get("ends") or p.get("expires"),
                           "headline": p.get("headline")})
    disp = "No active NWS alerts at MIA or PHL" if not alerts else \
        "; ".join(f"{a['airport']}: {a['event']} ({a['severity']})" for a in alerts[:4])
    return make_obs(worst, disp, _now(now).isoformat(timespec="seconds"), now, details={"alerts": alerts})


# ======================================================================== 5.3 Open-Meteo
def fetch_openmeteo_rain(cfg, get=http_get, now=None):
    names = list(RUTA5_POINTS.keys())
    lats = ",".join(str(RUTA5_POINTS[n][0]) for n in names)
    lons = ",".join(str(RUTA5_POINTS[n][1]) for n in names)
    data = _json(get("https://api.open-meteo.com/v1/forecast",
                     params={"latitude": lats, "longitude": lons, "daily": "precipitation_sum",
                             "forecast_days": 2, "timezone": "America/Santiago"}), "Open-Meteo API")
    if isinstance(data, dict) and data.get("error"):
        raise FetchError(f"Open-Meteo API: {data.get('reason', 'error')}")
    items = data if isinstance(data, list) else [data]
    if len(items) != len(names):
        raise FetchError("Open-Meteo API: unexpected number of locations returned")
    per_point, worst, worst_where = {}, None, ""
    for name, item in zip(names, items):
        daily = (item or {}).get("daily") or {}
        vals = [v for v in (daily.get("precipitation_sum") or []) if v is not None]
        if not vals:
            raise FetchError(f"Open-Meteo API: no precipitation values for {name}")
        per_point[name] = dict(zip(daily.get("time", []), daily.get("precipitation_sum", [])))
        if worst is None or max(vals) > worst:
            worst, worst_where = max(vals), name
    return make_obs(round(worst, 1), f"Max {worst:.1f} mm/day (today-tomorrow) at {worst_where}",
                    _now(now).isoformat(timespec="seconds"), now, details={"by_point": per_point},
                    note="Weather data by Open-Meteo.com (CC BY 4.0).")


# ======================================================================== 6.1 CISA KEV
def fetch_cisa_kev(cfg, get=http_get, now=None):
    now = _now(now)
    data = _json(get("https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json",
                     headers={"User-Agent": _ua(cfg)}, timeout=(5, 30)), "CISA KEV feed")
    vulns = data.get("vulnerabilities")
    if not isinstance(vulns, list):
        raise FetchError("CISA KEV feed: unexpected response shape")
    watch = [w.lower() for w in cfg.get("watchlist", [])]
    since = (now - timedelta(days=7)).date()
    matches = []
    for v in vulns:
        try:
            added = datetime.strptime(v.get("dateAdded", ""), "%Y-%m-%d").date()
        except ValueError:
            continue
        if added < since:
            continue
        hay = f"{v.get('vendorProject', '')} {v.get('product', '')}".lower()
        if any(w in hay for w in watch):
            matches.append({k: v.get(k) for k in ("cveID", "vendorProject", "product", "dateAdded",
                                                  "dueDate", "knownRansomwareCampaignUse")})
    ransom = [m for m in matches if str(m.get("knownRansomwareCampaignUse", "")).lower() == "known"]
    esc = ("CRITICAL", f"{len(ransom)} match(es) with known ransomware use") if ransom else (None, "")
    disp = f"{len(matches)} watchlist match(es) since {since} (catalog {data.get('catalogVersion', '?')}, {data.get('count', '?')} entries)"
    return make_obs(len(matches), disp, str(data.get("dateReleased") or now.isoformat()), now,
                    escalation=esc[0], escalation_reason=esc[1],
                    details={"matches": matches, "catalogVersion": data.get("catalogVersion"), "watchlist": cfg.get("watchlist", [])})


# ======================================================================== 6.2 SEC
AAL_CIK = "0000006201"
LATAM_CIK = "0001047716"


def fetch_sec_cyber(cfg, get=http_get, now=None):
    now = _now(now)
    hdr = {"User-Agent": _ua(cfg) if cfg.get("contact_email") else f"{USER_AGENT_BASE} contact-not-configured"}
    start = (now - timedelta(days=30)).date()
    partial, errors, aal_hits, latam_hits = False, [], [], 0

    res = get(f"https://data.sec.gov/submissions/CIK{AAL_CIK}.json", headers=hdr)
    try:
        if not res.ok:
            raise FetchError(res.error)
        rec = res.json()["filings"]["recent"]
        for form, fdate, items, acc in zip(rec["form"], rec["filingDate"], rec.get("items", [""] * len(rec["form"])),
                                           rec["accessionNumber"]):
            if form.startswith("8-K") and fdate >= start.isoformat() and "1.05" in str(items).split(","):
                aal_hits.append({"filingDate": fdate, "items": items, "accession": acc})
    except (FetchError, ValueError, KeyError, TypeError) as e:
        partial = True
        errors.append(f"AAL submissions: {e}")

    res2 = get("https://efts.sec.gov/LATEST/search-index",
               params={"q": '"cybersecurity incident"', "ciks": LATAM_CIK, "forms": "6-K", "dateRange": "custom",
                       "startdt": start.isoformat(), "enddt": now.date().isoformat()}, headers=hdr)
    try:
        if not res2.ok:
            raise FetchError(res2.error)
        latam_hits = int(res2.json()["hits"]["total"]["value"])
    except (FetchError, ValueError, KeyError, TypeError) as e:
        partial = True
        errors.append(f"LATAM full-text search: {e}")

    if len(errors) == 2:
        raise FetchError("SEC EDGAR: both checks failed (" + "; ".join(errors) + ")")
    n = len(aal_hits) + latam_hits
    disp = f"AAL 8-K Item 1.05: {len(aal_hits)}; LATAM 6-K 'cybersecurity incident' hits: {latam_hits} (since {start})"
    if partial:
        disp += " - INCOMPLETE"
    return make_obs(n, disp, now.date().isoformat(), now, partial=partial,
                    details={"aal_hits": aal_hits, "latam_hits": latam_hits, "errors": errors},
                    note="A LATAM keyword hit requires owner review before it is treated as a confirmed disclosure.")


# ======================================================================== 7.1 BCCh (+ SII keyless fallback)
def _change_30d(pts, label):
    """pts: list of (date, value). Returns (chg, (last_d,last_v), (base_d,base_v)) using the observation
    closest to 30 days before the latest one (within +/-5 days)."""
    pts = sorted(pts)
    if len(pts) < 2:
        raise FetchError(f"{label}: not enough observations returned")
    last_d, last_v = pts[-1]
    target = last_d - timedelta(days=30)
    near = [p for p in pts if abs((p[0] - target).days) <= 5]
    if not near:
        raise FetchError(f"{label}: no observation within 5 days of 30 days back")
    base_d, base_v = min(near, key=lambda p: (abs((p[0] - target).days), p[0]))
    return (last_v / base_v - 1) * 100, (last_d, last_v), (base_d, base_v)


def _fx_obs(chg, last, base, now, path, note):
    (last_d, last_v), (base_d, base_v) = last, base
    return make_obs(round(chg, 2), f"{chg:+.2f}% (CLP {base_v:,.2f} on {base_d} to CLP {last_v:,.2f} on {last_d})",
                    last_d.isoformat(), now, note=note,
                    details={"signed_change_pct": round(chg, 2), "latest": last_v, "latest_date": last_d.isoformat(),
                             "base": base_v, "base_date": base_d.isoformat(), "access_path": path})


def parse_sii_dolar(html_text, year):
    """SII 'Dolar observado' page: uses the combined grid (Dia x Ene..Dic). Chilean number format 1.033,62."""
    import datetime as _dt
    months = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    pts = []
    for t in html_tables(html_text):
        if not t:
            continue
        hdr = [c.lower() for c in t[0]]
        if len(hdr) < 13 or not hdr[0].startswith("d") or [h[:3] for h in hdr[1:13]] != months:
            continue
        for row in t[1:]:
            if not row or not row[0].isdigit():
                continue
            day = int(row[0])
            for m, cell in enumerate(row[1:13], start=1):
                if not cell:
                    continue
                try:
                    v = float(cell.replace(".", "").replace(",", "."))
                    d = _dt.date(year, m, day)
                except ValueError:
                    continue
                if not 300 <= v <= 3000:
                    raise FetchError("SII table: value outside plausible CLP/USD range; parsing aborted")
                pts.append((d, v))
        if pts:
            return pts
    raise FetchError("SII table: day-by-month grid not found (page layout may have changed)")


def fetch_sii_fx(cfg, get=http_get, now=None):
    now = _now(now)
    pts = []
    years = [now.year] if now.month > 2 else [now.year - 1, now.year]
    for y in years:
        res = get(f"https://www.sii.cl/valores_y_fechas/dolar/dolar{y}.htm", headers={"User-Agent": _ua(cfg)})
        if not res.ok:
            raise FetchError(f"SII dolar table: {res.error}")
        pts += parse_sii_dolar(res.text, y)
    chg, last, base = _change_30d(pts, "SII dolar table")
    return _fx_obs(chg, last, base, now, "SII public table (keyless)",
                   "Official observed dollar rate (Banco Central de Chile) as republished by Chile's tax service (SII); keyless fallback.")


def fetch_bcch_fx(cfg, get=http_get, now=None):
    now = _now(now)
    token, user, pw = cfg.get("BCCH_TOKEN"), cfg.get("BCCH_USER"), cfg.get("BCCH_PASS")
    api_error = None
    if token or (user and pw):
        params = {"function": "GetSeries", "timeseries": "F073.TCO.PRE.Z.D",
                  "firstdate": (now - timedelta(days=50)).date().isoformat(), "lastdate": now.date().isoformat()}
        if token:
            params["token"] = token
        else:
            params["user"], params["pass"] = user, pw
        try:
            data = _json(get("https://si3.bcentral.cl/SieteRestWS/SieteRestWS.ashx", params=params), "Banco Central de Chile API")
            if str(data.get("Codigo", "0")) != "0":
                raise FetchError(f"Banco Central de Chile API: {data.get('Descripcion', 'error')}")
            pts = []
            for o in ((data.get("Series") or {}).get("Obs")) or []:
                try:
                    v = float(str(o.get("value")).replace(",", "."))
                    d = datetime.strptime(o.get("indexDateString"), "%d-%m-%Y").date()
                except (TypeError, ValueError):
                    continue
                if v == v:  # skip NaN (holidays)
                    pts.append((d, v))
            chg, last, base = _change_30d(pts, "Banco Central de Chile API")
            return _fx_obs(chg, last, base, now, "Banco Central de Chile BDE API", "")
        except FetchError as ex:
            api_error = str(ex)
    try:
        o = fetch_sii_fx(cfg, get, now)
    except FetchError as ex:
        prefix = f"{api_error}; " if api_error else "No BCCh credentials configured; "
        raise FetchError(prefix + f"keyless SII fallback also failed: {ex}")
    if api_error:
        o["note"] += f" (BCCh API failed: {api_error})"
    return o


# ======================================================================== 7.2 EIA (+ keyless EIA page fallback)
_MON = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


def parse_eia_weekly_page(html_text):
    """EIA dnav weekly history table: rows 'YYYY-Mon' then (MM/DD, value) pairs."""
    import datetime as _dt
    pts = []
    for t in html_tables(html_text):
        for row in t:
            if not row or not re.fullmatch(r"\d{4}-[A-Z][a-z]{2}", row[0] or ""):
                continue
            yr, mon = int(row[0][:4]), _MON.get(row[0][5:8])
            if not mon:
                continue
            cells = row[1:]
            for i in range(0, len(cells) - 1, 2):
                dm, val = cells[i], cells[i + 1]
                m = re.fullmatch(r"(\d{2})/(\d{2})", dm or "")
                if not m or not val:
                    continue
                try:
                    v = float(val)
                except ValueError:
                    continue
                mm, dd = int(m.group(1)), int(m.group(2))
                y = yr + 1 if mm < mon else yr
                if not 0.3 <= v <= 15:
                    raise FetchError("EIA page: value outside plausible $/gal range; parsing aborted")
                pts.append((_dt.date(y, mm, dd).isoformat(), v))
    if len(pts) < 5:
        raise FetchError("EIA page: weekly table not found or fewer than 5 observations (layout may have changed)")
    return pts


def _jet_obs(pts, now, path, note=""):
    pts = sorted(pts, reverse=True)
    (p0, v0), (p4, v4) = pts[0], pts[4]
    chg = (v0 / v4 - 1) * 100
    return make_obs(round(chg, 2), f"{chg:+.2f}% (${v0:.3f}/gal week ending {p0} vs ${v4:.3f} week ending {p4})", p0, now,
                    note=note, details={"latest": v0, "latest_period": p0, "base": v4, "base_period": p4, "access_path": path})


def fetch_eia_jet(cfg, get=http_get, now=None):
    key = cfg.get("EIA_API_KEY")
    api_error = None
    if key:
        try:
            data = _json(get("https://api.eia.gov/v2/seriesid/PET.EER_EPJK_PF4_RGC_DPG.W", params={"api_key": key}), "EIA API")
            if isinstance(data, dict) and data.get("error"):
                raise FetchError(f"EIA API: {data.get('error')}")
            pts = []
            for r in ((data.get("response") or {}).get("data")) or []:
                try:
                    pts.append((str(r["period"]), float(r["value"])))
                except (KeyError, TypeError, ValueError):
                    continue
            if len(pts) < 5:
                raise FetchError("EIA API: fewer than 5 weekly observations returned")
            return _jet_obs(pts, now, "EIA API v2")
        except FetchError as ex:
            api_error = str(ex)
    res = get("https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx",
              params={"n": "PET", "s": "EER_EPJK_PF4_RGC_DPG", "f": "W"}, headers={"User-Agent": _ua(cfg)})
    try:
        if not res.ok:
            raise FetchError(f"EIA page: {res.error}")
        pts = parse_eia_weekly_page(res.text)
    except FetchError as ex:
        prefix = f"{api_error}; " if api_error else "No EIA_API_KEY configured; "
        raise FetchError(prefix + f"keyless EIA page fallback also failed: {ex}")
    note = "Read from EIA's public weekly history page (keyless fallback; same EIA series)."
    if api_error:
        note += f" EIA API failed: {api_error}"
    return _jet_obs(pts, now, "EIA public history page (keyless)", note)


FETCHERS = {
    "wb_wgi": fetch_wb_wgi,
    "usitc_301": fetch_usitc_301,
    "fr_notices": fetch_fr_notices,
    "census_salmon": fetch_census_salmon,
    "faa_status": fetch_faa_status,
    "awc_scel": fetch_awc_scel,
    "nws_alerts": fetch_nws_alerts,
    "openmeteo_rain": fetch_openmeteo_rain,
    "cisa_kev": fetch_cisa_kev,
    "sec_cyber": fetch_sec_cyber,
    "bcch_fx": fetch_bcch_fx,
    "eia_jet": fetch_eia_jet,
}
# aviationstack_ref is intentionally NOT in FETCHERS: it only runs from an explicit, budgeted button.
