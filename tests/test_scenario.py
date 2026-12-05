"""Landed cost, emissions and exception-trigger tests (values from Milestone 3 and 7)."""
import pytest

from controltower.scenario import (PRESETS, evaluate_exceptions, landed_cost, other_costs, preset_values,
                                   route_emissions)


def test_baseline_landed_cost_matches_milestone_3():
    lc = landed_cost()
    assert other_costs() == pytest.approx(1536.88)
    assert lc["duty"] == pytest.approx(5625.00)
    assert lc["total"] == pytest.approx(70661.88)
    assert round(lc["per_lb"], 2) == 7.07


def test_sensitivity_cases_match_milestone_3():
    assert landed_cost(tariff_pct=22.5)["total"] == pytest.approx(75161.88)
    assert landed_cost(freight_rate=2.22)["total"] == pytest.approx(74361.88)
    assert round(landed_cost(tariff_pct=22.5)["per_lb"], 2) == 7.52
    assert round(landed_cost(freight_rate=2.22)["per_lb"], 2) == 7.44


def test_gross_weight_billing():
    lc = landed_cost(chargeable_lb=10600)
    assert lc["freight"] == pytest.approx(19610.00)
    assert round(lc["per_lb"], 2) == 7.18


def test_route_emissions():
    assert route_emissions("direct") == pytest.approx(26407, abs=2)
    assert route_emissions("miami") == pytest.approx(30555, abs=2)


def states(**kw):
    return {e["id"]: e["state"] for e in evaluate_exceptions(**kw)}


def test_baseline_no_exceptions():
    assert set(states().values()) == {"CLEAR"}


def test_e1_boundary():
    assert states(delay_hours=12.0)["E1"] == "WATCH"
    assert states(delay_hours=12.01)["E1"] == "TRIGGERED"
    assert states(cancelled=True)["E1"] == "TRIGGERED"
    assert states(delay_hours=2.9)["E1"] == "CLEAR"


def test_e1_miami_gateway_does_not_auto_reroute_via_miami():
    e1 = [e for e in evaluate_exceptions(delay_hours=14, disruption_point="MIA gateway") if e["id"] == "E1"][0]
    assert "do not reroute automatically" in e1["action"]


def test_e2_boundary():
    assert states(capacity_confirmed=False, hours_to_departure=24)["E2"] == "TRIGGERED"
    assert states(capacity_confirmed=False, hours_to_departure=24.5)["E2"] == "WATCH"
    assert states(capacity_confirmed=True, hours_to_departure=2)["E2"] == "CLEAR"


def test_e3_boundary():
    assert states(temp_c=2.0, minutes_outside=60)["E3"] == "CLEAR"
    assert states(temp_c=2.1, minutes_outside=29)["E3"] == "WATCH"
    assert states(temp_c=2.1, minutes_outside=30)["E3"] == "TRIGGERED"
    assert states(temp_c=-0.5, minutes_outside=45)["E3"] == "TRIGGERED"


def test_e4():
    assert states(regulatory_hold=True, hold_agency="CBP")["E4"] == "TRIGGERED"


def test_presets():
    assert set(PRESETS) == {"Normal project conditions", "Flight delay exceeding 12 hours", "Cold-chain excursion",
                            "Tariff increase of 10 percentage points", "Air freight increase of 20%", "Regulatory detention"}
    assert preset_values("Air freight increase of 20%")["freight_rate"] == 2.22
    p = preset_values("Flight delay exceeding 12 hours")
    assert {e["id"]: e["state"] for e in evaluate_exceptions(**{k: p[k] for k in (
        "delay_hours", "cancelled", "disruption_point")})}["E1"] == "TRIGGERED"


def _exc(eid, **kw):
    return [e for e in evaluate_exceptions(**kw) if e["id"] == eid][0]


def test_requested_case_e1_14h_contingency_response():
    e1 = _exc("E1", delay_hours=14)
    assert e1["state"] == "TRIGGERED" and "Evaluate contingency routing" in e1["action"]
    assert e1["owner"] == "U.S. freight forwarder operations lead" and "Customs broker" in e1["recipients"]


def test_requested_case_e3_4c_35min_hold_and_qa():
    e3 = _exc("E3", temp_c=4.0, minutes_outside=35)
    assert e3["state"] == "TRIGGERED" and "Refrigerated hold" in e3["action"] and "QA review" in e3["action"]
    assert "QA lead" in e3["owner"]


def test_requested_case_tariff_22_5():
    assert landed_cost(tariff_pct=22.5)["total"] == pytest.approx(75161.88)
