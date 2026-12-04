from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, HTTPException

from libs.schemas import DiscoverRequest, DiscoverResponse
from services.ideation.clients import HttpDiscoverServices
from services.ideation.prompts import PromptRegistry
from services.ideation.replay import HostedPromptRunner
from services.ideation.workflow import DiscoverWorkflow

app = FastAPI(title="M8 ideation")


def load_max_rounds() -> int:
    path = Path(os.environ.get("IDEATION_CONFIG_PATH", "config/ideation.yaml"))
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        rounds = int(config["max_rounds"])
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=f"could not load debate cap from {path}") from exc
    if not 1 <= rounds <= 3:
        raise HTTPException(status_code=503, detail="max_rounds must be between 1 and 3")
    return rounds


def make_workflow() -> DiscoverWorkflow:
    return DiscoverWorkflow(
        HttpDiscoverServices(), PromptRegistry(os.environ.get("PROMPTS_DIR", "prompts")),
        HostedPromptRunner(), max_rounds=load_max_rounds(),
    )


@app.post("/discover", response_model=DiscoverResponse)
async def discover(request: DiscoverRequest) -> dict[str, Any]:
    result = await make_workflow().run(request.profile, request.niche_wish, run_id=request.run_id)
    return result.model_dump(mode="json")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    if load_max_rounds() < 1:
        raise HTTPException(status_code=503, detail="invalid debate cap")
    dependencies = [
        os.environ.get("ANALYST_BASE_URL", "http://analyst:8000"),
        os.environ.get("KB_BASE_URL", "http://kb:8000"),
        os.environ.get("CRITIC_BASE_URL", "http://critic:8000"),
        os.environ.get("ORCHESTRATOR_BASE_URL", "http://orchestrator:8000"),
        os.environ.get("AGENTOPS_BASE_URL", "http://agentops:8000"),
    ]
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            for base in dependencies:
                response = await client.get(f"{base.rstrip('/')}/health")
                response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"workflow dependency unavailable ({type(exc).__name__})") from exc
    return {"status": "ready"}
