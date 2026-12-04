from __future__ import annotations

import json
from typing import Any

from libs.schemas import EvidenceItem, IdeaProposal
from services.ideation.prompts import PromptRegistry


class Agent:
    def __init__(self, runner: Any, prompts: PromptRegistry):
        self.runner = runner
        self.prompts = prompts
        self.prompt_versions: dict[str, str] = {}

    async def _response(self, name: str, context: dict[str, Any]) -> Any:
        version, prompt = self.prompts.build(name, context)
        self.prompt_versions[name] = version
        raw = await self.runner.complete(name, prompt, version)
        return json.loads(raw)


class Ideator(Agent):
    async def propose(self, context: dict[str, Any]) -> list[IdeaProposal]:
        result = await self._response("ideator", context)
        return [IdeaProposal.model_validate(item) for item in result["ideas"]]


class GapAnalyst(Agent):
    async def enrich(self, idea: IdeaProposal, context: dict[str, Any]) -> IdeaProposal:
        result = await self._response("gap_analyst", {"idea": idea.model_dump(), **context})
        ids = list(dict.fromkeys([*idea.gap_evidence_ids, *result.get("supporting_evidence_ids", [])]))
        return IdeaProposal.model_validate({
            **idea.model_dump(),
            "gap_evidence_ids": ids,
            "complaints": result.get("complaints", []),
            "missing_features": result.get("missing_features", []),
        })


class Skeptic(Agent):
    async def challenge(self, idea: Any, evidence: list[EvidenceItem]) -> list[dict[str, Any]]:
        result = await self._response("skeptic", {
            "idea": idea.model_dump(mode="json"),
            "evidence": [item.model_dump(mode="json") for item in evidence],
        })
        objections = result.get("objections", [])
        for objection in objections:
            if not isinstance(objection.get("claim"), str) or not objection.get("evidence_ids") or not isinstance(objection.get("quote"), str):
                raise ValueError("Skeptic objection needs claim, quote and evidence_ids")
        return objections
