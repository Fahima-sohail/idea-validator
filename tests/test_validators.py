import asyncio

from services.validators.core import FEATURES, empty_source_abstention, timeout_abstention


def test_timeout_is_reported_as_abstention():
    result = timeout_abstention("demand_pain")
    assert result["abstained"] is True
    assert "timeout" in result["reason"].lower()


def test_features_derive_from_supplied_evidence():
    evidence = [
        {"evidence_id": "a#c0", "source": "hackernews", "quote": "Export fails for users"},
        {"evidence_id": "b#c1", "source": "github", "quote": "Build is broken"},
    ]
    features = FEATURES.compute(evidence, "Export tool", None)
    assert features["n_sources"] == 2
    assert features["n_platforms"] == 2
    assert features["complaint_count"] >= 1


def test_empty_evidence_is_handled_without_scoring():
    result = empty_source_abstention("demand_pain")
    assert result["abstained"] is True
    assert "no evidence" in result["reason"].lower()


def test_scorer_tool_timeout_returns_abstention():
    from services.validators.core import group_scores

    async def timeout(*args, **kwargs):
        raise asyncio.TimeoutError

    result = asyncio.run(group_scores("demand_pain", [{"evidence_id": "card#c0"}], {}, timeout))
    assert result[0]["abstained"] is True
    assert "timeout" in result[0]["reason"].lower()
