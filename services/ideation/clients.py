from __future__ import annotations

import os
from typing import Any
from urllib.parse import quote

import httpx


class HttpDiscoverServices:
    def _base(self, variable: str, default: str) -> str:
        return os.environ.get(variable, default).rstrip("/")

    async def _get(self, base: str, path: str) -> Any:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(f"{base}{path}")
            response.raise_for_status()
            return response.json()

    async def _post(self, base: str, path: str, payload: dict[str, Any]) -> Any:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(f"{base}{path}", json=payload)
            response.raise_for_status()
            return response.json()

    @staticmethod
    def _items(body: Any, key: str) -> list[dict[str, Any]]:
        if isinstance(body, list):
            return body
        if isinstance(body, dict):
            value = body.get(key, body.get("items", []))
            return value if isinstance(value, list) else []
        return []

    async def check_budget(self, run_id: str, *, steps: int = 1) -> bool:
        response = await self._post(self._base("AGENTOPS_BASE_URL", "http://agentops:8000"), "/budget/check", {
            "run_id": run_id, "tokens": 0, "pages": 0, "steps": steps, "cost_usd": 0,
        })
        return bool(response.get("allowed"))

    async def trace(self, record: Any) -> Any:
        return await self._post(self._base("AGENTOPS_BASE_URL", "http://agentops:8000"), "/trace", record.model_dump(mode="json"))

    async def last_step_id(self, run_id: str) -> int:
        records = await self._get(self._base("AGENTOPS_BASE_URL", "http://agentops:8000"), f"/runs/{quote(run_id, safe='')}/trace")
        return max((int(item.get("step_id", 0)) for item in records), default=0)

    async def niches(self, _wish: str) -> list[dict[str, Any]]:
        body = await self._get(self._base("ANALYST_BASE_URL", "http://analyst:8000"), "/niches")
        return self._items(body, "niches")

    async def trends(self, _wish: str) -> list[dict[str, Any]]:
        body = await self._get(self._base("ANALYST_BASE_URL", "http://analyst:8000"), "/trends")
        return self._items(body, "trends")

    async def gaps(self, _wish: str) -> list[dict[str, Any]]:
        body = await self._get(self._base("ANALYST_BASE_URL", "http://analyst:8000"), "/gaps")
        return self._items(body, "gaps")

    async def search_evidence(self, query: str) -> list[dict[str, Any]]:
        body = await self._post(self._base("KB_BASE_URL", "http://kb:8000"), "/search", {"query": query})
        return self._items(body, "evidence")

    async def check_claims(self, request: dict[str, Any]) -> dict[str, Any]:
        return await self._post(self._base("CRITIC_BASE_URL", "http://critic:8000"), "/check", request)

    async def validate(self, idea: Any, profile: Any, run_id: str,
                       starting_step_id: int, parent_step: int | None) -> dict[str, Any]:
        return await self._post(self._base("ORCHESTRATOR_BASE_URL", "http://orchestrator:8000"), "/validate", {
            "idea": idea.model_dump(mode="json"), "profile": profile.model_dump(mode="json"),
            "run_id": run_id, "verdict_config": {},
            "starting_step_id": starting_step_id, "parent_step": parent_step,
        })
