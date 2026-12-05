"""Threshold logic tests: boundaries for all 24 indicators, exclusivity/exhaustiveness,
missing-data handling, escalation, staleness and category roll-up."""
import random
from datetime import datetime, timedelta, timezone

import pytest

from controltower import registry
from controltower.risk import evaluate, numeric_status, rollup, scel_status

REG = registry.load_indicators()
IND = registry.by_id(REG)
NOW = datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc)


def st(iid, value):
    return numeric_status(IND[iid]["thresholds"], value)


def test_registry_shape():
    assert len(REG["indicators"]) == 24
    assert len(REG["categories"]) == 8
    cats = registry.by_category(REG)
    assert all(len(v) == 3 for v in cats.values())
    leading = sum(1 for i in REG["indicators"] if i["type"] == "Leading")
    assert leading == 19 and leading / 24 >= 0.5
    assert IND["8.1"]["type"] == "Leading"
    lagging = {i['id'] for i in REG['indicators'] if i['type'] == 'Lagging'}
    assert lagging == {'1.1', '2.3', '3.3', '6.2', '6.3'}


# (indicator, value, expected) boundary table taken from the approved framework
BOUNDARIES = [
    ("1.1", 60.0, "NORMAL"), ("1.1", 59.99, "WARNING"), ("1.1", 45.0, "WARNING"), ("1.1", 44.99, "CRITICAL"),
    ("1.2", 2, "NORMAL"), ("1.2", 3, "WARNING"), ("1.2", 4, "CRITICAL"),
    ("1.3", 0, "NORMAL"), ("1.3", 1, "WARNING"), ("1.3", 3, "CRITICAL"),
    ("2.1", 0, "NORMAL"), ("2.1", 1, "WARNING"), ("2.1", 2, "CRITICAL"),
    ("2.2", 0, "NORMAL"), ("2.2", 1, "WARNING"), ("2.2", 5, "WARNING"),
    ("2.3", 1.49, "NORMAL"), ("2.3", 1.5, "WARNING"), ("2.3", 2.5, "WARNING"), ("2.3", 2.51, "CRITICAL"),
    ("3.1", 12.5, "NORMAL"), ("3.1", 0.0, "NORMAL"), ("3.1", 12.6, "WARNING"), ("3.1", 22.4, "WARNING"), ("3.1", 22.5, "CRITICAL"),
    ("3.2", 0, "NORMAL"), ("3.2", 1, "WARNING"),
    ("3.3", -10.0, "NORMAL"), ("3.3", 5.0, "NORMAL"), ("3.3", -10.01, "WARNING"), ("3.3", -25.0, "WARNING"), ("3.3", -25.01, "CRITICAL"),
    ("4.1", 2.99, "NORMAL"), ("4.1", 3.0, "WARNING"), ("4.1", 12.0, "WARNING"), ("4.1", 12.01, "CRITICAL"),
    ("4.2", 0, "NORMAL"), ("4.2", 1, "WARNING"), ("4.2", 2, "CRITICAL"),
    ("4.3", 44.9, "NORMAL"), ("4.3", 45.0, "WARNING"), ("4.3", 50.0, "WARNING"), ("4.3", 50.1, "CRITICAL"),
    ("5.2", 1, "NORMAL"), ("5.2", 2, "WARNING"), ("5.2", 3, "CRITICAL"), ("5.2", 4, "CRITICAL"),
    ("5.3", 19.9, "NORMAL"), ("5.3", 20.0, "WARNING"), ("5.3", 50.0, "WARNING"), ("5.3", 50.1, "CRITICAL"),
    ("6.1", 0, "NORMAL"), ("6.1", 2, "WARNING"), ("6.1", 3, "CRITICAL"),
    ("6.2", 0, "NORMAL"), ("6.2", 1, "WARNING"),
    ("6.3", 14.9, "NORMAL"), ("6.3", 15.0, "WARNING"), ("6.3", 25.2, "WARNING"), ("6.3", 30.0, "CRITICAL"),
    ("7.1", 2.99, "NORMAL"), ("7.1", -2.99, "NORMAL"), ("7.1", 3.0, "WARNING"), ("7.1", -5.41, "WARNING"),
    ("7.1", 7.0, "WARNING"), ("7.1", 7.01, "CRITICAL"), ("7.1", -7.5, "CRITICAL"),
    ("7.2", -19.6, "NORMAL"), ("7.2", 4.99, "NORMAL"), ("7.2", 5.0, "WARNING"), ("7.2", 15.0, "WARNING"), ("7.2", 15.01, "CRITICAL"),
    ("7.3", 7.0662, "NORMAL"), ("7.3", 7.42, "NORMAL"), ("7.3", 7.4362, "WARNING"), ("7.3", 7.5162, "WARNING"),
    ("7.3", 7.77, "WARNING"), ("7.3", 7.78, "CRITICAL"),
    ("8.1", 26407, "NORMAL"), ("8.1", 27727, "NORMAL"), ("8.1", 27728, "WARNING"), ("8.1", 30555, "WARNING"),
    ("8.1", 31688, "WARNING"), ("8.1", 31689, "CRITICAL"),
    ("8.2", 0, "NORMAL"), ("8.2", 1, "WARNING"), ("8.2", 2, "CRITICAL"),
    ("8.3", 75.0, "NORMAL"), ("8.3", 74.9, "WARNING"), ("8.3", 50.0, "WARNING"), ("8.3", 49.9, "CRITICAL"),
]


@pytest.mark.parametrize("iid,value,expected", BOUNDARIES)
def test_boundaries(iid, value, expected):
    assert st(iid, value) == expected


def test_every_indicator_has_boundary_coverage():
    covered = {b[0] for b in BOUNDARIES} | {"5.1"}
    assert covered == set(IND)


def test_scel_rule():
    assert scel_status({"visibility_m": 10000, "ceiling_ft": None, "thunderstorm": False}) == "NORMAL"
    assert scel_status({"visibility_m": 5000, "ceiling_ft": 1000, "thunderstorm": False}) == "NORMAL"
    assert scel_status({"visibility_m": 4999, "ceiling_ft": 3000, "thunderstorm": False}) == "WARNING"
    assert scel_status({"visibility_m": 9000, "ceiling_ft": 999, "thunderstorm": False}) == "WARNING"
    assert scel_status({"visibility_m": 1599, "ceiling_ft": 3000, "thunderstorm": False}) == "CRITICAL"
    assert scel_status({"visibility_m": 9000, "ceiling_ft": 499, "thunderstorm": False}) == "CRITICAL"
    assert scel_status({"visibility_m": 9000, "ceiling_ft": 499, "thunderstorm": True}) == "CRITICAL"
    # critical overrides warning when both conditions hold
    assert scel_status({"visibility_m": 3000, "ceiling_ft": 400, "thunderstorm": False}) == "CRITICAL"
    assert scel_status({"visibility_m": None, "ceiling_ft": None, "thunderstorm": False}) is None


def test_exclusive_and_exhaustive_random():
    rng = random.Random(42)
    for ind in REG["indicators"]:
        if ind["thresholds"].get("rule"):
            continue
        for _ in range(400):
            v = rng.uniform(-100, 40000) if rng.random() < 0.5 else rng.uniform(-30, 100)
            s = numeric_status(ind["thresholds"], v)
            assert s in ("NORMAL", "WARNING", "CRITICAL")


def obs(value, **kw):
    d = {"value": value, "observed": "2026-12-06", "retrieved": "2026-12-07T14:00:00+00:00",
         "checked": "2026-12-06", "data_class": "LIVE"}
    d.update(kw)
    return d


def test_missing_is_unavailable_not_normal():
    for iid in IND:
        e = evaluate(IND[iid], None, NOW)
        assert e["status"] == "UNAVAILABLE"
        e = evaluate(IND[iid], obs(None), NOW)
        assert e["status"] == "UNAVAILABLE"


def test_escalation_raises_never_lowers():
    e = evaluate(IND["2.1"], obs(0, escalation="CRITICAL", escalation_reason="Import alert"), NOW)
    assert e["status"] == "CRITICAL"
    e = evaluate(IND["2.1"], obs(2, escalation="WARNING"), NOW)
    assert e["status"] == "CRITICAL"
    e = evaluate(IND["2.2"], obs(None, escalation="CRITICAL", escalation_reason="gravisima"), NOW)
    assert e["status"] == "CRITICAL"


def test_partial_normal_becomes_unavailable_but_warning_survives():
    assert evaluate(IND["6.2"], obs(0, partial=True), NOW)["status"] == "UNAVAILABLE"
    assert evaluate(IND["6.2"], obs(1, partial=True), NOW)["status"] == "WARNING"


def test_staleness_and_expiry():
    ind = IND["4.2"]  # stale after 1 h, expires after 6 h (retrieved basis)
    fresh = evaluate(ind, obs(0, retrieved=(NOW - timedelta(minutes=10)).isoformat()), NOW)
    assert fresh["status"] == "NORMAL" and not fresh["stale"]
    stale = evaluate(ind, obs(0, retrieved=(NOW - timedelta(hours=3)).isoformat()), NOW)
    assert stale["status"] == "NORMAL" and stale["stale"] and "STALE" in stale["tags"]
    expired = evaluate(ind, obs(2, retrieved=(NOW - timedelta(hours=7)).isoformat()), NOW)
    assert expired["status"] == "UNAVAILABLE" and expired["expired"]


def test_fallback_historical_flight_cannot_set_status():
    # looked up today, but the flight happened Aug 2: must age from the observation date
    e = evaluate(IND["4.1"], obs(14.32, retrieved=NOW.isoformat(), observed="2026-08-02", data_class="MANUAL",
                                 source_kind="fallback"), NOW)
    assert e["status"] == "UNAVAILABLE" and e["expired"]


def test_fallback_policy_rate_uses_checked_date():
    e = evaluate(IND["3.1"], obs(12.5, observed="2026-07-24", checked="2026-12-06", source_kind="fallback",
                                 data_class="MANUAL"), NOW)
    assert e["status"] == "NORMAL"
    e = evaluate(IND["3.1"], obs(12.5, observed="2026-07-24", checked="2026-10-01", source_kind="fallback",
                                 data_class="MANUAL"), NOW)
    assert e["status"] == "UNAVAILABLE"


def test_manual_stale_uses_checked_date():
    ind = IND["2.1"]
    e = evaluate(ind, obs(0, checked="2026-09-23", observed="2026-09-23", data_class="MANUAL"), NOW)
    assert e["stale"] and e["status"] == "NORMAL"


def test_rollup_ignores_unavailable_but_flags_it():
    evs = [{"status": "NORMAL", "stale": False, "expired": False},
           {"status": "UNAVAILABLE", "stale": False, "expired": False},
           {"status": "WARNING", "stale": True, "expired": False}]
    r = rollup(evs)
    assert r["status"] == "WARNING" and r["n_unavailable"] == 1 and r["n_stale"] == 1 and not r["complete"]
    r = rollup([{"status": "UNAVAILABLE", "stale": False, "expired": False}] * 3)
    assert r["status"] == "UNAVAILABLE"


def test_thresholds_text_present_and_proposed():
    for ind in REG["indicators"]:
        t = ind["thresholds"]
        for k in ("normal_text", "warning_text", "critical_text"):
            assert t[k].strip()
        assert t["basis"] == "PROPOSED"
    assert IND["4.1"]["thresholds"].get("established") == "critical"


def test_frequency_split_and_rubric_fields():
    for ind in REG["indicators"]:
        assert ind["publication_frequency"] and ind["retrieval_frequency"] and ind["short"]
        assert ind["owner"] and ind["source_name"] and ind["type_justification"]
        for lvl in ("normal", "warning", "critical"):
            assert ind["responses"][lvl] and ind["notify"][lvl]["recipients"] and ind["notify"][lvl]["deadline"]
        if ind["data_class"] != "MODELED":
            assert ind["source_url"].startswith("https://")


def test_tariff_wording_does_not_claim_liability():
    d = IND["3.1"]["definition"]
    assert "Section 301 of the Trade Act of 1974" in d and "does not establish" in d
    assert "illustrative" in IND["6.1"]["name"].lower()
