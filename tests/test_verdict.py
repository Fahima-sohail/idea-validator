from __future__ import annotations

from copy import deepcopy

import pytest

from services.verdict.core import DIMENSIONS, evaluate, sensitivity, what_would_make_go


WEIGHTS = {
    "demand_pain": 15, "competition": 15, "differentiation": 15,
    "feasibility": 25, "risk": 10, "learning": 20,
}
CONFIG = {
    "weights_by_goal": {"portfolio": WEIGHTS},
    "T_go": 70,
    "T_no": 50,
    "floor": 1.5,
}
PROFILE = {
    "user_id": "student-1", "skills": ["python"], "hours_per_week": 10,
    "weeks_available": 10, "team_size": 1, "compute": "laptop",
    "goal": "portfolio", "interests": [],
}
GATE_INPUTS = {
    "n_sources": 3, "n_platforms": 2, "estimated_hours": 40,
    "legal_safety_blocker": False, "duplicate_found": False,
}


def scores(values=None, confidences=None):
    values = values or dict(zip(DIMENSIONS, [3.5, 2, 3, 4, 3.5, 4.5]))
    confidences = confidences or {dimension: 0.8 for dimension in DIMENSIONS}
    return [
        {
            "dimension": dimension,
            "score": values[dimension],
            "confidence": confidences[dimension],
            "evidence_ids": ["a#c0", "b#c0", "c#c1"],
            "features": {}, "reason": "fixture reason", "rubric_version": "test@v1", "model": "test",
        }
        for dimension in DIMENSIONS
    ]


def verdict(values=None, *, confidence=0.8, gates=None, config=None, challenges=None):
    confidences = {dimension: confidence for dimension in DIMENSIONS}
    return evaluate(
        scores(values, confidences), PROFILE, config or CONFIG,
        gate_inputs=gates or GATE_INPUTS, challenges=challenges or [],
        idea_id="idea-1", run_id="run-1",
    )


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        ({"n_sources": 2}, "INSUFFICIENT EVIDENCE"),
        ({"n_platforms": 1}, "INSUFFICIENT EVIDENCE"),
        ({"estimated_hours": 101}, "NO-GO"),
        ({"legal_safety_blocker": True}, "NO-GO"),
        ({"duplicate_found": True}, "NO-GO"),
    ],
)
def test_hard_gates(changed, expected):
    context = {**GATE_INPUTS, **changed}
    if changed.get("duplicate_found"):
        context["duplicate_product"] = "Existing app"
    if changed.get("duplicate_found"):
        values = {"demand_pain": 3.5, "competition": 2, "differentiation": 2.9,
                  "feasibility": 4, "risk": 3.5, "learning": 4.5}
        result = evaluate(scores(values), PROFILE, CONFIG, gate_inputs=context)
    else:
        result = verdict(gates=context)
    assert result["verdict"] == expected


def test_duplicate_gate_is_waived_at_differentiation_three():
    values = {"demand_pain": 4, "competition": 4, "differentiation": 3,
              "feasibility": 4, "risk": 4, "learning": 4}
    result = evaluate(
        scores(values), PROFILE, CONFIG,
        gate_inputs={**GATE_INPUTS, "duplicate_found": True, "duplicate_product": "Existing app"},
    )
    assert result["gates"]["duplicate"] == "pass"
    assert result["verdict"] == "GO"


def test_duplicate_gate_fails_below_differentiation_three():
    values = {"demand_pain": 4, "competition": 4, "differentiation": 2.99,
              "feasibility": 4, "risk": 4, "learning": 4}
    result = evaluate(
        scores(values), PROFILE, CONFIG,
        gate_inputs={**GATE_INPUTS, "duplicate_found": True, "duplicate_product": "Existing app"},
    )
    assert result["gates"]["duplicate"] == "fail"
    assert result["verdict"] == "NO-GO"


def test_threshold_edges_and_floor_edge():
    at_go = {"demand_pain": 3.5, "competition": 3.5, "differentiation": 3.5,
             "feasibility": 3.5, "risk": 3.5, "learning": 3.5}
    assert verdict(at_go)["score"] == 70
    assert verdict(at_go)["verdict"] == "GO"
    at_no = {dimension: 2.5 for dimension in DIMENSIONS}
    assert verdict(at_no)["score"] == 50
    assert verdict(at_no)["verdict"] == "PIVOT"
    floor_edge = {dimension: 3 for dimension in DIMENSIONS}
    floor_edge["risk"] = 1.5
    result = verdict(floor_edge)
    assert result["score"] == 57
    assert result["verdict"] == "PIVOT"
    assert result["weakest_dimension"] == "risk"


def test_floor_exactly_one_point_five_does_not_block_go():
    high = {dimension: 5 for dimension in DIMENSIONS}
    high["risk"] = 1.5
    assert verdict(high)["score"] == 93
    assert verdict(high)["verdict"] == "GO"
    high["risk"] = 1.49
    assert verdict(high)["verdict"] == "PIVOT"


def test_confidence_exactly_half_is_not_insufficient():
    conf = (0.5 - 0.3 * 0.6) / 0.7
    result = evaluate(scores(confidences={d: conf for d in DIMENSIONS}), PROFILE, CONFIG,
                      gate_inputs=GATE_INPUTS)
    assert result["confidence"] == pytest.approx(0.5)
    assert result["verdict"] != "INSUFFICIENT EVIDENCE"


def test_challenge_lowers_matching_score_and_confidence():
    objections = [{"dimension": "competition", "accepted": True},
                  {"dimension": "competition", "accepted": True},
                  {"dimension": "competition", "accepted": True}]
    result = verdict(challenges=objections)
    adjusted = next(item for item in result["scores"] if item["dimension"] == "competition")
    assert adjusted["score"] == 1
    assert adjusted["confidence"] == pytest.approx(0.5)
    assert result["challenge_adjustments"]["competition"] == 1.0


def test_sensitivity_has_fourteen_deterministic_runs_and_detects_flip():
    result = verdict()
    assert result["sensitivity"]["runs"] == 14
    assert result["sensitivity"]["flipped"] > 0
    assert result["stability"] == "BORDERLINE"


def test_what_would_make_go_finds_stable_minimum():
    start = {"demand_pain": 3.5, "competition": 2, "differentiation": 3,
             "feasibility": 4, "risk": 3.5, "learning": 4.5}
    proposal = what_would_make_go(scores(start), PROFILE, CONFIG, GATE_INPUTS)
    assert proposal is not None
    assert proposal["new_verdict"] == "GO"
    assert proposal["new_stability"] == "STABLE"
    assert proposal["delta"] > 0


def test_project_worked_example_reports_requested_numbers_without_forcing_them():
    start = {"demand_pain": 3.5, "competition": 2, "differentiation": 3,
             "feasibility": 4, "risk": 3.5, "learning": 4.5}
    base = verdict(start)
    changed_weights = deepcopy(CONFIG)
    changed_weights["weights_by_goal"]["portfolio"]["feasibility"] = 20
    for dimension, weight in WEIGHTS.items():
        if dimension != "feasibility":
            changed_weights["weights_by_goal"]["portfolio"][dimension] = weight + 5 * weight / 75
    lower = verdict(start, config=changed_weights)
    raised_competition = {**start, "competition": 3}
    improved = verdict(raised_competition)
    improved_lower = verdict(raised_competition, config=changed_weights)
    assert base["score"] == pytest.approx(70.5)
    assert base["verdict"] == "GO"
    assert lower["score"] == pytest.approx(69.9, abs=0.1)
    assert lower["verdict"] == "PIVOT"
    assert lower["stability"] == "BORDERLINE"
    assert improved["score"] == pytest.approx(73.5)
    assert improved_lower["score"] == pytest.approx(73.1, abs=0.1)
    # Project §5.4 calls this stable. With equal confidence values, the least-confident
    # tie breaks to demand_pain; its -1 sensitivity run falls below T_go.
    assert improved_lower["stability"] == "BORDERLINE"
    assert {item["change"] for item in improved_lower["sensitivity"]["flips"]} == {
        "demand_pain score -1",
    }


def test_same_input_is_deterministic():
    first = verdict()
    second = verdict()
    assert first == second
