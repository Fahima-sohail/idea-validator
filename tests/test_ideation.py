import asyncio
import json
from collections import defaultdict, deque

from libs.schemas import EvidenceItem, IdeaCard, StudentProfile
from services.ideation.prompts import PromptRegistry
from services.ideation.replay import PromptTapeRunner, ScriptedRecorder
from services.ideation.workflow import DiscoverWorkflow
from services.scorer.replay import ResponseTape


def profile():
    return StudentProfile(user_id="u1", skills=["python"], hours_per_week=5,
                          weeks_available=4, team_size=1, compute="laptop",
                          goal="course_project", interests=["education"])


def proposal(evidence_id="card-fixture#c0"):
    return {"name": "Review Assistant", "summary": "Review study notes",
            "problem": "People struggle to review", "customer": "Students",
            "niche_tags": ["education"], "gap_evidence_ids": [evidence_id]}


class MockServices:
    def __init__(self, critic_supported=False):
        self.critic_supported = critic_supported
        self.evidence = [EvidenceItem(evidence_id="card-fixture#c0", card_id="card-fixture",
                                      quote="Students say reviewing notes is difficult", source="fixture")]
        self.validate_calls = []
        self.critic_calls = 0
        self.traces = []
    async def check_budget(self, *args, **kwargs): return True
    async def last_step_id(self, _run_id): return len(self.traces)
    async def niches(self, _wish): return [{"name": "education"}]
    async def trends(self, _wish): return []
    async def gaps(self, _wish): return [{"name": "note review", "evidence_ids": ["card-fixture#c0"]}]
    async def search_evidence(self, _query): return [item.model_dump() for item in self.evidence]
    async def check_claims(self, request):
        self.critic_calls += 1
        return {"claims": [{"supported": self.critic_supported} for _ in request["claims"]]}
    async def validate(self, idea, student, run_id, starting_step_id, parent_step):
        self.validate_calls.append(idea)
        return {"status": "complete", "run_id": run_id, "verdict_card": {"verdict": "PIVOT"}}
    async def trace(self, record): self.traces.append(record)


class RecordResponses:
    def __init__(self, tape, responses):
        self.tape = tape
        self.responses = {key: deque(value) for key, value in responses.items()}
        self.calls = defaultdict(int)
    async def complete(self, agent, prompt, version):
        self.calls[agent] += 1
        result = self.responses[agent].popleft()
        self.tape.record(prompt, result)
        return result


def ideator_response():
    return json.dumps({"ideas": [proposal()]})


def gap_response():
    return json.dumps({"complaints": ["Reviewing takes effort"], "missing_features": ["guided review"],
                       "supporting_evidence_ids": ["card-fixture#c0"]})


def skeptic_response(objections=None):
    return json.dumps({"objections": objections or []})


def run_recorded(tmp_path, services, responses):
    tape = ResponseTape(tmp_path / "model-responses.jsonl")
    recorder = RecordResponses(tape, responses)
    workflow = DiscoverWorkflow(services, PromptRegistry("prompts"), recorder, max_rounds=3)
    first = asyncio.run(workflow.run(profile(), "education", run_id="discover-test"))
    replay_services = MockServices(services.critic_supported)
    replay = DiscoverWorkflow(replay_services, PromptRegistry("prompts"), PromptTapeRunner(tape), max_rounds=3)
    second = asyncio.run(replay.run(profile(), "education", run_id="discover-test"))
    return first, second, recorder.calls, replay_services


def test_critic_accepted_defeat_drops_idea(tmp_path):
    objection = [{"claim": "The idea duplicates a current tool", "quote": "Students say reviewing notes is difficult",
                 "evidence_ids": ["card-fixture#c0"]}]
    responses = {"ideator": [ideator_response()], "gap_analyst": [gap_response()],
                 "skeptic": [skeptic_response(objection)]}
    first, replayed, _, services = run_recorded(tmp_path, MockServices(critic_supported=True), responses)
    assert first.status == replayed.status == "complete"
    assert first.survivors == replayed.survivors == []
    assert services.validate_calls == []


def test_surviving_idea_continues_to_validate(tmp_path):
    responses = {"ideator": [ideator_response()] * 3,
                 "gap_analyst": [gap_response()] * 3,
                 "skeptic": [skeptic_response()] * 3}
    _, replayed, _, services = run_recorded(tmp_path, MockServices(), responses)
    assert replayed.rounds_completed == 3
    assert len(replayed.survivors) == 1
    assert len(services.validate_calls) == 1
    assert any("ideator" in record.prompt_versions for record in services.traces)


def test_debate_is_capped_at_three_rounds(tmp_path):
    responses = {"ideator": [ideator_response()] * 4,
                 "gap_analyst": [gap_response()] * 4,
                 "skeptic": [skeptic_response()] * 4}
    _, replayed, calls, _ = run_recorded(tmp_path, MockServices(), responses)
    assert replayed.rounds_completed == 3
    assert calls["skeptic"] == 3


def test_idea_with_nonexistent_gap_evidence_is_rejected(tmp_path):
    responses = {"ideator": [json.dumps({"ideas": [proposal("not-in-kb#c9")]})]}
    first, replayed, _, services = run_recorded(tmp_path, MockServices(), responses)
    assert first.rejected_ideas == replayed.rejected_ideas == 1
    assert replayed.survivors == []
    assert services.validate_calls == []
