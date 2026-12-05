"""Decides which observation each indicator shows, in strict order of authority:

LIVE indicators:   fresh live value -> last value genuinely retrieved in this deployment
                   (marked STALE when old) -> dated historical observation recorded during
                   framework research (shown as MANUAL with its original date) -> UNAVAILABLE.
MANUAL indicators: session edit (if the operator entered one) -> manual_values.json.
MODELED:           calculated from project assumptions plus live inputs where noted.
"""
from __future__ import annotations

import copy

from .config import BASELINE
from .scenario import landed_cost, route_emissions


def resolve(ind: dict, manual_values: dict, live_obs: dict | None = None, live_error: str | None = None,
            store=None, overrides: dict | None = None, model_ctx: dict | None = None) -> dict | None:
    iid = ind["id"]
    cls = ind["data_class"]
    overrides = overrides or {}

    if cls == "MANUAL":
        if iid in overrides:
            o = copy.deepcopy(overrides[iid])
            o.update({"data_class": "MANUAL", "source_kind": "session"})
            return o
        base = manual_values.get("manual_observations", {}).get(iid)
        if not base:
            return None
        o = copy.deepcopy(base)
        o.update({"data_class": "MANUAL", "source_kind": "manual"})
        return o

    if cls == "MODELED":
        return modeled(iid, model_ctx or {})

    # LIVE
    if live_obs and live_obs.get("value") is not None or (live_obs and live_obs.get("escalation")):
        if store is not None:
            store.put(iid, live_obs)
        return live_obs
    if store is not None:
        lg = store.get(iid)
        if lg:
            o = copy.deepcopy(lg)
            o.update({"source_kind": "last_good", "fetch_error": live_error or "Live refresh not run"})
            return o
    fb = manual_values.get("historical_fallbacks", {}).get(iid)
    if fb:
        o = copy.deepcopy(fb)
        o.update({"data_class": "MANUAL", "source_kind": "fallback",
                  "fetch_error": live_error or "Live refresh not run"})
        return o
    return {"value": None, "display": "Unavailable", "observed": None, "retrieved": None,
            "data_class": "LIVE", "source_kind": "none", "error": live_error or "No live value retrieved yet",
            "fetch_error": live_error}


def modeled(iid: str, ctx: dict) -> dict:
    if iid == "7.3":
        rate = ctx.get("tariff_pct")
        rate_src = ctx.get("tariff_source", "model")
        if rate is None:
            rate, rate_src = BASELINE["tariff_pct"], "model (12.5% assumption; live policy rate unavailable)"
        lc = landed_cost(tariff_pct=rate, freight_rate=ctx.get("freight_rate", BASELINE["air_freight_rate_usd_per_lb"]),
                         chargeable_lb=ctx.get("chargeable_lb", BASELINE["chargeable_weight_lb"]))
        return {"value": round(lc["per_lb"], 4),
                "display": f"${lc['per_lb']:.2f}/lb (${lc['total']:,.2f}); duty {rate:g}% from {rate_src}",
                "observed": None, "retrieved": None, "data_class": "MODELED", "source_kind": "modeled",
                "details": lc, "note": "Modeled estimate, not a quotation or an actual invoice."}
    if iid == "8.1":
        route = ctx.get("route", "direct")
        kg = float(BASELINE["emissions_kg"]) if route == "direct" else round(route_emissions("miami"))
        return {"value": kg, "display": f"{kg:,.0f} kg CO2e ({'proposed direct SCL-PHL' if route == 'direct' else 'Miami contingency'} route)",
                "observed": None, "retrieved": None, "data_class": "MODELED", "source_kind": "modeled",
                "details": {"route": route}, "note": "Modeled estimate (Milestone 7 factors), not measured emissions."}
    return None
