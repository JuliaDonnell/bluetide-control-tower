"""BlueTide Global | Chile Salmon Control Tower  (Streamlit entry point)

SCMT 467 International Transportation, Texas A&M University.
Hypothetical shipment: 10,000 lb fresh Atlantic salmon fillets, Puerto Montt -> Santiago -> Philadelphia.
"""
from __future__ import annotations

import copy
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

import plotly.graph_objects as go
import streamlit as st

from controltower import config as C
from controltower import fetchers as F
from controltower import registry, ui
from controltower.cache import AviationstackBudget, LastGoodStore
from controltower.resolve import resolve
from controltower.risk import RANK, band_label, evaluate, parse_ts, rollup
from controltower.scenario import (BASELINE_SCENARIO, PRESETS, evaluate_exceptions, landed_cost, preset_values,
                                   route_emissions)

st.set_page_config(page_title="BlueTide Global | Chile Salmon Control Tower", layout="wide",
                   initial_sidebar_state="expanded")
st.markdown(ui.CSS, unsafe_allow_html=True)

PAGES = ["Executive Control Tower", "Indicator Register", "Exception Monitoring", "Scenario Analysis",
         "Operator Guide & Sources"]
SECRET_KEYS = ["CENSUS_API_KEY", "CENSUS_CHILE_CODE", "AVIATIONSTACK_KEY", "AVIATIONSTACK_ALLOW_HTTP",
               "AVIATIONSTACK_MONTHLY_CAP", "BCCH_TOKEN", "BCCH_USER", "BCCH_PASS", "EIA_API_KEY",
               "OPENSKY_CLIENT_ID", "OPENSKY_CLIENT_SECRET", "contact_email"]
KEYED = {"census_salmon": "CENSUS_API_KEY", "bcch_fx": "BCCH_TOKEN|BCCH_USER", "eia_jet": "EIA_API_KEY"}


# ============================================================ data loading
OPTIONAL_DEFAULTS = {"unit": "", "relevance": "", "api_auth": "", "proxy_note": "", "proposed_note": "",
                     "type_justification": "", "source_url": "", "watchlist": [], "tariff_tiers": False}


def normalize_indicators(reg: dict) -> dict:
    """Fill optional fields so the app works with any version of indicators.json (older files lack
    'short', 'publication_frequency' and 'retrieval_frequency'). Required fields are still validated
    by registry.load_indicators()."""
    for ind in reg.get("indicators", []):
        for k, v in OPTIONAL_DEFAULTS.items():
            if ind.get(k) is None:
                ind[k] = list(v) if isinstance(v, list) else v
        if not ind.get("short"):
            n = ind.get("name", ind.get("id", ""))
            ind["short"] = n if len(n) <= 46 else n[:44] + "..."
        if not ind.get("publication_frequency"):
            ind["publication_frequency"] = ind.get("frequency", "")
        if not ind.get("retrieval_frequency"):
            ind["retrieval_frequency"] = ("Manual update by the owner" if ind.get("data_class") == "MANUAL" else
                                          "Calculated in the app" if ind.get("data_class") == "MODELED" else
                                          "Automatic, cached up to 10 min")
    return reg


@st.cache_data(show_spinner=False)
def load_registry():
    return normalize_indicators(registry.load_indicators())


@st.cache_data(show_spinner=False)
def load_manual_file():
    return registry.load_manual_values()


def read_secrets() -> dict:
    cfg = {}
    for k in SECRET_KEYS:
        try:
            v = st.secrets.get(k)
        except Exception:      # no secrets file configured yet: app must still run
            v = None
        if v not in (None, ""):
            cfg[k] = str(v)
    return cfg


@st.cache_resource(show_spinner=False)
def runtime(cap: int):
    return {"store": LastGoodStore(C.LAST_GOOD_PATH),
            "budget": AviationstackBudget(C.AVIATIONSTACK_USAGE_PATH, monthly_cap=cap, min_interval_hours=4),
            "opensky": {}}


@st.cache_data(ttl=600, show_spinner=False)
def fetch_all_live(cfg_items: tuple, nonce: int):
    """Runs all automatic fetchers in parallel. Cached 10 minutes and shared by all visitors."""
    cfg = {k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg_items}
    reg = registry.load_indicators()
    jobs = {i["id"]: i["fetcher"] for i in reg["indicators"] if i["data_class"] == "LIVE" and i["fetcher"] in F.FETCHERS}

    def run(fname):
        t0 = time.time()
        try:
            return F.FETCHERS[fname](cfg), None, time.time() - t0
        except F.FetchError as ex:
            return None, str(ex), time.time() - t0
        except Exception as ex:  # never let one source break the dashboard
            return None, f"Unexpected error in {fname}: {type(ex).__name__}", time.time() - t0

    with ThreadPoolExecutor(max_workers=8) as pool:
        futs = {iid: pool.submit(run, fname) for iid, fname in jobs.items()}
        results = {iid: f.result() for iid, f in futs.items()}
    return results, datetime.now(timezone.utc).isoformat(timespec="seconds")


def init_state():
    ss = st.session_state
    ss.setdefault("page", PAGES[0])
    ss.setdefault("presenter", "All presenters")
    ss.setdefault("manual_overrides", {})
    ss.setdefault("nonce", 0)
    ss.setdefault("planned_route", "direct")
    ss.setdefault("exc_log", [])
    ss.setdefault("ref_msg", "")
    ss.setdefault("ref_flight", dict(load_manual_file().get("reference_flight", {})))
    for k, v in BASELINE_SCENARIO.items():
        ss.setdefault(f"scn_{k}", v)
        ss.setdefault(f"exc_{k}", v)


def fmt_ts(value) -> str:
    dt = parse_ts(value)
    if not dt:
        return str(value) if value else "n/a"
    if isinstance(value, str) and len(value) <= 10:
        return value
    try:
        from zoneinfo import ZoneInfo
        local = dt.astimezone(ZoneInfo("America/Chicago"))
        return f"{local:%Y-%m-%d %H:%M} CT ({dt:%H:%M} UTC)"
    except Exception:
        return f"{dt:%Y-%m-%d %H:%M} UTC"


def build_state():
    reg = load_registry()
    mv = load_manual_file()
    cfg = read_secrets()
    cap = int(cfg.get("AVIATIONSTACK_MONTHLY_CAP", 60) or 60)
    rt = runtime(min(cap, 95))
    ind_map = registry.by_id(reg)
    cfg_items = tuple(sorted(cfg.items())) + (("watchlist", tuple(ind_map["6.1"].get("watchlist", []))),)
    live, refreshed = fetch_all_live(cfg_items, st.session_state.nonce)

    obs, evs = {}, {}
    now = datetime.now(timezone.utc)
    for ind in reg["indicators"]:
        iid = ind["id"]
        if ind["data_class"] != "LIVE" or iid == "4.1":
            continue
        lo, err, _ = live.get(iid, (None, "Not run", 0))
        obs[iid] = resolve(ind, mv, live_obs=lo, live_error=err, store=rt["store"])
    # 4.1 runs only on demand (budget); otherwise last genuinely retrieved value or dated fallback
    obs["4.1"] = resolve(ind_map["4.1"], mv, live_obs=None,
                         live_error="On-demand only (free-tier budget): use 'Check reference flight' in the Indicator Register",
                         store=rt["store"])
    for ind in reg["indicators"]:
        if ind["data_class"] == "MANUAL":
            obs[ind["id"]] = resolve(ind, mv, overrides=st.session_state.manual_overrides)

    # modeled indicators use the policy-level tariff when it is genuinely available
    t_obs = obs.get("3.1") or {}
    t_eval = evaluate(ind_map["3.1"], t_obs, now)
    if t_obs.get("value") is not None and t_eval["status"] != "UNAVAILABLE":
        src = {"live": "live USITC policy rate", "last_good": "last retrieved USITC policy rate",
               "fallback": f"dated policy observation ({t_obs.get('observed')})"}.get(t_obs.get("source_kind"), "policy rate")
        ctx = {"tariff_pct": float(t_obs["value"]), "tariff_source": src}
    else:
        ctx = {"tariff_pct": None}
    ctx["route"] = st.session_state.planned_route
    for iid in ("7.3", "8.1"):
        obs[iid] = resolve(ind_map[iid], mv, model_ctx=ctx)

    for ind in reg["indicators"]:
        evs[ind["id"]] = evaluate(ind, obs.get(ind["id"]), now)
    cats = registry.by_category(reg)
    rolls = {cid: rollup([evs[i["id"]] for i in inds]) for cid, inds in cats.items()}
    return dict(reg=reg, mv=mv, cfg=cfg, rt=rt, live=live, refreshed=refreshed, obs=obs, evs=evs,
                cats=cats, rolls=rolls, ind_map=ind_map, now=now)


# ============================================================ helpers
def value_text(o):
    if not o or o.get("value") is None and not o.get("escalation"):
        return "Unavailable"
    return o.get("display") or str(o.get("value"))


def short_name(ind):
    n = ind["name"]
    return n if len(n) <= 46 else n[:44] + "..."


def source_kind_text(o):
    k = (o or {}).get("source_kind")
    return {
        "live": "Live value retrieved from the source API.",
        "last_good": "Live refresh failed; showing the last value genuinely retrieved by this deployment.",
        "fallback": "Live value unavailable; showing a dated historical observation recorded during framework research (not live).",
        "manual": "Manual observation from manual_values.json.",
        "session": "Manual observation entered in this browser session (not yet saved to GitHub).",
        "modeled": "Calculated from project assumptions (Milestones 3 and 7).",
        "none": "No valid value has been retrieved.",
    }.get(k, "")


def exception_inputs(prefix):
    ss = st.session_state
    return dict(delay_hours=float(ss[f"{prefix}delay_hours"]), cancelled=bool(ss[f"{prefix}cancelled"]),
                disruption_point=ss[f"{prefix}disruption_point"], capacity_confirmed=bool(ss[f"{prefix}capacity_confirmed"]),
                hours_to_departure=float(ss[f"{prefix}hours_to_departure"]), temp_c=float(ss[f"{prefix}temp_c"]),
                minutes_outside=float(ss[f"{prefix}minutes_outside"]), regulatory_hold=bool(ss[f"{prefix}regulatory_hold"]),
                hold_agency=ss[f"{prefix}hold_agency"])


def go_to(page, presenter=None):
    st.session_state.page = page
    if presenter:
        st.session_state.presenter = presenter


# ============================================================ sidebar
def sidebar(S):
    with st.sidebar:
        st.markdown("### BlueTide Global")
        st.caption("Chile Salmon Control Tower")
        st.radio("Section", PAGES, key="page", label_visibility="collapsed")
        st.markdown("---")
        st.caption("PRESENTER QUICK JUMP")
        labels = {"Person 1": "Person 1 | Country & Supplier", "Person 2": "Person 2 | Transport & Weather",
                  "Person 3": "Person 3 | Tariff & Financial", "Person 4": "Person 4 | Cyber & ESG"}
        for p, lbl in labels.items():
            st.button(lbl, key=f"jump_{p}", on_click=go_to, args=("Indicator Register", p))
        st.button("All categories", key="jump_all", on_click=go_to, args=("Indicator Register", "All presenters"))
        st.markdown("---")
        if st.button("Refresh live data", key="refresh"):
            st.session_state.nonce += 1
            st.rerun()
        st.caption(f"Last refresh: {fmt_ts(S['refreshed'])}")
        live_ok = sum(1 for v in S["live"].values() if v[0] is not None)
        st.caption(f"Automatic feeds responding: {live_ok} of {len(S['live'])}")
        if not S["cfg"]:
            st.caption("No API keys configured: keyed feeds show dated fallbacks or UNAVAILABLE.")
        st.caption("Student project. Built with AI assistance and verified by the team; see Operator Guide.")


# ============================================================ page 1: executive
EXEC_LABEL = {  # compact labels for the executive cards only; full names stay in the Indicator Register
    "1.1": "Political stability", "1.2": "Travel advisory", "1.3": "Sovereign outlook",
    "2.1": "FDA refusals", "2.2": "SMA enforcement", "2.3": "Parent leverage",
    "3.1": "Sec. 301 rate", "3.2": "Fed. Register", "3.3": "U.S. imports YoY",
    "4.1": "Ref. flight delay", "4.2": "FAA MIA / PHL", "4.3": "LatAm load factor",
    "5.1": "SCL visibility", "5.2": "NWS MIA / PHL", "5.3": "Ruta 5 rain",
    "6.1": "CISA KEV matches", "6.2": "Carrier cyber filings", "6.3": "Fictitious pickups",
    "7.1": "USD/CLP 30-day", "7.2": "Jet fuel 4-week", "7.3": "Landed cost / lb",
    "8.1": "Projected CO2e", "8.2": "Forced-labor screen", "8.3": "ASC/BAP sites",
}


def _plural(n, word):
    n = int(n)
    return f"{n} {word}{'' if n == 1 else 's'}"


def exec_key_value(ind, o, ev):
    """Short, readable key value for the executive cards. Returns (text, muted). The full value text
    is unchanged in the Indicator Register and appears on hover."""
    o = o or {}
    v = o.get("value")
    if ev["status"] == "UNAVAILABLE":
        if v is None and not o.get("escalation"):
            return "No data", True
        if ev.get("expired"):
            return "Expired", True
        if o.get("partial"):
            return "Incomplete", True
    iid = ind["id"]
    try:
        if iid == "4.1" and v is None and o.get("escalation"):
            return "Cancelled", False
        if v is None:
            return "Escalated", False
        fmt = {
            "1.1": lambda: f"{v:.1f} / 100",
            "1.2": lambda: f"Level {int(v)}",
            "1.3": lambda: f"{int(v)} negative",
            "2.1": lambda: _plural(v, "refusal"),
            "2.2": lambda: _plural(v, "new action"),
            "2.3": lambda: f"{v:.2f}x",
            "3.1": lambda: f"{v:g}%",
            "3.2": lambda: _plural(v, "notice"),
            "3.3": lambda: f"{v:+.1f}%",
            "4.1": lambda: f"{v:.1f} h late",
            "4.2": lambda: {0: "No delays", 1: "Delays 30-90 min", 2: "Stop / >90 min"}.get(int(v), str(v)),
            "4.3": lambda: f"{v:.1f}%",
            "5.1": lambda: ("Thunderstorm" if v.get("thunderstorm") else
                            (f"{v['visibility_m'] / 1000:.0f} km" if v.get("visibility_m") is not None else "n/a")
                            + (f" / {v['ceiling_ft']:,} ft" if v.get("ceiling_ft") is not None else " / no ceiling")),
            "5.2": lambda: {0: "No alerts", 1: "Minor", 2: "Moderate", 3: "Severe", 4: "Extreme"}.get(int(v), str(v)),
            "5.3": lambda: f"{v:.1f} mm/day",
            "6.1": lambda: _plural(v, "match").replace("matchs", "matches"),
            "6.2": lambda: _plural(v, "filing"),
            "6.3": lambda: f"{v:.1f}%",
            "7.1": lambda: f"{(o.get('details') or {}).get('signed_change_pct', o.get('signed_change_pct', v)):+.2f}%",
            "7.2": lambda: f"{v:+.1f}%",
            "7.3": lambda: f"${v:.2f}",
            "8.1": lambda: f"{v:,.0f} kg",
            "8.2": lambda: {0: "Cleared", 1: "Not cleared", 2: "Match found"}.get(int(v), str(v)),
            "8.3": lambda: f"{v:.0f}%",
        }[iid]
        return fmt(), False
    except Exception:
        txt = value_text(o)
        return (txt[:16] + "...") if len(txt) > 18 else txt, False

def route_map(S):
    L = C.LOCATIONS
    fig = go.Figure()

    def line(a, b, name, color, dash, width):
        fig.add_trace(go.Scattergeo(lon=[L[a]["lon"], L[b]["lon"]], lat=[L[a]["lat"], L[b]["lat"]], mode="lines",
                                    line=dict(color=color, width=width, dash=dash), name=name, hoverinfo="name",
                                    showlegend=False))

    line("PMC", "SCL", "Refrigerated truck, Puerto Montt-Santiago (primary, ~1,000 km)", "#5FD3B3", "solid", 4)
    line("SCL", "PHL", "Proposed direct SCL-PHL air (UNCONFIRMED service)", "#7FC8D6", "dash", 2.5)
    fig.add_trace(go.Scattergeo(lon=[L["SCL"]["lon"], L["MIA"]["lon"], L["PHL"]["lon"]],
                                lat=[L["SCL"]["lat"], L["MIA"]["lat"], L["PHL"]["lat"]], mode="lines",
                                line=dict(color="#F2B544", width=2.5, dash="dot"),
                                name="Contingency SCL-MIA-PHL", hoverinfo="name", showlegend=False))
    fig.add_trace(go.Scattergeo(lon=[v["lon"] for v in L.values()], lat=[v["lat"] for v in L.values()],
                                text=[k if k != "PMC" else "Puerto Montt" for k in L], hovertext=[v["name"] for v in L.values()],
                                mode="markers+text", textposition=["middle left", "middle left", "middle left", "middle right"],
                                hoverinfo="text",
                                textfont=dict(color="#FFFFFF", size=12),
                                marker=dict(size=10, color="#FFFFFF", line=dict(color=C.TEAL, width=3)), showlegend=False))
    pos = S["rt"]["opensky"].get("pos")
    o41 = S["obs"].get("4.1") or {}
    verified = bool((o41.get("details") or {}).get("identity_verified")) and o41.get("source_kind") in ("live", "last_good")
    if pos and verified:
        fig.add_trace(go.Scattergeo(lon=[pos["lon"]], lat=[pos["lat"]], mode="markers+text",
                                    text=[f"Reference aircraft {pos.get('callsign') or ''}"], textposition="top center",
                                    textfont=dict(color="#F2B544", size=11),
                                    marker=dict(symbol="triangle-up", size=14, color="#F2B544"),
                                    name="Comparable LATAM Cargo aircraft (ADS-B, not our shipment)", showlegend=False))
    fig.update_geos(projection_type="natural earth", showland=True, landcolor="#1F4C63", showocean=True,
                    oceancolor="#0B2635", showcountries=True, countrycolor="#3A7891", coastlinecolor="#3A7891",
                    showlakes=False, bgcolor=C.NAVY, lataxis_range=[-48, 46], lonaxis_range=[-118, -30],
                    showframe=False)
    fig.update_layout(height=440, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor=C.NAVY, showlegend=False)
    return fig, (pos is not None and verified)


def page_executive(S):
    st.markdown(ui.header("BlueTide Global | Chile Salmon Control Tower",
                          "SCMT 467 project | 10,000 lb fresh Atlantic salmon fillets | AquaChile, Puerto Montt to "
                          "BlueTide Global, Philadelphia | LATAM Cargo (backup: American Airlines Cargo)",
                          [f"Last data refresh: {fmt_ts(S['refreshed'])}",
                           "Hypothetical shipment: targets and modeled values are not shipment readings"]),
                unsafe_allow_html=True)
    st.markdown(ui.grid([
        ui.kpi("Target transit", ui.nb("72 hours"), "Door to door; project target", "PROJECT TARGET"),
        ui.kpi("Target product temperature", ui.nb("0–2 °C"), "Operational target, not a regulatory limit", "PROJECT TARGET"),
        ui.kpi("Modeled landed cost", ui.nb("$70,661.88"), "$7.07 per lb | Milestone 3 model, CIP PHL", "MODELED"),
        ui.kpi("Modeled transport emissions", ui.nb("26,407 kg CO₂e"), "Milestone 7 estimate, not measured", "MODELED"),
    ]), unsafe_allow_html=True)

    evs, obs, ind_map = S["evs"], S["obs"], S["ind_map"]
    n = {s: sum(1 for e in evs.values() if e["status"] == s) for s in ("CRITICAL", "WARNING", "UNAVAILABLE", "NORMAL")}
    n_stale = sum(1 for e in evs.values() if e["stale"] and not e["expired"])
    exc = evaluate_exceptions(**exception_inputs("exc_"))
    n_exc = sum(1 for x in exc if x["triggered"])
    st.markdown(ui.grid([ui.sumbox(n["CRITICAL"], "Critical risks", C.STATUS_COLORS["CRITICAL"]),
                         ui.sumbox(n["WARNING"], "Active warnings", C.STATUS_COLORS["WARNING"]),
                         ui.sumbox(n["NORMAL"], "Normal", C.STATUS_COLORS["NORMAL"]),
                         ui.sumbox(n["UNAVAILABLE"], "Unavailable (gray)", C.STATUS_COLORS["UNAVAILABLE"]),
                         ui.sumbox(n_stale, "Stale data", C.DATA_CLASS_COLORS["STALE"]),
                         ui.sumbox(n_exc, "Exceptions triggered (simulated)", C.NAVY)], "grid6"), unsafe_allow_html=True)

    left, right = st.columns([7, 5])
    with left:
        fig, shown = route_map(S)
        st.plotly_chart(fig, config={"displayModeBar": False})
        st.markdown(ui.legend([("Refrigerated truck, Puerto Montt–Santiago (primary, ~1,000 km)", "#2BA88A", "solid"),
                               ("Proposed direct SCL–PHL air (service UNCONFIRMED)", "#16788A", "dashed"),
                               ("Contingency SCL–MIA–PHL", "#D99A00", "dotted")]), unsafe_allow_html=True)
        st.caption("Schematic routes. Direct Santiago-Philadelphia cargo service is not confirmed. "
                   + ("Reference aircraft position shown from OpenSky ADS-B (not our shipment)." if shown else
                      "Comparable aircraft position appears only after a verified reference-flight check and an OpenSky fix."))
    with right:
        items = []
        order = sorted(evs.items(), key=lambda kv: (-RANK.get(kv[1]["status"], -1), kv[0]))
        for iid, ev in order:
            if ev["status"] not in ("CRITICAL", "WARNING"):
                continue
            ind = ind_map[iid]
            lvl = ev["status"].lower()
            nt = ind["notify"][lvl]
            key, _ = exec_key_value(ind, obs.get(iid), ev)
            items.append(f'<div class="act" style="border-left-color:{C.STATUS_COLORS[ev["status"]]}">'
                         f'<div class="ah"><b>{ui.e(iid)} {ui.e(EXEC_LABEL.get(iid) or ind.get("short") or ind.get("name", iid))}</b>'
                         f'<span class="akv">{ui.e(key)}</span>{ui.status_chip(ev["status"])}</div>'
                         f'<div class="ar"><span class="muted">Owner</span> {ui.e(ind["owner"])}</div>'
                         f'<div class="ar"><span class="muted">Notify</span> {ui.e(nt["recipients"])} | {ui.e(nt["deadline"])}</div></div>')
        unav = [iid for iid, ev in sorted(evs.items()) if ev["status"] == "UNAVAILABLE"]
        stale = [iid for iid, ev in sorted(evs.items()) if ev["stale"] and not ev["expired"]]
        body = "".join(items) or '<div class="muted">No active warnings or critical risks.</div>'
        body += (f'<div class="act act-q"><div class="ar"><b>No current data ({len(unav)}):</b> {ui.e(", ".join(unav) or "none")}</div>'
                 f'<div class="ar"><b>Stale ({len(stale)}):</b> {ui.e(", ".join(stale) or "none")}</div>'
                 f'<div class="ar muted">Unknown risk, not normal. Full responses: Indicator Register.</div></div>')
        st.markdown(f'<div class="actions"><h4>Executive summary: required actions</h4>{body}</div>', unsafe_allow_html=True)

    st.markdown('<div class="sec-title">Risk categories</div>', unsafe_allow_html=True)
    panels = []
    for cat in S["reg"]["categories"]:
        rows = []
        for ind in S["cats"][cat["id"]]:
            ev, o = evs[ind["id"]], obs.get(ind["id"])
            key, muted = exec_key_value(ind, o, ev)
            rows.append({"id": ind["id"], "label": EXEC_LABEL.get(ind["id"], ind.get("short") or short_name(ind)),
                         "key": key, "muted": muted, "status": ev["status"], "tags": ev["tags"],
                         "title": f"{ind['name']}: {value_text(o)}"})
        panels.append(ui.category_panel(cat, S["rolls"][cat["id"]], rows))
    st.markdown(ui.exec_legend() + ui.xgrid(panels), unsafe_allow_html=True)
    st.caption("Category status = highest confirmed level among its three indicators. INCOMPLETE means at least one "
               "indicator is unavailable, so the category cannot be confirmed as fully normal. Thresholds are proposed "
               "management thresholds unless marked ESTABLISHED; none is a regulatory or food-safety requirement.")


# ============================================================ page 2: register
def indicator_detail(S, ind):
    iid = ind["id"]
    o = S["obs"].get(iid) or {}
    ev = S["evs"][iid]
    t = ind["thresholds"]
    lvl = ev["status"].lower() if ev["status"] in RANK else None
    basis = ("Critical band is an ESTABLISHED project contingency trigger; other bands are proposed management thresholds."
             if t.get("established") else "Proposed management thresholds (not regulatory, food-safety or carrier requirements).")
    retrieved = o.get("retrieved") if o.get("source_kind") in ("live", "last_good") else None
    rows = [
        ("Current / last verified value", value_text(o)),
        ("Risk status", f"{ev['status']}" + (f" | {ev['reason']}" if ev["reason"] else "")),
        ("Normal threshold", t["normal_text"]),
        ("Warning threshold", t["warning_text"]),
        ("Critical threshold", t["critical_text"]),
        ("Threshold basis", basis),
        ("Leading / lagging", f"{ind['type']}: {ind['type_justification']}"),
        ("Data classification", " ".join(ev["tags"]) + " | " + source_kind_text(o)),
        ("Authoritative source", ui.link(o.get("source_url") or ind.get("source_url", ""), ind.get("source_name", ""))),
        ("Source observation date", fmt_ts(o.get("observed")) if o.get("observed") else "n/a"),
        ("Last successful retrieval", fmt_ts(retrieved) if retrieved else
         (f"n/a (manual; last checked {o.get('checked')})" if o.get("checked") else "n/a (not retrieved by this deployment)")),
        ("Source publication frequency", ind.get("publication_frequency", ind["frequency"])),
        ("Dashboard retrieval", ind.get("retrieval_frequency", "")),
        ("Responsible owner", ind["owner"]),
        ("Required response now", ind["responses"][lvl] if lvl else "Data unavailable: owner must restore or verify the source before relying on this indicator."),
        ("Notify now", f"{ind['notify'][lvl]['recipients']} | {ind['notify'][lvl]['deadline']}" if lvl else
         f"{ind['owner']} | verify source within 1 business day (proposed)"),
        ("All responses", f"Normal: {ind['responses']['normal']} | Warning: {ind['responses']['warning']} | Critical: {ind['responses']['critical']}"),
        ("All notifications", " | ".join(f"{k.title()}: {v['recipients']} ({v['deadline']})" for k, v in ind["notify"].items())),
        ("Definition", ind["definition"]),
        ("Relevance", ind.get("relevance", "")),
        ("API and authentication", ind.get("api_auth", "")),
    ]
    notes = [x for x in (o.get("note"), ind.get("proxy_note"), ind.get("proposed_note")) if x]
    if o.get("fetch_error"):
        notes.append(f"Live refresh status: {o['fetch_error']}")
    if notes:
        rows.append(("Notes", " | ".join(notes)))
    st.markdown(ui.detail_table(rows, raw_html_keys={"Authoritative source"}), unsafe_allow_html=True)

    if ind.get("tariff_tiers"):
        st.markdown("**Tariff evidence tiers (kept separate)**")
        st.markdown(ui.detail_table([
            ("1. Project model assumption", "12.5% additional duty used in the Milestone 3 landed-cost model ($5,625 on $45,000)."),
            ("2. Published policy rate", f"{value_text(o)}. Authority: Section 301 of the Trade Act of 1974 (USTR forced-labor "
                                         f"actions, FR 2026-15181; CBP CSMS #69326983); exceptions in 9903.05.85-9903.05.92. "
                                         f"{source_kind_text(o)}"),
            ("3. Product-specific applicability", "Not determined (PRIVATE). Requires a licensed customs broker to confirm "
                                                  "classification, origin and any exception at entry. A published policy rate "
                                                  "does not establish this shipment's legal tariff liability."),
        ]), unsafe_allow_html=True)

    d = o.get("details") or {}
    if iid == "3.2" and d.get("documents"):
        for doc in d["documents"]:
            st.markdown(f"- [{doc.get('title')}]({doc.get('html_url')}) ({doc.get('publication_date')}, {doc.get('type')})")
    if iid == "6.1":
        st.caption("Illustrative watchlist (BlueTide Global is hypothetical): " + ", ".join(ind.get("watchlist", [])))
        if d.get("matches"):
            st.dataframe(d["matches"], hide_index=True)
    if iid == "5.1" and (d.get("raw_taf") or d.get("raw_metar")):
        st.code(f"{d.get('raw_metar', '')}\n{d.get('raw_taf', '')}", language=None)
    if iid == "8.1":
        st.radio("Planned route for the emissions estimate", ["direct", "miami"], key="planned_route", horizontal=True,
                 format_func=lambda r: "Proposed direct SCL-PHL" if r == "direct" else "Miami contingency")
    if iid == "4.1":
        reference_flight_controls(S)
    if ind["data_class"] == "MANUAL":
        manual_form(S, ind)


def reference_flight_controls(S):
    rt, cfg = S["rt"], S["cfg"]
    ref = st.session_state.ref_flight
    st.markdown("**Comparable reference flight (real flight, not our shipment)**")
    c1, c2 = st.columns([2, 3])
    with c1:
        ref["flight_iata"] = st.text_input("Flight number (IATA)", ref.get("flight_iata", ""), key="ref_fn").strip().upper()
        ref["registration"] = st.text_input("Expected aircraft registration (optional, from FlightStats)",
                                            ref.get("registration", ""), key="ref_reg").strip().upper()
    with c2:
        used = rt["budget"].used()
        st.caption(f"Aviationstack requests used this month (this deployment): {used} of safety cap {rt['budget'].monthly_cap} "
                   f"(provider allowance 100). Requests are never made automatically.")
        if not cfg.get("AVIATIONSTACK_KEY"):
            st.caption("AVIATIONSTACK_KEY is not configured, so the check is disabled.")
        if st.button("Check reference flight now (uses 1 request)", disabled=not cfg.get("AVIATIONSTACK_KEY"), key="ref_btn"):
            allowed, why = rt["budget"].can_call()
            if not allowed:
                st.session_state.ref_msg = why
            else:
                rt["budget"].record()
                try:
                    o = F.fetch_aviationstack_ref({**cfg, "reference_flight": ref})
                    rt["store"].put("4.1", o)
                    st.session_state.ref_msg = "Retrieved: " + o["display"] + " | " + o["note"]
                except F.FetchError as ex:
                    st.session_state.ref_msg = f"Not retrieved: {ex}"
            st.rerun()
        o41 = S["obs"].get("4.1") or {}
        icao = (o41.get("details") or {}).get("aircraft", {}) or {}
        icao24 = (icao.get("icao24") if isinstance(icao, dict) else None) or ref.get("aircraft_icao24")
        if st.button("Locate aircraft (OpenSky, position only)", disabled=not icao24, key="os_btn"):
            try:
                rt["opensky"]["pos"] = F.fetch_opensky_position(cfg, icao24)
                st.session_state.ref_msg = f"OpenSky position at {rt['opensky']['pos']['time']}"
            except F.FetchError as ex:
                st.session_state.ref_msg = f"OpenSky: {ex}"
            st.rerun()
        if st.session_state.ref_msg:
            st.info(st.session_state.ref_msg)
        st.caption("OpenSky supplies position only; departure delay comes from scheduled vs actual times. If the "
                   "reference flight is delayed at Miami, evaluate contingency availability instead of rerouting "
                   "through the same gateway.")


def manual_form(S, ind):
    iid = ind["id"]
    cur = S["obs"].get(iid) or {}
    with st.form(f"mf_{iid}"):
        st.markdown("**Update manual observation** (session only until you download the file and commit it to GitHub)")
        c = st.columns(2) + st.columns(2)
        val = c[0].text_input(f"Value ({ind.get('unit', '')})", "" if cur.get("value") is None else str(cur.get("value")))
        observed = c[1].text_input("Source observation date (YYYY-MM-DD)", cur.get("observed") or "")
        checked = c[2].text_input("Checked on (YYYY-MM-DD)", date.today().isoformat())
        esc = c[3].selectbox("Owner escalation", ["None", "WARNING", "CRITICAL"], index=0)
        disp = st.text_input("Display text", cur.get("display") or "")
        reason = st.text_input("Escalation reason / note", cur.get("escalation_reason") or "")
        url = st.text_input("Source URL", cur.get("source_url") or ind.get("source_url", ""))
        if st.form_submit_button("Save for this session"):
            try:
                v = None if val.strip() == "" else float(val)
            except ValueError:
                st.error("Value must be a number or blank.")
                return
            if observed and not parse_ts(observed):
                st.error("Observation date must be YYYY-MM-DD.")
                return
            st.session_state.manual_overrides[iid] = {
                "value": v, "display": disp or (str(v) if v is not None else "Not verified"), "observed": observed or None,
                "checked": checked, "escalation": None if esc == "None" else esc, "escalation_reason": reason,
                "source_url": url, "note": reason}
            st.rerun()


def merged_manual_file(S):
    mv = copy.deepcopy(S["mv"])
    for iid, o in st.session_state.manual_overrides.items():
        mv["manual_observations"][iid] = {k: o.get(k) for k in ("value", "display", "observed", "checked", "escalation",
                                                                "escalation_reason", "source_url", "note")}
    mv["reference_flight"] = st.session_state.ref_flight
    mv["file_updated"] = date.today().isoformat()
    return json.dumps(mv, indent=2, ensure_ascii=False)


def page_register(S):
    n_lead = sum(1 for i in S["reg"]["indicators"] if i["type"] == "Leading")
    n_all = len(S["reg"]["indicators"])
    st.markdown(ui.header("Indicator Register", f"{n_all} indicators | {len(S['reg']['categories'])} categories | "
                                                f"{n_lead} leading ({n_lead / n_all:.0%}), {n_all - n_lead} lagging",
                          [f"Last data refresh: {fmt_ts(S['refreshed'])}"]), unsafe_allow_html=True)
    c = st.columns([2, 2, 3])
    c[0].selectbox("Presenter", ["All presenters", "Person 1", "Person 2", "Person 3", "Person 4"], key="presenter")
    status_filter = c[1].multiselect("Status filter", ["CRITICAL", "WARNING", "NORMAL", "UNAVAILABLE"], default=[])
    with c[2]:
        st.download_button("Download manual_values.json (includes session edits)", merged_manual_file(S),
                           file_name="manual_values.json", mime="application/json")
        if st.session_state.manual_overrides:
            st.caption(f"Session edits: {', '.join(sorted(st.session_state.manual_overrides))}")
            if st.button("Discard session edits"):
                st.session_state.manual_overrides = {}
                st.rerun()
    pres = st.session_state.presenter
    cat_ids = C.PRESENTERS.get(pres, [c["id"] for c in S["reg"]["categories"]])
    for cat in S["reg"]["categories"]:
        if cat["id"] not in cat_ids:
            continue
        roll = S["rolls"][cat["id"]]
        flags = []
        if roll["n_unavailable"]:
            flags.append(f"{roll['n_unavailable']} unavailable")
        if roll["n_stale"]:
            flags.append(f"{roll['n_stale']} stale")
        st.markdown(f'<div class="sec-title">{ui.e(cat["name"])} {ui.pill(roll["status"])} '
                    f'<span class="muted">{ui.e(cat["presenter"])} | {ui.e(", ".join(flags) or "all data current")}</span></div>',
                    unsafe_allow_html=True)
        for ind in S["cats"][cat["id"]]:
            ev = S["evs"][ind["id"]]
            if status_filter and ev["status"] not in status_filter:
                continue
            color = ui.LEVEL_TEXT_COLOR.get(ev["status"], "gray")
            label = (f":{color}[**{ev['status']}**]  {ind['id']} {ind['name']}  |  {value_text(S['obs'].get(ind['id']))}"
                     f"  |  {ind['type']}  |  {' '.join(t for t in ev['tags'] if t)}")
            with st.expander(label, expanded=(pres != "All presenters" and ev["status"] in ("WARNING", "CRITICAL"))):
                indicator_detail(S, ind)


# ============================================================ page 3: exceptions
def exception_controls(prefix):
    top, bottom = st.columns(2), st.columns(2)
    c = [top[0], top[1], bottom[0], bottom[1]]
    with c[0]:
        st.markdown("**E1 Flight**")
        st.slider("Expected departure delay (h)", 0.0, 48.0, step=0.5, key=f"{prefix}delay_hours")
        st.checkbox("Flight cancelled", key=f"{prefix}cancelled")
        st.selectbox("Disruption point", ["SCL departure", "MIA gateway", "PHL arrival"], key=f"{prefix}disruption_point")
    with c[1]:
        st.markdown("**E2 Capacity**")
        st.toggle("Carrier capacity confirmed", key=f"{prefix}capacity_confirmed")
        st.slider("Hours to departure", 0.0, 96.0, step=1.0, key=f"{prefix}hours_to_departure")
    with c[2]:
        st.markdown("**E3 Cold chain**")
        st.number_input("Product temperature (°C)", -5.0, 15.0, step=0.1, key=f"{prefix}temp_c")
        st.number_input("Minutes outside 0-2 °C", 0.0, 600.0, step=5.0, key=f"{prefix}minutes_outside")
    with c[3]:
        st.markdown("**E4 Regulatory**")
        st.toggle("Regulatory hold active", key=f"{prefix}regulatory_hold")
        st.selectbox("Agency", ["FDA", "CBP", "USDA/APHIS", "Other"], key=f"{prefix}hold_agency")


def exception_card_html(x):
    color = ui.EXC_COLORS[x["state"]]
    body = (f'<div class="exc" style="border-top-color:{color}"><h5>{ui.e(x["id"])} {ui.e(x["title"])}</h5>'
            f'<div class="tags"><span class="pill" style="background:{color}">{ui.e(x["state"])}</span>{ui.tag("SIMULATED")}</div>'
            f'<span class="muted">Condition:</span> {ui.e(x["condition"])}<br>')
    if x["state"] != "CLEAR":
        body += (f'<span class="muted">Owner:</span> {ui.e(x["owner"])}<br><span class="muted">Response:</span> {ui.e(x["action"])}<br>'
                 f'<span class="muted">Notify:</span> {ui.e(x["recipients"])}<br><span class="muted">Deadline:</span> {ui.e(x["deadline"])}<br>'
                 f'<span class="muted">No message has been sent; this is a simulation.</span>')
    else:
        body += f'<span class="muted">Owner if triggered:</span> {ui.e(x["owner"])}'
    return body + "</div>"


def exception_cards(exc):
    st.markdown(ui.grid([exception_card_html(x) for x in exc]), unsafe_allow_html=True)


def page_exceptions(S):
    st.markdown(ui.header("Exception Monitoring", "Four established shipment triggers (Milestones 5-6, final deck)",
                          ["Shipment inputs are SIMULATED", "Booking, logger and clearance data are PRIVATE / unavailable"]),
                unsafe_allow_html=True)
    st.markdown('<div class="banner sim">SIMULATED INPUTS. The shipment is hypothetical, so booking status, logger '
                'temperatures and clearance status are not available (PRIVATE). Use the controls to demonstrate each '
                'trigger. No emails, notifications, bookings or operational actions are sent or performed.</div>',
                unsafe_allow_html=True)
    exception_controls("exc_")
    exc = evaluate_exceptions(**exception_inputs("exc_"))
    exception_cards(exc)
    for x in exc:
        if x["triggered"]:
            entry = (x["id"], x["condition"])
            if not st.session_state.exc_log or st.session_state.exc_log[-1][1:] != entry:
                st.session_state.exc_log.append((datetime.now(timezone.utc).isoformat(timespec="seconds"),) + entry)
    st.markdown('<div class="sec-title">Real context signals (external observations, not our shipment)</div>', unsafe_allow_html=True)
    rows = []
    for iid in ("4.1", "4.2", "5.1", "5.2", "5.3"):
        ev, ind = S["evs"][iid], S["ind_map"][iid]
        rows.append([f"{iid} {ind.get('short') or ind.get('name', '')}", ui.Raw(ui.pill(ev["status"])), value_text(S["obs"].get(iid)),
                     ui.Raw('<span class="tags">' + "".join(ui.tag(t) for t in ev["tags"] if t) + "</span>")])
    st.markdown(ui.data_table(["Indicator", "Status", "Value", "Data"], rows), unsafe_allow_html=True)
    if S["evs"]["4.1"]["status"] in ("WARNING", "CRITICAL"):
        st.markdown('<div class="banner">The comparable SCL-MIA flight is delayed. Because Miami is also the contingency '
                    'gateway, evaluate contingency availability (next confirmed flights, other gateways or carriers, SCL '
                    'cold-storage hold) before rerouting through Miami.</div>', unsafe_allow_html=True)
    with st.expander("Simulated exception log (this session)"):
        st.dataframe([{"Time (UTC)": t, "Exception": i, "Condition": c} for t, i, c in st.session_state.exc_log] or
                     [{"Time (UTC)": "", "Exception": "None triggered", "Condition": ""}], hide_index=True)


# ============================================================ page 4: scenarios
def apply_preset(name):
    for k, v in preset_values(name).items():
        st.session_state[f"scn_{k}"] = v


def page_scenarios(S):
    st.markdown(ui.header("Scenario Analysis", "What-if analysis on the standardized project baseline",
                          ["SCENARIO values only: never mixed with live observations"]), unsafe_allow_html=True)
    st.markdown('<div class="banner sim">SCENARIO MODE. Values on this page are hypothetical inputs. They do not '
                'change the live indicators on the other pages.</div>', unsafe_allow_html=True)
    c = st.columns([3, 1, 1])
    preset = c[0].selectbox("Preset scenario", list(PRESETS))
    c[1].button("Apply preset", on_click=apply_preset, args=(preset,))
    c[2].button("Reset to baseline", on_click=apply_preset, args=("Normal project conditions",))

    exception_controls("scn_")
    st.markdown('<div class="sec-title">Cost and emissions inputs</div>', unsafe_allow_html=True)
    c = st.columns(2) + st.columns(2)
    c[0].number_input("Additional tariff (%)", 0.0, 100.0, step=0.5, key="scn_tariff_pct")
    c[1].number_input("Air freight rate ($/lb)", 0.0, 10.0, step=0.01, key="scn_freight_rate")
    c[2].number_input("Chargeable weight (lb)", 1000.0, 20000.0, step=100.0, key="scn_chargeable_lb")
    c[3].number_input("Projected transport emissions (kg CO2e)", 0.0, 100000.0, step=100.0, key="scn_emissions_kg")
    st.caption(f"Reference: chargeable weight 10,000 lb (model) or 10,600 lb (gross). Emissions 26,407 kg direct; "
               f"about {route_emissions('miami'):,.0f} kg via Miami (team estimate).")

    ss = st.session_state
    base = landed_cost()
    scn = landed_cost(tariff_pct=ss.scn_tariff_pct, freight_rate=ss.scn_freight_rate, chargeable_lb=ss.scn_chargeable_lb)
    rows = []
    for key, label in (("product", "Product (FOB)"), ("freight", "Air freight"), ("duty", "Additional duty"),
                       ("other", "Insurance, MPF, brokerage, drayage, inland freight"), ("total", "Total landed cost")):
        rows.append([label, f"{base[key]:,.2f}", f"{scn[key]:,.2f}", f"{scn[key] - base[key]:+,.2f}"])
    rows.append(["Per lb (10,000 lb net)", f"{base['per_lb']:.2f}", f"{scn['per_lb']:.2f}", f"{scn['per_lb'] - base['per_lb']:+.2f}"])
    left, right = st.columns([3, 2])
    with left:
        st.markdown('<div class="sec-title">Projected landed cost (MODELED)</div>', unsafe_allow_html=True)
        st.markdown(ui.data_table(["Component", "Baseline ($)", "Scenario ($)", "Change ($)"], rows, {1, 2, 3}),
                    unsafe_allow_html=True)
    with right:
        st.markdown('<div class="sec-title">Scenario indicator statuses</div>', unsafe_allow_html=True)
        im = S["ind_map"]
        scn_obs = {
            "3.1": {"value": ss.scn_tariff_pct, "display": f"{ss.scn_tariff_pct:g}%"},
            "4.1": {"value": None if ss.scn_cancelled else ss.scn_delay_hours, "display": "Cancelled" if ss.scn_cancelled else f"{ss.scn_delay_hours:g} h",
                    "escalation": "CRITICAL" if ss.scn_cancelled else None},
            "7.3": {"value": scn["per_lb"], "display": f"${scn['per_lb']:.2f}/lb"},
            "8.1": {"value": ss.scn_emissions_kg, "display": f"{ss.scn_emissions_kg:,.0f} kg"},
        }
        out = []
        for iid, o in scn_obs.items():
            o.update({"data_class": "SIMULATED"})
            ev = evaluate({**im[iid], "stale_basis": "none"}, o)
            out.append(f'<div class="act" style="border-left-color:{C.STATUS_COLORS[ev["status"]]}"><b>{iid} {ui.e(im[iid]["name"])}</b> '
                       f'{ui.pill(ev["status"])} {ui.tag("SIMULATED")}<br>{ui.e(o["display"])} | band: {ui.e(band_label(im[iid], ev["status"]))}</div>')
        st.markdown("".join(out), unsafe_allow_html=True)
    st.markdown('<div class="sec-title">Operational responses (simulated)</div>', unsafe_allow_html=True)
    exception_cards(evaluate_exceptions(**exception_inputs("scn_")))


# ============================================================ page 5: guide
def page_guide(S):
    st.markdown(ui.header("Operator Guide & Sources", "How to run, read and maintain the control tower", []),
                unsafe_allow_html=True)
    tabs = st.tabs(["Operator guide", "Sources", "Data connection test"])
    with tabs[0]:
        try:
            st.markdown((C.ROOT / "OPERATOR_GUIDE.md").read_text(encoding="utf-8"))
        except OSError:
            st.warning("OPERATOR_GUIDE.md not found in the repository.")
    with tabs[1]:
        rows = [{"ID": i["id"], "Indicator": i["name"], "Type": i["type"], "Data class": i["data_class"],
                 "Source": i.get("source_name", ""), "URL": i.get("source_url", ""), "Frequency": i.get("frequency", ""),
                 "Access": i.get("api_auth", "")} for i in S["reg"]["indicators"]]
        st.dataframe(rows, hide_index=True, column_config={"URL": st.column_config.LinkColumn("URL")})
        st.caption("Weather data for 5.3 by Open-Meteo.com (CC BY 4.0). " + S["reg"]["threshold_policy"])
    with tabs[2]:
        st.write("Runs every automatic connection once, bypassing the cache. Aviationstack is excluded to protect the "
                 "free monthly allowance; test it with the button in indicator 4.1.")
        if st.button("Run connection test"):
            cfg = dict(S["cfg"])
            cfg["watchlist"] = S["ind_map"]["6.1"].get("watchlist", [])
            results = []
            for ind in S["reg"]["indicators"]:
                fname = ind.get("fetcher")
                if fname not in F.FETCHERS:
                    continue
                t0 = time.time()
                try:
                    o = F.FETCHERS[fname](cfg)
                    results.append({"ID": ind["id"], "Source": ind["source_name"][:60], "Result": "OK",
                                    "Seconds": round(time.time() - t0, 1), "Detail": o["display"][:120]})
                except Exception as ex:
                    results.append({"ID": ind["id"], "Source": ind["source_name"][:60], "Result": "FAIL",
                                    "Seconds": round(time.time() - t0, 1), "Detail": str(ex)[:160]})
            st.dataframe(results, hide_index=True)
        st.caption("Keys configured: " + (", ".join(k for k in S["cfg"] if k != "contact_email") or "none"))


# ============================================================ main
def main():
    init_state()
    with st.spinner("Loading control tower data..."):
        S = build_state()
    sidebar(S)
    page = st.session_state.page
    {"Executive Control Tower": page_executive, "Indicator Register": page_register,
     "Exception Monitoring": page_exceptions, "Scenario Analysis": page_scenarios,
     "Operator Guide & Sources": page_guide}[page](S)


main()
