from libs.schemas import VerdictRequest
from services.verdict.app import health, ready, verdict, whatif


def payload():
    dimensions = [
        ("demand_pain", 3.5), ("competition", 2), ("differentiation", 3),
        ("feasibility", 4), ("risk", 3.5), ("learning", 4.5),
    ]
    return {
        "idea_id": "idea-demo", "run_id": "run-demo", "version": 1,
        "scores": [{
            "dimension": dimension, "score": score, "confidence": 0.8,
            "evidence_ids": ["a#c0", "b#c1", "c#c2"], "features": {},
            "reason": "Test score", "rubric_version": "test@v1", "model": "test",
        } for dimension, score in dimensions],
        "profile": {
            "user_id": "student", "skills": [], "hours_per_week": 10,
            "weeks_available": 10, "team_size": 1, "compute": "laptop",
            "goal": "portfolio", "interests": [],
        },
        "config": {},
        "gate_inputs": {
            "n_sources": 3, "n_platforms": 2, "estimated_hours": 40,
            "legal_safety_blocker": False, "duplicate_found": False,
        },
        "challenges": [],
    }


def test_health_readiness_and_verdict_routes():
    assert health() == {"status": "ok"}
    assert ready() == {"status": "ready"}
    result = verdict(VerdictRequest.model_validate(payload()))
    assert result["score"] == 70.5
    assert result["verdict"] == "GO"


def test_whatif_route_returns_stable_go_proposal():
    body = whatif(VerdictRequest.model_validate(payload()))
    assert body["current_verdict"] == "GO"
    assert body["what_would_make_go"][0]["new_stability"] == "STABLE"


def test_unconfigured_gate_input_abstains_instead_of_guessing():
    request = payload()
    request["gate_inputs"] = {}
    result = verdict(VerdictRequest.model_validate(request))
    assert result["verdict"] == "INSUFFICIENT EVIDENCE"
    assert "unknown" in result["gates"].values()
