"""Parser and failure-handling tests using recorded-shape sample responses (no network).

Sample payloads follow the response structures documented by each provider and, where
possible, the structures observed in real responses during the build (see README)."""
import json
from datetime import datetime, timezone

import pytest
import requests

from controltower import fetchers as F
from controltower import registry
from controltower.cache import AviationstackBudget, LastGoodStore
from controltower.http import HttpResult, http_get, redact
from controltower.resolve import resolve
from controltower.risk import evaluate

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)
IND = registry.by_id(registry.load_indicators())
MV = registry.load_manual_values()


class FakeGet:
    """Returns canned HttpResults keyed by URL substring; records calls."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, url, params=None, headers=None, timeout=None, method="GET", data=None, **kw):
        self.calls.append((url, params, headers))
        for k, v in self.routes.items():
            if k in url:
                if isinstance(v, Exception):
                    raise v
                return v
        return HttpResult(False, 404, "", "HTTP 404 from source")


def ok(payload):
    return HttpResult(True, 200, payload if isinstance(payload, str) else json.dumps(payload))


FAIL = HttpResult(False, 503, "", "HTTP 503 from source")
TIMEOUT = HttpResult(False, None, "", "Request timed out")

# ------------------------------------------------------------------ samples
WB = [{"page": 1, "pages": 1, "per_page": 5, "total": 3, "sourceid": "3", "lastupdated": "2025-12-15"},
      [{"indicator": {"id": "GOV_WGI_PV.SC", "value": "Political Stability"}, "country": {"id": "CL", "value": "Chile"},
        "countryiso3code": "CHL", "date": "2024", "value": 67.9673582, "unit": "", "obs_status": "", "decimal": 1},
       {"indicator": {"id": "GOV_WGI_PV.SC"}, "date": "2023", "value": 67.3918808},
       {"indicator": {"id": "GOV_WGI_PV.SC"}, "date": "2025", "value": None}]]
USITC = [{"htsno": "9903.05.30", "description": "Except for products described in headings 9903.05.85-9903.05.92, articles the product of Chile, as provided for in U.S. note 52 to this subchapter",
          "general": "The duty provided in the applicable subheading + 12.5%", "special": "The duty provided in the applicable subheading + 12.5%",
          "other": "The duty provided in the applicable subheading", "indent": "0", "footnotes": []},
         {"htsno": "9903.05.31", "description": "articles the product of Colombia", "general": "+ 10%"}]
FAA_XML = """<AIRPORT_STATUS_INFORMATION><Update_Time>Sat Dec 5 17:10:31 2026 GMT</Update_Time><Dtd_File>http://www.fly.faa.gov/AirportStatus.dtd</Dtd_File>
<Delay_type><Name>General Arrival/Departure Delay Info</Name><Arrival_Departure_Delay_List>
<Delay><ARPT>DEN</ARPT><Reason>low visibility</Reason><Arrival_Departure Type="Arrival"><Min>16 minutes</Min><Max>30 minutes</Max><Trend>Increasing</Trend></Arrival_Departure></Delay>
<Delay><ARPT>PHL</ARPT><Reason>volume</Reason><Arrival_Departure Type="Departure"><Min>31 minutes</Min><Max>45 minutes</Max><Trend>Increasing</Trend></Arrival_Departure></Delay>
</Arrival_Departure_Delay_List></Delay_type>
<Delay_type><Name>Airport Closures</Name><Airport_Closure_List>
<Airport><ARPT>MIA</ARPT><Reason>!MIA AD AP CLSD TO NON SKED TRANSIENT GA ACFT EXC PPR</Reason><Start>Dec 01</Start><Reopen>Jan 01</Reopen></Airport>
</Airport_Closure_List></Delay_type></AIRPORT_STATUS_INFORMATION>"""
FAA_GS = FAA_XML.replace("</AIRPORT_STATUS_INFORMATION>",
                         "<Delay_type><Name>Ground Stop Programs</Name><Ground_Stop_List><Program><ARPT>MIA</ARPT><Reason>thunderstorms</Reason><End_Time>5:45 pm EST</End_Time></Program></Ground_Stop_List></Delay_type></AIRPORT_STATUS_INFORMATION>")
FAA_CLEAR = """<AIRPORT_STATUS_INFORMATION><Update_Time>Sat Dec 5 17:10:31 2026 GMT</Update_Time></AIRPORT_STATUS_INFORMATION>"""
TAF = [{"icaoId": "SCEL", "issueTime": "2026-12-05T10:18:00Z", "rawTAF": "TAF SCEL 051018Z 0512/0612 16004KT 9999 BKN020 TEMPO 0608/0612 5000 BR",
        "fcsts": [{"timeFrom": 1, "visib": "6+", "clouds": [{"cover": "BKN", "base": 2000}], "wxString": None},
                  {"timeFrom": 2, "fcstChange": "TEMPO", "visib": 3.11, "clouds": [], "wxString": "BR"}]}]
METAR = [{"icaoId": "SCEL", "rawOb": "METAR SCEL 051700Z 19013KT 9999 FEW050 25/13 Q1015 NOSIG", "visib": "6+"}]
NWS_EMPTY = {"type": "FeatureCollection", "features": []}
NWS_WINTER = {"type": "FeatureCollection", "features": [{"properties": {"event": "Winter Storm Warning", "severity": "Severe",
                                                                      "onset": "2026-12-07T18:00:00-05:00", "ends": None,
                                                                      "expires": "2026-12-08T06:00:00-05:00", "headline": "x"}}]}
OM = [{"daily": {"time": ["2026-12-07", "2026-12-08"], "precipitation_sum": [3.2, 0.0]}},
      {"daily": {"time": ["2026-12-07", "2026-12-08"], "precipitation_sum": [21.5, 4.0]}},
      {"daily": {"time": ["2026-12-07", "2026-12-08"], "precipitation_sum": [0.0, 0.0]}}]
KEV = {"catalogVersion": "2026.12.06", "dateReleased": "2026-12-06T19:00:00.000Z", "count": 3,
       "vulnerabilities": [
           {"cveID": "CVE-2026-0001", "vendorProject": "Fortinet", "product": "FortiOS", "dateAdded": "2026-12-04",
            "dueDate": "2026-12-07", "knownRansomwareCampaignUse": "Unknown"},
           {"cveID": "CVE-2026-0002", "vendorProject": "Acme", "product": "Widget", "dateAdded": "2026-12-05",
            "knownRansomwareCampaignUse": "Known"},
           {"cveID": "CVE-2025-9999", "vendorProject": "Microsoft", "product": "Exchange", "dateAdded": "2026-10-01",
            "knownRansomwareCampaignUse": "Known"}]}
AAL = {"cik": "6201", "name": "American Airlines Group Inc.", "filings": {"recent": {
    "accessionNumber": ["a1", "a2", "a3"], "filingDate": ["2026-11-20", "2026-10-22", "2026-11-25"],
    "form": ["8-K", "8-K", "10-Q"], "items": ["7.01,9.01", "2.02,7.01,9.01", ""]}}}
AAL_105 = json.loads(json.dumps(AAL))
AAL_105["filings"]["recent"]["items"][0] = "1.05,9.01"
EFTS0 = {"took": 3, "hits": {"total": {"value": 0, "relation": "eq"}, "hits": []}}
BCCH = {"Codigo": 0, "Descripcion": "Success", "Series": {"seriesId": "F073.TCO.PRE.Z.D", "Obs": [
    {"indexDateString": "03-11-2026", "value": "981.82", "statusCode": "OK"},
    {"indexDateString": "04-11-2026", "value": "NaN", "statusCode": "ND"},
    {"indexDateString": "01-12-2026", "value": "1034.97", "statusCode": "OK"}]}}
EIA = {"response": {"data": [{"period": p, "value": v} for p, v in
                             [("2026-10-16", "4.500"), ("2026-10-09", 4.405), ("2026-10-02", 4.416),
                              ("2026-09-25", 4.351), ("2026-09-18", 4.584)]]}}
AVS = {"pagination": {"count": 1}, "data": [{"flight_date": "2026-12-07", "flight_status": "active",
                                             "departure": {"iata": "SCL", "scheduled": "2026-12-07T09:25:00+00:00",
                                                           "actual": "2026-12-07T12:55:00+00:00", "delay": 210},
                                             "arrival": {"iata": "MIA"}, "airline": {"iata": "UC", "icao": "LCO"},
                                             "flight": {"iata": "UC1606"},
                                             "aircraft": {"registration": "N572LA", "icao24": "A7A1B2"}}]}
CENSUS_CUR = [["CTY_CODE", "CTY_NAME", "I_COMMODITY", "GEN_VAL_MO", "time"], ["3370", "CHILE", "030441", "80000000", "2026-10"]]
CENSUS_PRIOR = [["CTY_CODE", "CTY_NAME", "I_COMMODITY", "GEN_VAL_MO", "time"], ["3370", "CHILE", "030441", "100000000", "2025-10"]]


# ------------------------------------------------------------------ parsers
def test_wb():
    o = F.fetch_wb_wgi({}, FakeGet({"worldbank": ok(WB)}), NOW)
    assert o["value"] == 67.97 and o["observed"] == "2024" and o["data_class"] == "LIVE"


def test_wb_error_message():
    with pytest.raises(F.FetchError):
        F.fetch_wb_wgi({}, FakeGet({"worldbank": ok([{"message": [{"id": "120", "value": "Invalid value"}]}])}), NOW)


def test_usitc_rate_parsed():
    o = F.fetch_usitc_301({}, FakeGet({"usitc": ok(USITC)}), NOW)
    assert o["value"] == 12.5 and "broker" in o["note"]


def test_usitc_missing_heading_fails_loudly():
    with pytest.raises(F.FetchError):
        F.fetch_usitc_301({}, FakeGet({"usitc": ok(USITC[1:])}), NOW)


def test_faa_parse_ignores_ga_closure_and_scores_delay():
    upd, ev = F.parse_faa_xml(FAA_XML)
    assert upd.startswith("Sat Dec 5")
    by = {(e["airport"], e["severity"]) for e in ev}
    assert ("PHL", 1) in by and ("MIA", 0) in by and all(e["airport"] in ("MIA", "PHL") for e in ev)
    o = F.fetch_faa_status({}, FakeGet({"nasstatus": ok(FAA_XML)}), NOW)
    assert o["value"] == 1
    assert F.fetch_faa_status({}, FakeGet({"nasstatus": ok(FAA_GS)}), NOW)["value"] == 2
    o = F.fetch_faa_status({}, FakeGet({"nasstatus": ok(FAA_CLEAR)}), NOW)
    assert o["value"] == 0 and o["observed"].startswith("2026-12-05T17:10:31")


def test_faa_bad_xml():
    with pytest.raises(F.FetchError):
        F.fetch_faa_status({}, FakeGet({"nasstatus": ok("<html>maintenance</html")}), NOW)


def test_scel_parse():
    o = F.fetch_awc_scel({}, FakeGet({"taf": ok(TAF), "metar": ok(METAR)}), NOW)
    v = o["value"]
    # 5000 m TEMPO mist is published as 3.11 SM -> ~5005 m, which is Normal (>= 5,000 m)
    assert v["ceiling_ft"] == 2000 and 4990 < v["visibility_m"] < 5100 and not v["thunderstorm"]
    assert evaluate(IND["5.1"], o, NOW)["status"] == "NORMAL"
    taf2 = json.loads(json.dumps(TAF))
    taf2[0]["fcsts"][1]["visib"] = 2.5
    o2 = F.fetch_awc_scel({}, FakeGet({"taf": ok(taf2), "metar": ok(METAR)}), NOW)
    assert evaluate(IND["5.1"], o2, NOW)["status"] == "WARNING"
    taf2[0]["fcsts"][1]["wxString"] = "TSRA"
    o3 = F.fetch_awc_scel({}, FakeGet({"taf": ok(taf2), "metar": ok(METAR)}), NOW)
    assert evaluate(IND["5.1"], o3, NOW)["status"] == "CRITICAL"


def test_nws():
    o = F.fetch_nws_alerts({}, FakeGet({"weather.gov": ok(NWS_EMPTY)}), NOW)
    assert o["value"] == 0
    o = F.fetch_nws_alerts({}, FakeGet({"weather.gov": ok(NWS_WINTER)}), NOW)
    assert o["value"] == 3 and evaluate(IND["5.2"], o, NOW)["status"] == "CRITICAL"


def test_openmeteo():
    o = F.fetch_openmeteo_rain({}, FakeGet({"open-meteo": ok(OM)}), NOW)
    assert o["value"] == 21.5 and "Temuco" in o["display"]
    with pytest.raises(F.FetchError):
        F.fetch_openmeteo_rain({}, FakeGet({"open-meteo": ok(OM[:2])}), NOW)


def test_kev_watchlist_and_ransomware_escalation():
    cfg = {"watchlist": IND["6.1"]["watchlist"]}
    o = F.fetch_cisa_kev(cfg, FakeGet({"cisa.gov": ok(KEV)}), NOW)
    assert o["value"] == 1 and o["escalation"] is None      # Fortinet within 7 days; Microsoft too old; Acme not on list
    cfg["watchlist"].append("Acme")
    o = F.fetch_cisa_kev(cfg, FakeGet({"cisa.gov": ok(KEV)}), NOW)
    assert o["value"] == 2 and o["escalation"] == "CRITICAL"


def test_sec():
    o = F.fetch_sec_cyber({}, FakeGet({"data.sec.gov": ok(AAL), "efts.sec.gov": ok(EFTS0)}), NOW)
    assert o["value"] == 0 and not o["partial"]
    o = F.fetch_sec_cyber({}, FakeGet({"data.sec.gov": ok(AAL_105), "efts.sec.gov": ok(EFTS0)}), NOW)
    assert o["value"] == 1
    o = F.fetch_sec_cyber({}, FakeGet({"data.sec.gov": ok(AAL), "efts.sec.gov": FAIL}), NOW)
    assert o["partial"] and evaluate(IND["6.2"], o, NOW)["status"] == "UNAVAILABLE"
    with pytest.raises(F.FetchError):
        F.fetch_sec_cyber({}, FakeGet({"data.sec.gov": FAIL, "efts.sec.gov": FAIL}), NOW)


def test_bcch():
    o = F.fetch_bcch_fx({"BCCH_TOKEN": "t"}, FakeGet({"bcentral": ok(BCCH)}), NOW)
    assert o["value"] == pytest.approx(5.41, abs=0.01) and o["observed"] == "2026-12-01"
    with pytest.raises(F.FetchError):
        F.fetch_bcch_fx({}, FakeGet({}), NOW)


def test_eia():
    o = F.fetch_eia_jet({"EIA_API_KEY": "k"}, FakeGet({"eia.gov": ok(EIA)}), NOW)
    assert o["value"] == pytest.approx(-1.83, abs=0.01) and o["observed"] == "2026-10-16"


def test_census():
    def router(url, params=None, **kw):
        return ok(CENSUS_CUR) if params["time"] == "2026-10" else (ok(CENSUS_PRIOR) if params["time"] == "2025-10"
                                                                     else HttpResult(False, 204, "", "no content"))
    o = F.fetch_census_salmon({"CENSUS_API_KEY": "k"}, router, NOW)
    assert o["value"] == -20.0 and evaluate(IND["3.3"], o, NOW)["status"] == "WARNING"
    with pytest.raises(F.FetchError):
        F.fetch_census_salmon({}, FakeGet({}), NOW)


def test_aviationstack_verified_and_delay():
    cfg = {"AVIATIONSTACK_KEY": "k", "reference_flight": MV["reference_flight"]}
    o = F.fetch_aviationstack_ref(cfg, FakeGet({"aviationstack": ok(AVS)}), NOW)
    assert o["value"] == 3.5 and o["details"]["identity_verified"] is True
    assert evaluate(IND["4.1"], o, NOW)["status"] == "WARNING"


def test_aviationstack_unverified_without_registration_and_cancelled():
    d = json.loads(json.dumps(AVS))
    d["data"][0]["aircraft"] = None
    d["data"][0]["flight_status"] = "cancelled"
    d["data"][0]["departure"]["delay"] = None
    d["data"][0]["departure"]["actual"] = None
    cfg = {"AVIATIONSTACK_KEY": "k", "reference_flight": MV["reference_flight"]}
    o = F.fetch_aviationstack_ref(cfg, FakeGet({"aviationstack": ok(d)}), NOW)
    assert o["details"]["identity_verified"] is False and o["escalation"] == "CRITICAL"
    assert evaluate(IND["4.1"], o, NOW)["status"] == "CRITICAL"


def test_aviationstack_api_error():
    cfg = {"AVIATIONSTACK_KEY": "k", "reference_flight": MV["reference_flight"]}
    with pytest.raises(F.FetchError):
        F.fetch_aviationstack_ref(cfg, FakeGet({"aviationstack": ok({"error": {"code": "usage_limit_reached"}})}), NOW)


def test_aviationstack_not_in_auto_fetchers():
    assert "aviationstack_ref" not in F.FETCHERS


# ------------------------------------------------------------------ failure handling + resolution chain
def test_fetchers_raise_on_http_failure():
    for name, fn in F.FETCHERS.items():
        cfg = {"CENSUS_API_KEY": "k", "BCCH_TOKEN": "t", "EIA_API_KEY": "k", "watchlist": ["x"]}
        with pytest.raises(F.FetchError):
            fn(cfg, FakeGet({"": FAIL}), NOW)


def test_fetchers_raise_on_malformed_json():
    for name, fn in F.FETCHERS.items():
        cfg = {"CENSUS_API_KEY": "k", "BCCH_TOKEN": "t", "EIA_API_KEY": "k", "watchlist": ["x"]}
        with pytest.raises(F.FetchError):
            fn(cfg, FakeGet({"": ok("{not json")}), NOW)


def test_resolution_chain(tmp_path):
    store = LastGoodStore(tmp_path / "lg.json")
    ind = IND["4.2"]
    # 1) no live value, no last-good -> dated fallback, never labelled LIVE
    o = resolve(ind, MV, live_obs=None, live_error="HTTP 503", store=store)
    assert o["source_kind"] == "fallback" and o["data_class"] == "MANUAL" and o["observed"].startswith("2026-12-05")
    # 2) live success stored; later failure returns that genuine value as last_good
    live = F.fetch_faa_status({}, FakeGet({"nasstatus": ok(FAA_CLEAR)}), NOW)
    assert resolve(ind, MV, live_obs=live, store=store)["source_kind"] == "live"
    o = resolve(ind, MV, live_obs=None, live_error="timeout", store=LastGoodStore(tmp_path / "lg.json"))
    assert o["source_kind"] == "last_good" and o["retrieved"] == live["retrieved"] and o["fetch_error"] == "timeout"
    # 3) indicator with no fallback -> unavailable (gray), not zero
    o = resolve(IND["5.3"], MV, live_obs=None, live_error="HTTP 503", store=LastGoodStore(tmp_path / "x.json"))
    assert o["value"] is None and evaluate(IND["5.3"], o, NOW)["status"] == "UNAVAILABLE"


def test_store_rejects_non_live(tmp_path):
    s = LastGoodStore(tmp_path / "lg.json")
    assert not s.put("4.2", {"value": 0, "source_kind": "fallback"})
    assert not s.put("4.2", {"value": None, "source_kind": "live"})
    assert s.get("4.2") is None


def test_manual_session_override(tmp_path):
    o = resolve(IND["1.2"], MV, overrides={"1.2": {"value": 3, "display": "Level 3", "observed": "2026-12-07",
                                                     "checked": "2026-12-07"}})
    assert o["source_kind"] == "session" and evaluate(IND["1.2"], o, NOW)["status"] == "WARNING"


def test_modeled_values():
    o = resolve(IND["7.3"], MV, model_ctx={"tariff_pct": None})
    assert round(o["value"], 2) == 7.07 and o["data_class"] == "MODELED"
    o = resolve(IND["7.3"], MV, model_ctx={"tariff_pct": 22.5, "tariff_source": "live policy rate"})
    assert evaluate(IND["7.3"], o, NOW)["status"] == "WARNING"
    assert resolve(IND["8.1"], MV, model_ctx={"route": "miami"})["value"] == pytest.approx(30555, abs=2)


def test_aviationstack_budget(tmp_path):
    b = AviationstackBudget(tmp_path / "u.json", monthly_cap=2, min_interval_hours=4)
    t0 = datetime(2026, 12, 7, 10, tzinfo=timezone.utc)
    assert b.can_call(t0)[0]
    b.record(t0)
    assert not b.can_call(t0.replace(hour=12))[0]          # interval guard
    b.record(t0.replace(hour=15))
    assert not b.can_call(t0.replace(hour=20))[0]          # monthly cap
    assert b.can_call(datetime(2027, 1, 1, 1, tzinfo=timezone.utc))[0]


def test_redaction():
    assert "SECRET123" not in redact("https://x?access_key=SECRET123&a=1")
    assert "tok9" not in redact("failed tok9", ["tok9"])


class _Sess:
    def __init__(self, exc=None, status=200, text="{}"):
        self.exc, self.status, self.text = exc, status, text
        self.n = 0

    def get(self, *a, **k):
        self.n += 1
        if self.exc:
            raise self.exc

        class R:
            pass
        r = R()
        r.status_code, r.text, r.headers = self.status, self.text, {"Retry-After": "60"}
        return r


def test_http_get_timeout_retry_and_errors(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    s = _Sess(exc=requests.exceptions.Timeout())
    r = http_get("https://x", session=s)
    assert not r.ok and s.n == 2 and "timed out" in r.error
    s = _Sess(status=429)
    r = http_get("https://x", session=s)
    assert not r.ok and r.status == 429 and s.n == 1
    s = _Sess(exc=requests.exceptions.ConnectionError("boom key=ABC"))
    r = http_get("https://x", params={"key": "ABC"}, session=s)
    assert "ABC" not in r.error


# ------------------------------------------------------------------ keyless fallbacks (7.1 SII, 7.2 EIA page)
def _sii_html():
    months = "".join(f"<th>{m}</th>" for m in ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"])
    rows = []
    for day in range(1, 32):
        cells = [""] * 12
        if day == 2:
            cells[10] = "981,82"          # Nov 2
        if day == 30:
            cells[10] = "1.033,62"        # Nov 30
        if day == 1:
            cells[11] = "1.034,97"        # Dec 1
        rows.append("<tr><td>%d</td>%s</tr>" % (day, "".join(f"<td>{c}</td>" for c in cells)))
    other = "<table><tr><td>Noviembre</td></tr><tr><td>1</td><td>x</td></tr></table>"
    return f"<html>{other}<table><tr><th>D&iacute;a</th>{months}</tr>{''.join(rows)}<tr><td>Promedio</td></tr></table></html>"


def test_sii_parse_and_fx_fallback_without_credentials():
    pts = F.parse_sii_dolar(_sii_html(), 2026)
    assert len(pts) == 3 and max(pts)[1] == 1034.97
    o = F.fetch_bcch_fx({}, FakeGet({"sii.cl": ok(_sii_html())}), NOW)
    assert o["value"] == pytest.approx(5.41, abs=0.01) and o["details"]["access_path"].startswith("SII")
    assert o["observed"] == "2026-12-01" and o["data_class"] == "LIVE"


def test_bcch_api_failure_falls_back_to_sii_and_says_so():
    o = F.fetch_bcch_fx({"BCCH_TOKEN": "t"}, FakeGet({"bcentral": FAIL, "sii.cl": ok(_sii_html())}), NOW)
    assert "BCCh API failed" in o["note"]


def test_sii_layout_change_fails_loudly():
    with pytest.raises(F.FetchError):
        F.fetch_bcch_fx({}, FakeGet({"sii.cl": ok("<table><tr><td>nothing</td></tr></table>")}), NOW)


EIA_PAGE = """<table><tr><th>Year-Month</th><th colspan=2>Week 1</th></tr>
<tr><td>2026-Sep</td><td>09/04</td><td>4.082</td><td>09/11</td><td>4.418</td><td>09/18</td><td>4.584</td><td>09/25</td><td>4.351</td><td></td><td></td></tr>
<tr><td>2026-Oct</td><td>10/02</td><td>4.416</td><td>10/09</td><td>4.405</td><td>10/16</td><td>4.500</td><td>10/23</td><td>4.623</td><td>10/30</td><td>4.464</td></tr>
<tr><td>2026-Nov</td><td>11/06</td><td>4.090</td><td>11/13</td><td>4.028</td><td>11/20</td><td>3.708</td><td>11/27</td><td>3.406</td><td>&nbsp;</td><td>&nbsp;</td></tr></table>"""


def test_eia_page_fallback_without_key():
    o = F.fetch_eia_jet({}, FakeGet({"eia.gov/dnav": ok(EIA_PAGE)}), NOW)
    assert o["value"] == pytest.approx(-23.70, abs=0.01) and o["observed"] == "2026-11-27"
    assert "keyless" in o["details"]["access_path"]
    assert evaluate(IND["7.2"], o, NOW)["status"] == "NORMAL"


def test_eia_year_rollover():
    html = "<table><tr><td>2026-Dec</td><td>12/04</td><td>3.1</td><td>12/11</td><td>3.2</td><td>12/18</td><td>3.3</td><td>12/25</td><td>3.4</td><td>01/01</td><td>3.5</td></tr></table>"
    pts = F.parse_eia_weekly_page(html)
    assert ("2027-01-01", 3.5) in pts


def test_eia_page_garbage_fails():
    with pytest.raises(F.FetchError):
        F.fetch_eia_jet({}, FakeGet({"eia.gov/dnav": ok("<html>maintenance</html>")}), NOW)
