import asyncio

from libs.schemas import EvidenceItem, IdeaCard, StudentProfile
from services.orchestrator.core import (
    BudgetStopped, ValidateWorkflow, changed_stages,
    retry_call,
)
from services.validators.core import collect_scores


def profile():
    return StudentProfile(user_id="u1", skills=["python"], hours_per_week=5,
                          weeks_available=4, team_size=1, compute="laptop",
                          goal="course_project", interests=[])


def idea():
    return IdeaCard(id="i1", name="Idea", text="idea text")


def test_score_calls_run_in_parallel():
    async def scenario():
        active = 0
        peak = 0
        async def score(dimension, evidence, features):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.01)
            active -= 1
            return {"dimension": dimension}
        evidence = [{"evidence_id": f"c{i}#c0", "source": "hn", "quote": "pain"} for i in range(6)]
        result = await collect_scores(evidence, {}, score)
        return result, peak
    result, peak = asyncio.run(scenario())
    assert len(result) == 6
    assert peak > 1


def test_timeout_is_retried_once():
    async def scenario():
        calls = 0
        async def flaky():
            nonlocal calls
            calls += 1
            if calls == 1:
                raise TimeoutError
            return "ok"
        result = await retry_call(flaky, timeout_seconds=0.1, retries=1)
        return result, calls
    result, calls = asyncio.run(scenario())
    assert result == "ok"
    assert calls == 2


def test_budget_stop_returns_approval_question():
    class Services:
        def __init__(self): self.records = []
        async def trace(self, record): self.records.append(record)
        async def retrieve_evidence(self, request): raise AssertionError("must stop before call")
    class Skeptic:
        async def challenge(self, idea, evidence): return []
    services = Services()
    workflow = ValidateWorkflow(services, budget_check=lambda *args, **kwargs: False, skeptic=Skeptic())
    result = asyncio.run(workflow.run(idea(), profile(), run_id="run1", starting_step_id=6, parent_step=5))
    assert result.status == "awaiting_approval", result.error
    assert result.question
    assert services.records[0].step_id == 6
    assert services.records[0].parent_step == 5


def test_version_two_reruns_only_downstream_of_changed_inputs():
    assert changed_stages({"challenge"}) == ["challenge", "verdict", "stability", "card"]
    assert changed_stages({"profile"}) == ["validation", "preliminary_verdict", "challenge", "verdict", "stability", "card"]


def test_version_two_reuses_evidence_and_scores_when_only_challenge_changes():
    class Services:
        def __init__(self):
            self.counts = {"evidence": 0, "validation": 0, "verdict": 0, "trace": 0}
        async def check_budget(self, *args, **kwargs): return True
        async def trace(self, record): self.counts["trace"] += 1
        async def retrieve_evidence(self, _idea):
            self.counts["evidence"] += 1
            return [EvidenceItem(evidence_id="c1#c0", card_id="c1", quote="Pain persists")]
        async def validate(self, _idea, _profile, _evidence):
            self.counts["validation"] += 1
            return {"scores": [], "features": {}}
        async def verdict(self, _validation, _profile, _config, _objections, **_metadata):
            self.counts["verdict"] += 1
            return {"verdict": "PIVOT", "stability": "STABLE"}
        async def check_claims(self, _request): return {"claims": []}
    class Skeptic:
        async def challenge(self, _idea, _evidence): return []

    async def scenario():
        services = Services()
        workflow = ValidateWorkflow(services, skeptic=Skeptic())
        first = await workflow.run(idea(), profile(), run_id="run1")
        second = await workflow.run_version2("run1", idea(), profile(), {"challenge"})
        return first, second, services.counts

    first, second, counts = asyncio.run(scenario())
    assert first.status == second.status == "complete"
    assert second.verdict_card["version"] == 2
    assert counts["evidence"] == 1
    assert counts["validation"] == 1
    assert counts["verdict"] == 3
