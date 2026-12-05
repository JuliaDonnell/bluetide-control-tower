"""Threshold evaluation, staleness and category roll-up.

Rules:
* Status is one of NORMAL, WARNING, CRITICAL, UNAVAILABLE.
* Critical conditions are checked first and override Warning; anything not Critical or
  Warning is Normal. This makes the three bands mutually exclusive and exhaustive.
* Missing data is UNAVAILABLE (gray), never NORMAL.
* Owner escalations (e.g., an import-alert listing) can raise, never lower, a status.
* An incomplete observation (some sub-sources failed) that would read NORMAL becomes
  UNAVAILABLE, because a failed source cannot prove the absence of risk.
* A value older than the indicator's expiry window no longer supports a status.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

LEVELS = ["NORMAL", "WARNING", "CRITICAL"]
RANK = {"NORMAL": 0, "WARNING": 1, "CRITICAL": 2}


# ---------------------------------------------------------------- time helpers
def parse_ts(value):
    """Parse 'YYYY', 'YYYY-MM-DD' or ISO datetime (Z or offset) into an aware UTC datetime."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    s = str(value).strip()
    try:
        if len(s) == 4 and s.isdigit():
            return datetime(int(s), 12, 31, tzinfo=timezone.utc)
        if len(s) == 10:
            return datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        s = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def utcnow():
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- comparisons
def _is_number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and not math.isnan(x)


def compare(op: str, x: float, threshold: float) -> bool:
    if op == "<":
        return x < threshold
    if op == "<=":
        return x <= threshold
    if op == ">":
        return x > threshold
    if op == ">=":
        return x >= threshold
    if op == "==":
        return x == threshold
    if op == "abs>":
        return abs(x) > threshold
    if op == "abs>=":
        return abs(x) >= threshold
    raise ValueError(f"Unknown operator {op}")


def numeric_status(thresholds: dict, value):
    """Return NORMAL/WARNING/CRITICAL for a numeric value, or None if value is missing."""
    if value is None:
        return None
    rule = thresholds.get("rule")
    if rule == "scel":
        return scel_status(value)
    if not _is_number(value):
        return None
    if any(compare(c["op"], value, c["value"]) for c in thresholds.get("critical_if", [])):
        return "CRITICAL"
    if any(compare(c["op"], value, c["value"]) for c in thresholds.get("warning_if", [])):
        return "WARNING"
    return "NORMAL"


def scel_status(v):
    """Indicator 5.1: worst of visibility, ceiling and thunderstorm sub-checks."""
    if not isinstance(v, dict):
        return None
    vis = v.get("visibility_m")
    ceil = v.get("ceiling_ft")
    ts = bool(v.get("thunderstorm"))
    if vis is None and ceil is None and not ts:
        return None
    if ts or (vis is not None and vis < 1600) or (ceil is not None and ceil < 500):
        return "CRITICAL"
    if (vis is not None and vis < 5000) or (ceil is not None and ceil < 1000):
        return "WARNING"
    if vis is None:          # ceiling fine but visibility unknown: cannot confirm Normal
        return None
    return "NORMAL"


def max_status(*statuses):
    ranked = [s for s in statuses if s in RANK]
    if not ranked:
        return None
    return max(ranked, key=lambda s: RANK[s])


# ---------------------------------------------------------------- evaluation
def evaluate(ind: dict, obs: dict | None, now: datetime | None = None) -> dict:
    """Evaluate one indicator observation. Returns a dict describing status and data quality."""
    now = now or utcnow()
    result = {
        "status": "UNAVAILABLE", "numeric_status": None, "reason": "", "stale": False,
        "expired": False, "age_hours": None, "basis_time": None, "tags": [],
        "data_class": (obs or {}).get("data_class") or ind.get("data_class"),
    }
    if not obs or (obs.get("value") is None and not obs.get("escalation")):
        result["reason"] = (obs or {}).get("error") or "No valid observation available."
        result["tags"] = [result["data_class"], "UNAVAILABLE"] if result["data_class"] else ["UNAVAILABLE"]
        result["data_class"] = result["data_class"]
        return result

    # --- staleness
    basis = ind.get("stale_basis", "retrieved")
    basis_value = None
    if basis == "observed":
        basis_value = obs.get("observed")
    elif basis == "checked":
        basis_value = obs.get("checked") or obs.get("observed")
    elif basis == "retrieved":
        if obs.get("source_kind") == "fallback":
            # A dated historical record ages from when the fact was observed (or last re-confirmed),
            # not from when someone looked it up.
            basis_value = obs.get("checked") or obs.get("observed")
        else:
            basis_value = obs.get("retrieved") or obs.get("observed")
    basis_time = parse_ts(basis_value) if basis != "none" else None
    if basis != "none":
        if basis_time is None:
            result["stale"] = True
        else:
            age_h = (now - basis_time).total_seconds() / 3600.0
            result["age_hours"] = age_h
            result["basis_time"] = basis_time.isoformat()
            if ind.get("stale_hours") is not None and age_h > ind["stale_hours"]:
                result["stale"] = True
            if ind.get("expire_hours") is not None and age_h > ind["expire_hours"]:
                result["expired"] = True

    # --- status
    ns = numeric_status(ind["thresholds"], obs.get("value"))
    result["numeric_status"] = ns
    esc = obs.get("escalation")
    esc = esc.upper() if isinstance(esc, str) and esc.upper() in RANK else None
    status = max_status(ns, esc)
    reasons = []
    if esc and (ns is None or RANK[esc] > RANK.get(ns, -1)):
        reasons.append(f"Owner escalation to {esc}: {obs.get('escalation_reason') or 'reason not given'}")

    if result["expired"]:
        status = None
        reasons.append("Last value is older than this indicator's validity window, so it cannot set a status; shown for reference only.")
    elif obs.get("partial") and status == "NORMAL":
        status = None
        reasons.append("Incomplete: at least one underlying source failed, so absence of risk cannot be confirmed.")
    elif status is None:
        reasons.append("Value could not be evaluated against thresholds.")

    result["status"] = status or "UNAVAILABLE"
    result["reason"] = " ".join(reasons)
    tags = [result["data_class"]] if result["data_class"] else []
    if result["stale"] and not result["expired"]:
        tags.append("STALE")
    if result["status"] == "UNAVAILABLE":
        tags.append("UNAVAILABLE")
    result["tags"] = tags
    return result


def rollup(evaluations: list[dict]) -> dict:
    """Category roll-up: highest confirmed status plus data-quality flags."""
    confirmed = [e["status"] for e in evaluations if e["status"] in RANK]
    top = max_status(*confirmed) or "UNAVAILABLE"
    n_unavail = sum(1 for e in evaluations if e["status"] == "UNAVAILABLE")
    n_stale = sum(1 for e in evaluations if e["stale"] and not e["expired"])
    return {
        "status": top,
        "n_unavailable": n_unavail,
        "n_stale": n_stale,
        "complete": n_unavail == 0,
        "counts": {lvl: confirmed.count(lvl) for lvl in LEVELS},
    }


def band_label(ind: dict, status: str) -> str:
    t = ind["thresholds"]
    return {"NORMAL": t.get("normal_text", ""), "WARNING": t.get("warning_text", ""),
            "CRITICAL": t.get("critical_text", "")}.get(status, "")
