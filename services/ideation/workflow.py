from __future__ import annotations

import asyncio
import inspect
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable
from uuid import uuid4

from libs.schemas import DiscoverResponse, EvidenceItem, IdeaCard, IdeaProposal, TraceRecord
from services.orchestrator.core import retry_call
from services.ideation.agents import GapAnalyst, Ideator, Skeptic
from services.ideation.prompts import PromptRegistry


class BudgetStopped(RuntimeError):
    pass


def stable_idea_id(name: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    return f"idea_{normalized[:80]}"


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    return value


class DiscoverWorkflow:
    def __init__(self, services: Any, prompts: PromptRegistry, runner: Any, max_rounds: int = 3):
        if not 1 <= max_rounds <= 3:
            raise ValueError("max_rounds must be between 1 and the Project §3.1 limit of 3")
        self.services = services
        self.prompts = prompts
        self.runner = runner
        self.ideator = Ideator(runner, prompts)
        self.gap_analyst = GapAnalyst(runner, prompts)
        self.skeptic = Skeptic(runner, prompts)
        self.max_rounds = max_rounds
        self.prompt_versions: dict[str, str] = {}
        self._step_id = 0
        self._parent_step: int | None = None
        self._run_id = ""
        self._trace_lock = asyncio.Lock()

    def _collect_versions(self) -> None:
        for agent in (self.ideator, self.gap_analyst, self.skeptic):
            self.prompt_versions.update(agent.prompt_versions)

    async def _trace(self, agent: str, kind: str, tool: str | None, input_data: Any,
                     output_data: Any, *, error: str | None = None, retries: int = 0,
                     latency_ms: int = 0, prompt_versions: dict[str, str] | None = None,
                     signals: list[str] | None = None) -> None:
        async with self._trace_lock:
            self._step_id += 1
            record = TraceRecord(
                run_id=self._run_id, step_id=self._step_id, parent_step=self._parent_step,
                agent=agent, kind=kind, tool=tool, input=_jsonable(input_data), output=_jsonable(output_data),
                latency_ms=latency_ms, retries=retries, error=error,
                ts=datetime.now(timezone.utc).isoformat(), prompt_versions=prompt_versions or self.prompt_versions,
                signals=signals or [],
            )
            await retry_call(lambda: self.services.trace(record), timeout_seconds=5, retries=1)
            self._parent_step = self._step_id

    async def _call(self, stage: str, agent: str, tool: str, request: Any,
                    function: Callable[[], Awaitable[Any]], *, kind: str = "tool_call",
                    prompt_versions: dict[str, str] | None = None) -> Any:
        allowed = await retry_call(lambda: self.services.check_budget(self._run_id, steps=1), timeout_seconds=5, retries=1)
        if not allowed:
            await self._trace("orchestrator", "decision", None, {"stage": stage},
                              {"status": "awaiting_approval", "reason": "run budget reached"},
                              signals=["approval"])
            raise BudgetStopped(stage)
        attempts: list[int] = []
        started = time.perf_counter()
        try:
            timeout_seconds = 8.0
            retries = 1
            if kind == "llm_call":
                # HostedPromptRunner has its own request timeout and bounded 429 retries.
                # The generic 8s tool deadline cancels normal model responses prematurely.
                timeout_seconds = float(os.environ.get("IDEATION_LLM_STEP_TIMEOUT_SECONDS", "120"))
                retries = 0
            elif tool == "validate":
                timeout_seconds = float(os.environ.get("ORCHESTRATOR_VALIDATE_TIMEOUT_SECONDS", "260"))
                retries = 0
            output = await retry_call(
                function, timeout_seconds=timeout_seconds, retries=retries, on_retry=attempts.append
            )
        except Exception as exc:
            await self._trace(agent, kind, tool, request, {}, error=type(exc).__name__,
                              retries=len(attempts), latency_ms=int((time.perf_counter() - started) * 1000),
                              prompt_versions=prompt_versions)
            raise
        self._collect_versions()
        if tool == "validate":
            last_step = await retry_call(lambda: self.services.last_step_id(self._run_id), timeout_seconds=5, retries=1)
            self._step_id = max(self._step_id, last_step)
            self._parent_step = last_step or None
        await self._trace(agent, kind, tool, request, output, retries=len(attempts),
                          latency_ms=int((time.perf_counter() - started) * 1000),
                          prompt_versions=prompt_versions or self.prompt_versions)
        return output

    async def _material_context(self, niche_wish: str, profile: Any) -> dict[str, Any]:
        niches = await self._call("niches", "analyst", "get_niches", {"niche_wish": niche_wish},
                                  lambda: self.services.niches(niche_wish))
        trends = await self._call("trends", "analyst", "get_trends", {"niche_wish": niche_wish},
                                  lambda: self.services.trends(niche_wish))
        gaps = await self._call("gaps", "analyst", "get_gaps", {"niche_wish": niche_wish},
                                lambda: self.services.gaps(niche_wish))
        queries = [str(item.get("name") or item.get("niche") or item.get("description") or niche_wish) for item in gaps]
        if not queries:
            queries = [niche_wish]
        results = []
        for query in dict.fromkeys(queries):
            results.append(await self._call("evidence", "knowledge_base", "search_kb", {"query": query},
                                            lambda query=query: self.services.search_evidence(query)))
        evidence_map: dict[str, EvidenceItem] = {}
        for group in results:
            for raw in group:
                item = raw if isinstance(raw, EvidenceItem) else EvidenceItem.model_validate(raw)
                evidence_map[item.evidence_id] = item
        return {
            "niches": niches, "trends": trends, "gaps": gaps,
            "evidence": [item.model_dump(mode="json") for item in evidence_map.values()],
            "profile": profile.model_dump(mode="json"), "niche_wish": niche_wish,
        }

    async def _validate_idea(self, proposal: IdeaProposal, profile: Any) -> tuple[IdeaCard, dict[str, Any]]:
        all_text = "\n".join([proposal.summary, proposal.problem, *proposal.complaints, *proposal.missing_features])
        card = IdeaCard(
            id=stable_idea_id(proposal.name), name=proposal.name, summary=proposal.summary,
            problem=proposal.problem, customer=proposal.customer, niche_tags=proposal.niche_tags,
            text=all_text, gap_evidence_ids=proposal.gap_evidence_ids,
        )
        last_step = await retry_call(lambda: self.services.last_step_id(self._run_id), timeout_seconds=5, retries=1)
        response = await self._call(
            "validate", "orchestrator", "validate", {"idea": card.model_dump(mode="json")},
            lambda: self.services.validate(card, profile, self._run_id, last_step + 1, last_step or None),
        )
        self._step_id = max(self._step_id, await self.services.last_step_id(self._run_id))
        self._parent_step = self._step_id or None
        return card, response

    async def run(self, profile: Any, niche_wish: str, *, run_id: str | None = None) -> DiscoverResponse:
        self._run_id = run_id or f"run_{uuid4().hex}"
        self._step_id = await retry_call(lambda: self.services.last_step_id(self._run_id), timeout_seconds=5, retries=1)
        self._parent_step = self._step_id or None
        self.prompt_versions = {}
        defeated: list[str] = []
        rejected = 0
        rounds = 0
        current: list[IdeaProposal] = []
        evidence_ids: set[str] = set()
        retrieved_evidence: list[EvidenceItem] = []
        survivors: dict[str, IdeaProposal] = {}
        validations: list[dict[str, Any]] = []
        try:
            await self._trace("orchestrator", "decision", None,
                              {"stage": "request", "profile": profile.model_dump(mode="json"), "niche_wish": niche_wish},
                              {"accepted": True})
            context = await self._material_context(niche_wish, profile)
            retrieved_evidence = [EvidenceItem.model_validate(item) for item in context["evidence"]]
            evidence_ids = {item["evidence_id"] for item in context["evidence"]}
            defeated_names: set[str] = set()
            for round_number in range(1, self.max_rounds + 1):
                rounds = round_number
                model_context = {**context, "round": round_number,
                                 "current_ideas": [item.model_dump() for item in current],
                                 "defeated_names": sorted(defeated_names)}
                proposals = await self._call(
                    "ideator", "ideator", "ideate", model_context,
                    lambda: self.ideator.propose(model_context, run_id=self._run_id), kind="llm_call",
                )
                survivors = {}
                for proposal in proposals:
                    norm_name = " ".join(proposal.name.casefold().split())
                    if norm_name in defeated_names:
                        rejected += 1
                        continue
                    if not proposal.gap_evidence_ids or not set(proposal.gap_evidence_ids).issubset(evidence_ids):
                        rejected += 1
                        await self._trace("critic", "decision", None,
                                          {"idea": proposal.name, "gap_evidence_ids": proposal.gap_evidence_ids},
                                          {"accepted": False, "reason": "unknown gap evidence id"})
                        continue
                    analysis_context = {**context, "round": round_number}
                    enriched = await self._call(
                        "gap_analysis", "gap_analyst", "analyze_gap",
                        {"idea": proposal.model_dump(), "context": analysis_context},
                        lambda proposal=proposal: self.gap_analyst.enrich(proposal, analysis_context, run_id=self._run_id), kind="llm_call",
                    )
                    if not set(enriched.gap_evidence_ids).issubset(evidence_ids):
                        rejected += 1
                        await self._trace("critic", "decision", None,
                                          {"idea": enriched.name, "gap_evidence_ids": enriched.gap_evidence_ids},
                                          {"accepted": False, "reason": "unknown gap evidence id"})
                        continue
                    idea = IdeaCard(
                        id=stable_idea_id(enriched.name), name=enriched.name, summary=enriched.summary,
                        problem=enriched.problem, customer=enriched.customer, niche_tags=enriched.niche_tags,
                        gap_evidence_ids=enriched.gap_evidence_ids,
                        text="\n".join([enriched.summary, enriched.problem, *enriched.complaints, *enriched.missing_features]),
                    )
                    objections = await self._call(
                        "skeptic", "skeptic", "challenge", {"idea": idea.model_dump(mode="json"), "round": round_number},
                        lambda idea=idea: self.skeptic.challenge(idea, [EvidenceItem.model_validate(item) for item in context["evidence"]], run_id=self._run_id),
                        kind="llm_call",
                    )
                    accepted_objections = []
                    if objections:
                        checked = await self._call(
                            "critic", "critic", "check", {"claims": objections},
                            lambda objections=objections: self.services.check_claims({"claims": objections}),
                        )
                        claims = checked.get("claims", []) if isinstance(checked, dict) else []
                        accepted_objections = [item for item, result in zip(objections, claims) if result.get("supported")]
                    if accepted_objections:
                        defeated.append(idea.name)
                        defeated_names.add(norm_name)
                        await self._trace("critic", "decision", None,
                                          {"idea": idea.name, "accepted_objections": accepted_objections},
                                          {"dropped": True})
                    else:
                        survivors[norm_name] = enriched
                current = list(survivors.values())
                if not current:
                    break
            for survivor in survivors.values():
                card, validation = await self._validate_idea(survivor, profile)
                validations.append({"idea": card.model_dump(mode="json"), "validation": validation})
                if isinstance(validation, dict) and validation.get("status") == "awaiting_approval":
                    return DiscoverResponse(
                        run_id=self._run_id, status="awaiting_approval", rounds_completed=rounds,
                        survivors=list(survivors.values()), defeated=defeated, rejected_ideas=rejected,
                        validations=validations, retrieved_evidence=retrieved_evidence,
                        question=validation.get("question") or "Run budget reached. Approve an increased budget to continue.",
                    )
                if isinstance(validation, dict) and validation.get("status") == "failed":
                    return DiscoverResponse(
                        run_id=self._run_id, status="failed", rounds_completed=rounds,
                        survivors=list(survivors.values()), defeated=defeated, rejected_ideas=rejected,
                        validations=validations, retrieved_evidence=retrieved_evidence,
                        error=validation.get("error") or "validation failed",
                    )
            validations.sort(key=lambda item: float((item["validation"].get("verdict_card") or {}).get("score", -1)), reverse=True)
            return DiscoverResponse(run_id=self._run_id, status="complete", rounds_completed=rounds,
                                    survivors=list(survivors.values()), defeated=defeated,
                                    rejected_ideas=rejected, validations=validations,
                                    retrieved_evidence=retrieved_evidence)
        except BudgetStopped:
            return DiscoverResponse(run_id=self._run_id, status="awaiting_approval", rounds_completed=rounds,
                                    survivors=list(survivors.values()), defeated=defeated,
                                    rejected_ideas=rejected, retrieved_evidence=retrieved_evidence,
                                    question="Run budget reached. Approve an increased budget to continue.")
        except Exception as exc:
            return DiscoverResponse(run_id=self._run_id, status="failed", rounds_completed=rounds,
                                    survivors=list(survivors.values()), defeated=defeated,
                                    retrieved_evidence=retrieved_evidence,
                                    rejected_ideas=rejected, error=type(exc).__name__)
