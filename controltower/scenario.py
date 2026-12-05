"""Landed cost, emissions and exception (E1-E4) logic. Pure functions, used by both the
live dashboard (modeled indicators 7.3 / 8.1) and the scenario page."""
from __future__ import annotations

from .config import BASELINE, EMISSION_FACTORS

OTHER_COST_KEYS = ["insurance_usd", "mpf_usd", "hmf_usd", "brokerage_usd", "drayage_usd", "inland_usd"]


def other_costs(b: dict = BASELINE) -> float:
    return round(sum(b[k] for k in OTHER_COST_KEYS), 2)


def landed_cost(tariff_pct: float = BASELINE["tariff_pct"],
                freight_rate: float = BASELINE["air_freight_rate_usd_per_lb"],
                chargeable_lb: float = BASELINE["chargeable_weight_lb"],
                product_value: float = BASELINE["product_value_usd"],
                net_lb: float = BASELINE["net_weight_lb"]) -> dict:
    """Milestone 3 model. Duty is assessed on product (customs) value, not on freight or insurance."""
    freight = round(freight_rate * chargeable_lb, 2)
    duty = round(product_value * tariff_pct / 100.0, 2)
    other = other_costs()
    total = round(product_value + freight + duty + other, 2)
    return {
        "product": product_value, "freight": freight, "duty": duty, "other": other,
        "total": total, "per_lb": total / net_lb,
        "tariff_pct": tariff_pct, "freight_rate": freight_rate, "chargeable_lb": chargeable_lb,
    }


def route_emissions(route: str = "direct") -> float:
    """Milestone 7 method: air km x gross tonnes x factor + trucking legs."""
    f = EMISSION_FACTORS
    km = f["air_km_miami"] if route == "miami" else f["air_km_direct"]
    air = km * f["gross_tonnes"] * f["air_g_per_tkm"] / 1000.0
    return air + f["truck_kg_total"]


# ---------------------------------------------------------------- exceptions
EXCEPTION_DEFS = {
    "E1": {
        "title": "Flight cancelled or expected delay > 12 hours",
        "owner": "U.S. freight forwarder operations lead",
        "action": "Evaluate contingency routing via Miami: compare the next confirmed flight with refrigerated trucking; confirm broker release or in-bond movement and insurance before any change.",
        "recipients": "Customs broker; BlueTide receiving; BlueTide QA",
        "deadline": "Notify within 1 hour; routing decision within 4 hours (proposed timeframes)",
    },
    "E2": {
        "title": "Carrier capacity unconfirmed 24 hours before departure",
        "owner": "U.S. freight forwarder operations lead",
        "action": "Contact the backup carrier (American Airlines Cargo); verify capacity and a 0–2 °C handling plan (its standard cold rooms run +2 to +8 °C).",
        "recipients": "Procurement lead; BlueTide receiving",
        "deadline": "At T-24 h; backup decision by T-12 h (proposed timeframe)",
    },
    "E3": {
        "title": "Product temperature outside 0–2 °C for 30 minutes",
        "owner": "BlueTide seafood QA lead (handler in custody starts the hold)",
        "action": "Refrigerated hold; preserve logger files, product readings and lot IDs; QA review decides release or rejection. Returning to target temperature is not by itself grounds for release.",
        "recipients": "BlueTide QA lead; cargo insurer",
        "deadline": "Immediately; QA decision before any onward movement (proposed timeframe)",
    },
    "E4": {
        "title": "Regulatory clearance issue",
        "owner": "Customs broker with BlueTide QA",
        "action": "Maintain refrigerated hold until cleared; do not release into U.S. commerce while a CBP or FDA hold is active.",
        "recipients": "Trade compliance lead; BlueTide QA",
        "deadline": "Within 2 hours (proposed timeframe)",
    },
}


def evaluate_exceptions(delay_hours: float = 0.0, cancelled: bool = False, disruption_point: str = "SCL departure",
                        capacity_confirmed: bool = True, hours_to_departure: float = 48.0,
                        temp_c: float = 1.0, minutes_outside: float = 0.0,
                        regulatory_hold: bool = False, hold_agency: str = "") -> list[dict]:
    out = []

    # E1
    e1 = cancelled or delay_hours > 12
    e1_watch = (not e1) and delay_hours >= 3
    action = EXCEPTION_DEFS["E1"]["action"]
    if e1 and disruption_point == "MIA gateway":
        action = ("The disruption is at the Miami contingency gateway itself, so do not reroute automatically through "
                  "the same gateway. Evaluate contingency availability first: the next confirmed departure, other "
                  "confirmed gateways or carriers, and holding cargo in verified cold storage. Confirm broker and "
                  "insurance before any change.")
    out.append(_exc("E1", e1, e1_watch,
                    f"Cancelled: {'yes' if cancelled else 'no'}; expected delay {delay_hours:.1f} h at {disruption_point} (trigger: > 12 h)",
                    action_override=action))

    # E2
    e2 = (not capacity_confirmed) and hours_to_departure <= 24
    e2_watch = (not capacity_confirmed) and 24 < hours_to_departure <= 48
    out.append(_exc("E2", e2, e2_watch,
                    f"Capacity confirmed: {'yes' if capacity_confirmed else 'no'}; {hours_to_departure:.0f} h to departure (trigger: unconfirmed at <= 24 h)"))

    # E3
    outside = temp_c < BASE_TMIN or temp_c > BASE_TMAX
    e3 = outside and minutes_outside >= 30
    e3_watch = outside and minutes_outside < 30
    out.append(_exc("E3", e3, e3_watch,
                    f"Product temperature {temp_c:.1f} °C; {minutes_outside:.0f} min outside 0–2 °C (trigger: >= 30 min). Internal escalation point, not a food-safety limit."))

    # E4
    out.append(_exc("E4", bool(regulatory_hold), False,
                    f"Regulatory hold: {'yes - ' + hold_agency if regulatory_hold else 'no'}"))
    return out


BASE_TMIN = BASELINE["temp_min_c"]
BASE_TMAX = BASELINE["temp_max_c"]


def _exc(eid, triggered, watch, condition, action_override=None):
    d = dict(EXCEPTION_DEFS[eid])
    if action_override:
        d["action"] = action_override
    d.update({"id": eid, "triggered": bool(triggered), "watch": bool(watch), "condition": condition,
              "state": "TRIGGERED" if triggered else ("WATCH" if watch else "CLEAR")})
    return d


# ---------------------------------------------------------------- presets
BASELINE_SCENARIO = {
    "delay_hours": 0.0, "cancelled": False, "disruption_point": "SCL departure",
    "capacity_confirmed": True, "hours_to_departure": 48.0,
    "temp_c": 1.0, "minutes_outside": 0.0,
    "regulatory_hold": False, "hold_agency": "FDA",
    "tariff_pct": BASELINE["tariff_pct"],
    "freight_rate": BASELINE["air_freight_rate_usd_per_lb"],
    "chargeable_lb": float(BASELINE["chargeable_weight_lb"]),
    "emissions_kg": float(BASELINE["emissions_kg"]),
}

PRESETS = {
    "Normal project conditions": {},
    "Flight delay exceeding 12 hours": {"delay_hours": 14.0, "disruption_point": "SCL departure"},
    "Cold-chain excursion": {"temp_c": 4.0, "minutes_outside": 45.0},
    "Tariff increase of 10 percentage points": {"tariff_pct": 22.5},
    "Air freight increase of 20%": {"freight_rate": round(BASELINE["air_freight_rate_usd_per_lb"] * 1.2, 2)},
    "Regulatory detention": {"regulatory_hold": True, "hold_agency": "FDA"},
}


def preset_values(name: str) -> dict:
    vals = dict(BASELINE_SCENARIO)
    vals.update(PRESETS[name])
    return vals
