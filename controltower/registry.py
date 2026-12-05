"""Loading and validating indicators.json and manual_values.json."""
import json
from pathlib import Path

from . import config

VALID_OPS = {"<", "<=", ">", ">=", "==", "abs>", "abs>="}
VALID_TYPES = {"Leading", "Lagging"}
VALID_CLASSES = {"LIVE", "MANUAL", "MODELED", "SIMULATED", "PRIVATE"}


def load_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_indicators(path: Path = config.INDICATORS_PATH):
    data = load_json(path)
    validate_indicators(data)
    return data


def load_manual_values(path: Path = config.MANUAL_VALUES_PATH):
    data = load_json(path)
    data.setdefault("manual_observations", {})
    data.setdefault("historical_fallbacks", {})
    data.setdefault("reference_flight", {})
    return data


def validate_indicators(data):
    """Raise ValueError if the registry is malformed. Kept strict so a bad edit fails loudly."""
    cats = {c["id"] for c in data["categories"]}
    inds = data["indicators"]
    ids = [i["id"] for i in inds]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate indicator ids")
    required = ["id", "category", "name", "definition", "type", "data_class", "source_name",
                "frequency", "owner", "thresholds", "responses", "notify"]
    for ind in inds:
        for k in required:
            if k not in ind:
                raise ValueError(f"Indicator {ind.get('id')} missing '{k}'")
        if ind["category"] not in cats:
            raise ValueError(f"Indicator {ind['id']} has unknown category")
        if ind["type"] not in VALID_TYPES:
            raise ValueError(f"Indicator {ind['id']} has invalid type")
        if ind["data_class"] not in VALID_CLASSES:
            raise ValueError(f"Indicator {ind['id']} has invalid data_class")
        t = ind["thresholds"]
        if t.get("rule") is None:
            for key in ("critical_if", "warning_if"):
                for cond in t.get(key, []):
                    if cond["op"] not in VALID_OPS:
                        raise ValueError(f"Indicator {ind['id']} bad op {cond['op']}")
        for lvl in ("normal", "warning", "critical"):
            if lvl not in ind["responses"] or lvl not in ind["notify"]:
                raise ValueError(f"Indicator {ind['id']} missing {lvl} response/notify")
    return True


def by_id(data):
    return {i["id"]: i for i in data["indicators"]}


def by_category(data):
    out = {c["id"]: [] for c in data["categories"]}
    for i in data["indicators"]:
        out[i["category"]].append(i)
    return out
