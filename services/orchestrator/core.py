from __future__ import annotations

import asyncio
import inspect
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable
from uuid import uuid4

from libs.schemas import EvidenceItem, IdeaCard, StudentProfile, TraceRecord


class BudgetStopped(RuntimeError):
    """Raised when AgenticOps says the next call exceeds a run cap."""


@dataclass
class WorkflowResult:
    run_id: str
    status: str
    verdict_card: dict[str, Any] | None = None
    question: str | None = None
    error: str | None = None


@dataclass
class WorkflowSnapshot:
    run_id: str
    idea: IdeaCard
    profile: StudentProfile
    evidence: list[EvidenceItem] = field(default_factory=list)
    validation: dict[str, Any] = field(default_factory=dict)
    preliminary_verdict: dict[str, Any] = field(default_factory=dict)
    objections: list[dict[str, Any]] = field(default_factory=list)
    accepted_objections: list[dict[str, Any]] = field(default_factory=list)
    verdict: dict[str, Any] = field(default_factory=dict)


STAGE_ORDER = ["intake", "evidence", "validation", "preliminary_verdict", "challenge", "verdict", "stability", "card"]
FIELD_INVALIDATION = {
    "idea": "evidence",
    "niche": "evidence",
    "evidence": "evidence",
    "profile": "validation",
    "rubric": "validation",
    "scores": "preliminary_verdict",
    "verdict_config": "preliminary_verdict",
    "challenge": "challenge",
}


def changed_stages(changed_fields: set[str]) -> list[str]:
    unknown = changed_fields - FIELD_INVALIDATION.keys()
    if unknown:
        raise ValueError(f"unknown changed fields: {', '.join(sorted(unknown))}")
    starts = [STAGE_ORDER.index(FIELD_INVALIDATION[field]) for field in changed_fields if field in FIELD_INVALIDATION]
    start = min(starts) if starts else STAGE_ORDER.index("card")
    return STAGE_ORDER[start:]


async def retry_call(
    call: Callable[[], Awaitable[Any]],
    *, timeout_seconds: float = 8.0,
    retries: int = 1,
    backoff_seconds: float = 0.01,
    on_retry: Callable[[int], None] | None = None,
) -> Any:
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return await asyncio.wait_for(call(), timeout=timeout_seconds)
        except Exception as exc:
            last_error = exc
            if attempt >= retries:
                raise
            if on_retry:
                on_retry(attempt + 1)
            await asyncio.sleep(backoff_seconds * (2 ** attempt))
    raise last_error or RuntimeError("call failed")


class ValidateWorkflow:
    def __init__(self, services: Any, budget_check: Callable[..., Any] | None = None, skeptic: Any = None):
        if skeptic is None:
            raise ValueError("M8 Skeptic agent is required")
        self.services = services
        self.budget_check = budget_check
        self.skeptic = skeptic
        self.snapshots: dict[str, WorkflowSnapshot] = {}
        self._step_id = 0
        self._parent_step: int | None = None
        self._retries = 0
        self._run_cost = 0.0
        self._run_id = ""

    async def _budget(self, *, pages: int = 0, tokens: int = 0, cost_usd: float = 0) -> bool:
        checker = self.budget_check or self.services.check_budget
        async def invoke() -> Any:
            outcome = checker(self._run_id, pages=pages, tokens=tokens, cost_usd=cost_usd, steps=1)
            return await outcome if inspect.isawaitable(outcome) else outcome
        outcome = await retry_call(invoke)
        return bool(outcome if isinstance(outcome, bool) else outcome.get("allowed", False))

    async def _trace(self, agent: str, kind: str, tool: str | None, input_data: Any,
                     output_data: Any, *, retries: int = 0, latency_ms: int = 0,
                     error: str | None = None, signals: list[str] | None = None,
                     cache_hit: bool = False,
                     prompt_versions: dict[str, str] | None = None,
                     pages: int = 0, tokens_in: int = 0, tokens_out: int = 0,
                     cost_usd: float = 0.0, model: str | None = None) -> None:
        self._step_id += 1
        record = TraceRecord(
            run_id=self._run_id, step_id=self._step_id, parent_step=self._parent_step,
            agent=agent, kind=kind, tool=tool, input=input_data, output=output_data,
            tokens_in=tokens_in, tokens_out=tokens_out, cost_usd=cost_usd,
            latency_ms=latency_ms, retries=retries, model=model, cache_hit=cache_hit,
            error=error, ts=datetime.now(timezone.utc).isoformat(), pages=pages,
            signals=signals or [], prompt_versions=prompt_versions or {},
        )
        await retry_call(lambda: self.services.trace(record), timeout_seconds=5, retries=1)
        self._run_cost += cost_usd
        self._parent_step = self._step_id

    async def _call(self, stage: str, agent: str, tool: str, request: Any,
                    function: Callable[[], Awaitable[Any]], *, pages: int = 0,
                    kind: str = "tool_call", timeout_seconds: float = 8,
                    retries: int = 1) -> Any:
        if not await self._budget(pages=pages):
            await self._trace("orchestrator", "decision", None, {"stage": stage},
                              {"status": "awaiting_approval", "reason": "run budget reached"})
            raise BudgetStopped(stage)
        attempts: list[int] = []
        started = time.perf_counter()
        try:
            result = await retry_call(function, timeout_seconds=timeout_seconds,
                                      retries=retries, on_retry=attempts.append)
        except Exception as exc:
            elapsed = int((time.perf_counter() - started) * 1000)
            await self._trace(agent, kind, tool, request, {}, retries=len(attempts),
                              latency_ms=elapsed, error=type(exc).__name__)
            raise
        elapsed = int((time.perf_counter() - started) * 1000)
        result_data = result.model_dump(mode="json") if hasattr(result, "model_dump") else result
        prompt_versions = getattr(self.skeptic, "prompt_versions", {}) if agent == "skeptic" else {}
        pages_used = int(result_data.get("pages", pages)) if isinstance(result_data, dict) else pages
        usage = result_data.get("usage", {}) if isinstance(result_data, dict) else {}
        model = usage.get("model") if isinstance(usage, dict) else None
        if agent == "skeptic":
            runner = getattr(self.skeptic, "runner", None)
            usage = getattr(runner, "last_usage", {}) or {}
            model = getattr(runner, "last_model", None)
        signals = []
        if isinstance(result_data, dict):
            claims = result_data.get("claims", [])
            if any(item.get("injection_detected") for item in claims if isinstance(item, dict)):
                signals.append("blocked_injection")
        await self._trace(agent, kind, tool, request, result_data, retries=len(attempts),
                          latency_ms=elapsed, pages=pages_used,
                          tokens_in=int(usage.get("tokens_in", 0)),
                          tokens_out=int(usage.get("tokens_out", 0)),
                          cost_usd=float(usage.get("cost_usd", 0)), signals=signals,
                          cache_hit=bool(result_data.get("cache_hit", False)) if isinstance(result_data, dict) else False,
                          prompt_versions=prompt_versions, model=model)
        return result

    async def run(self, idea: IdeaCard, profile: StudentProfile, *, run_id: str | None = None,
                  questions: list[dict[str, Any]] | None = None,
                  verdict_config: dict[str, Any] | None = None,
                  starting_step_id: int = 1, parent_step: int | None = None) -> WorkflowResult:
        self._run_id = run_id or f"run_{uuid4().hex}"
        self._step_id = starting_step_id - 1
        self._parent_step = parent_step
        self._retries = 0
        self._run_cost = 0.0
        self._snapshot = WorkflowSnapshot(self._run_id, idea, profile)
        try:
            await self._trace("orchestrator", "decision", None,
                              {"stage": "intake", "idea": idea.model_dump(mode="json"),
                               "profile": profile.model_dump(mode="json"),
                               "verdict_config": verdict_config or {}}, {"accepted": True})
            relevant = [item for item in (questions or []) if item.get("changes_result")]
            if relevant:
                question = str(relevant[0].get("question", ""))
                await self._trace("orchestrator", "decision", None, {"stage": "intake"},
                                  {"status": "awaiting_clarification", "question": question})
                return WorkflowResult(self._run_id, "awaiting_clarification", question=question)
            evidence = await self._call(
                "evidence", "knowledge_base", "search_kb", idea.model_dump(mode="json"),
                lambda: self.services.retrieve_evidence(idea), pages=0,
            )
            evidence = [item if isinstance(item, EvidenceItem) else EvidenceItem.model_validate(item) for item in evidence]
            self._snapshot.evidence = evidence
            validation_req = {"idea": idea, "profile": profile, "evidence": evidence}
            validation = await self._call(
                "validation", "validators", "validate", validation_req,
                lambda: self.services.validate(idea, profile, evidence, run_id=self._run_id), kind="llm_call",
                timeout_seconds=float(os.environ.get("ORCHESTRATOR_VALIDATE_TIMEOUT_SECONDS", "260")),
                retries=0,
            )
            self._snapshot.validation = validation.model_dump(mode="json") if hasattr(validation, "model_dump") else validation
            await self._trace("validators", "decision", None, {"stage": "features"},
                              self._snapshot.validation.get("features", {}))
            preliminary = await self._call(
                "preliminary_verdict", "verdict_engine", "verdict", self._snapshot.validation,
                lambda: self.services.verdict(self._snapshot.validation, profile, verdict_config or {}, [],
                                              idea_id=idea.id, run_id=self._run_id, version=1), kind="decision",
            )
            self._snapshot.preliminary_verdict = preliminary
            objections = await self._call(
                "challenge", "skeptic", "challenge", {"idea": idea.id, "evidence": [item.evidence_id for item in evidence]},
                lambda: self.skeptic.challenge(idea, evidence, run_id=self._run_id), kind="llm_call",
                timeout_seconds=float(os.environ.get("M8_TIMEOUT_SECONDS", "90")), retries=0,
            )
            self._snapshot.objections = objections
            accepted = []
            if objections:
                check_request = {"claims": objections}
                check_response = await self._call(
                    "challenge", "critic", "check", check_request,
                    lambda: self.services.check_claims(check_request),
                )
                claims = check_response.get("claims", []) if isinstance(check_response, dict) else []
                accepted = [objection for objection, decision in zip(objections, claims) if decision.get("supported")]
            self._snapshot.accepted_objections = accepted
            verdict = await self._call(
                "verdict", "verdict_engine", "verdict", {"scores": self._snapshot.validation.get("scores", []), "challenges": accepted},
                lambda: self.services.verdict(self._snapshot.validation, profile, verdict_config or {}, accepted,
                                              idea_id=idea.id, run_id=self._run_id, version=1), kind="decision",
            )
            self._snapshot.verdict = verdict
            await self._trace("verdict_engine", "decision", None, {"stage": "stability"},
                              {"stability": verdict.get("stability"), "sensitivity": verdict.get("sensitivity")})
            card = {
                "run_id": self._run_id, "version": 1, "cost_usd": self._run_cost,
                "idea": idea.model_dump(mode="json"),
                "verdict": verdict, "scores": self._snapshot.validation.get("scores", []),
                "features": self._snapshot.validation.get("features", {}),
                "scoring_fallbacks": self._snapshot.validation.get("fallbacks", []),
                "evidence": [item.model_dump(mode="json") for item in evidence],
                "accepted_objections": accepted,
            }
            await self._trace("orchestrator", "decision", None, {"stage": "card"}, card)
            self.snapshots[self._run_id] = self._snapshot
            return WorkflowResult(self._run_id, "complete", verdict_card=card)
        except BudgetStopped:
            return WorkflowResult(self._run_id, "awaiting_approval", question="Run budget reached. Approve an increased budget to continue.")
        except Exception as exc:
            partial = self._preliminary_card(idea) if self._snapshot.preliminary_verdict else None
            return WorkflowResult(self._run_id, "failed", verdict_card=partial, error=type(exc).__name__)

    async def run_version2(self, previous_run_id: str, idea: IdeaCard, profile: StudentProfile,
                           changed_fields: set[str], *, verdict_config: dict[str, Any] | None = None) -> WorkflowResult:
        previous = self.snapshots[previous_run_id]
        affected = changed_stages(changed_fields)
        self._run_id = f"{previous_run_id}_v2"
        self._step_id = 0
        self._parent_step = None
        self._run_cost = 0.0
        cached = WorkflowSnapshot(self._run_id, idea, profile, evidence=previous.evidence,
                                  validation=previous.validation,
                                  preliminary_verdict=previous.preliminary_verdict,
                                  objections=previous.objections,
                                  accepted_objections=previous.accepted_objections,
                                  verdict=previous.verdict)
        # Cache markers make skipped work visible in the trace stream.
        for stage in STAGE_ORDER[:STAGE_ORDER.index(affected[0])]:
            await self._trace("orchestrator", "decision", None, {"stage": stage},
                              {"reused_from": previous_run_id}, cache_hit=True)
        # Run only the invalidated stages; implementation reuses unaffected outputs.
        return await self._run_incremental(idea, profile, cached, affected, verdict_config or {})

    async def _run_incremental(self, idea: IdeaCard, profile: StudentProfile, snapshot: WorkflowSnapshot,
                              affected: list[str], verdict_config: dict[str, Any]) -> WorkflowResult:
        """Version-2 continuation. Only invalidated service stages are called again."""
        self._snapshot = snapshot
        affected_set = set(affected)
        try:
            if "evidence" in affected_set:
                evidence = await self._call(
                    "evidence", "knowledge_base", "search_kb", idea.model_dump(mode="json"),
                    lambda: self.services.retrieve_evidence(idea), pages=0,
                )
                snapshot.evidence = [item if isinstance(item, EvidenceItem) else EvidenceItem.model_validate(item) for item in evidence]
            if "validation" in affected_set:
                validation = await self._call(
                    "validation", "validators", "validate", {"idea": idea, "profile": profile},
                    lambda: self.services.validate(idea, profile, snapshot.evidence, run_id=self._run_id), kind="llm_call",
                )
                snapshot.validation = validation.model_dump(mode="json") if hasattr(validation, "model_dump") else validation
                await self._trace("validators", "decision", None, {"stage": "features"},
                                  snapshot.validation.get("features", {}))
            if "preliminary_verdict" in affected_set:
                snapshot.preliminary_verdict = await self._call(
                    "preliminary_verdict", "verdict_engine", "verdict", snapshot.validation,
                    lambda: self.services.verdict(snapshot.validation, profile, verdict_config, [],
                                                  idea_id=idea.id, run_id=self._run_id, version=2), kind="decision",
                )
            if "challenge" in affected_set:
                snapshot.objections = await self._call(
                    "challenge", "skeptic", "challenge", {"idea": idea.id, "evidence": [item.evidence_id for item in snapshot.evidence]},
                    lambda: self.skeptic.challenge(idea, snapshot.evidence, run_id=self._run_id), kind="llm_call",
                    timeout_seconds=float(os.environ.get("M8_TIMEOUT_SECONDS", "90")), retries=0,
                )
                snapshot.accepted_objections = []
                if snapshot.objections:
                    check_request = {"claims": snapshot.objections}
                    checked = await self._call("challenge", "critic", "check", check_request,
                                               lambda: self.services.check_claims(check_request))
                    claims = checked.get("claims", []) if isinstance(checked, dict) else []
                    snapshot.accepted_objections = [item for item, decision in zip(snapshot.objections, claims) if decision.get("supported")]
            if "verdict" in affected_set:
                snapshot.verdict = await self._call(
                    "verdict", "verdict_engine", "verdict", {"scores": snapshot.validation.get("scores", []), "challenges": snapshot.accepted_objections},
                    lambda: self.services.verdict(snapshot.validation, profile, verdict_config, snapshot.accepted_objections,
                                                  idea_id=idea.id, run_id=self._run_id, version=2), kind="decision",
                )
            await self._trace("verdict_engine", "decision", None, {"stage": "stability"},
                              {"stability": snapshot.verdict.get("stability"), "sensitivity": snapshot.verdict.get("sensitivity")},
                              cache_hit="stability" not in affected_set)
            card = {
                "run_id": self._run_id, "version": 2, "cost_usd": self._run_cost,
                "idea": idea.model_dump(mode="json"),
                "verdict": snapshot.verdict, "scores": snapshot.validation.get("scores", []),
                "features": snapshot.validation.get("features", {}),
                "scoring_fallbacks": snapshot.validation.get("fallbacks", []),
                "evidence": [item.model_dump(mode="json") for item in snapshot.evidence],
                "accepted_objections": snapshot.accepted_objections,
            }
            await self._trace("orchestrator", "decision", None, {"stage": "card"}, card)
            self.snapshots[self._run_id] = snapshot
            return WorkflowResult(self._run_id, "complete", verdict_card=card)
        except BudgetStopped:
            return WorkflowResult(self._run_id, "awaiting_approval", question="Run budget reached. Approve an increased budget to continue.")
        except Exception as exc:
            partial = self._preliminary_card(idea, snapshot, version=2) if snapshot.preliminary_verdict else None
            return WorkflowResult(self._run_id, "failed", verdict_card=partial, error=type(exc).__name__)

    def _preliminary_card(self, idea: IdeaCard, snapshot: WorkflowSnapshot | None = None,
                          *, version: int = 1) -> dict[str, Any]:
        """Keep a computed M11 result visible if a later workflow stage fails."""
        state = snapshot or self._snapshot
        return {
            "run_id": self._run_id, "version": version, "cost_usd": self._run_cost,
            "idea": idea.model_dump(mode="json"),
            "verdict": state.preliminary_verdict,
            "scores": state.validation.get("scores", []),
            "features": state.validation.get("features", {}),
            "scoring_fallbacks": state.validation.get("fallbacks", []),
            "evidence": [item.model_dump(mode="json") for item in state.evidence],
            "accepted_objections": [],
        }
