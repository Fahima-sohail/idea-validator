from __future__ import annotations

import os
from collections import defaultdict, deque
from typing import Any

import httpx


class HttpWorkflowServices:
    """HTTP adapters for M6, M9, M11, M12 and M13; URLs are runtime settings."""

    def __init__(self, replay_results: dict[str, deque[Any]] | None = None):
        self.replay_mode = replay_results is not None
        self.replay_results = replay_results or {}

    def _replayed(self, tool: str) -> tuple[bool, Any]:
        queue = self.replay_results.get(tool)
        if queue:
            return True, queue.popleft()
        if self.replay_mode:
            raise KeyError(f"No recorded result for replay tool {tool}")
        return False, None

    async def _post(self, base_url: str, path: str, payload: dict[str, Any], *, timeout: float = 10) -> Any:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{base_url.rstrip('/')}{path}", json=payload)
            response.raise_for_status()
            return response.json()

    async def check_budget(self, run_id: str, *, pages: int, tokens: int, cost_usd: float, steps: int) -> bool:
        result = await self._post(os.environ.get("AGENTOPS_BASE_URL", "http://agentops:8000"), "/budget/check", {
            "run_id": run_id, "pages": pages, "tokens": tokens, "cost_usd": cost_usd, "steps": steps,
        })
        return bool(result.get("allowed"))

    async def trace(self, record: Any) -> Any:
        return await self._post(os.environ.get("AGENTOPS_BASE_URL", "http://agentops:8000"), "/trace", record.model_dump(mode="json"))

    async def retrieve_evidence(self, idea: Any) -> list[dict[str, Any]]:
        replayed, output = self._replayed("search_kb")
        if replayed:
            return output.get("evidence", output.get("items", [])) if isinstance(output, dict) else output
        result = await self._post(os.environ.get("KB_BASE_URL", "http://kb:8000"), "/search", {
            "query": " ".join(filter(None, [idea.name, idea.problem, idea.text])),
        })
        return result.get("evidence", result.get("items", []))

    async def validate(self, idea: Any, profile: Any, evidence: list[Any], *, run_id: str = "") -> dict[str, Any]:
        replayed, output = self._replayed("validate")
        if replayed:
            return output
        return await self._post(os.environ.get("VALIDATORS_BASE_URL", "http://validators:8000"), "/validate", {
            "idea": idea.model_dump(mode="json"), "profile": profile.model_dump(mode="json"),
            "evidence": [item.model_dump(mode="json") if hasattr(item, "model_dump") else item for item in evidence],
            "run_id": run_id,
        }, timeout=float(os.environ.get("ORCHESTRATOR_VALIDATE_TIMEOUT_SECONDS", "260")))

    async def verdict(self, validation: dict[str, Any], profile: Any, config: dict[str, Any],
                      objections: list[dict[str, Any]], *, idea_id: str = "",
                      run_id: str = "", version: int = 1) -> dict[str, Any]:
        return await self._post(os.environ.get("VERDICT_BASE_URL", "http://verdict:8000"), "/verdict", {
            "scores": validation.get("scores", []), "profile": profile.model_dump(mode="json"),
            "config": config, "challenges": objections,
            "gate_inputs": validation.get("features", {}),
            "idea_id": idea_id, "run_id": run_id, "version": version,
        })

    async def check_claims(self, request: dict[str, Any]) -> dict[str, Any]:
        replayed, output = self._replayed("check")
        if replayed:
            return output
        return await self._post(os.environ.get("CRITIC_BASE_URL", "http://critic:8000"), "/check", request)


def tape_from_records(records: list[Any]) -> dict[str, deque[Any]]:
    tape: dict[str, deque[Any]] = defaultdict(deque)
    for record in records:
        if record.tool in {"search_kb", "validate", "check"} and record.kind in {"tool_call", "llm_call"}:
            tape[record.tool].append(record.output)
    return dict(tape)
