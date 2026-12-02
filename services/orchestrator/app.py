from __future__ import annotations

import os

import httpx
from fastapi import FastAPI, HTTPException

from libs.schemas import ValidateRunRequest, ValidateRunResponse, ValidateVersion2Request
from services.orchestrator.clients import HttpWorkflowServices
from services.orchestrator.core import ValidateWorkflow
from services.ideation.agents import Skeptic
from services.ideation.prompts import PromptRegistry
from services.ideation.replay import HostedPromptRunner

app = FastAPI(title="M3 orchestrator")
workflow = ValidateWorkflow(
    HttpWorkflowServices(),
    skeptic=Skeptic(HostedPromptRunner(), PromptRegistry("prompts")),
)


@app.post("/validate", response_model=ValidateRunResponse)
async def validate(request: ValidateRunRequest) -> dict:
    result = await workflow.run(
        request.idea, request.profile, run_id=request.run_id,
        questions=[question.model_dump() for question in request.questions],
        verdict_config=request.verdict_config,
        starting_step_id=request.starting_step_id, parent_step=request.parent_step,
    )
    return result.__dict__


@app.post("/validate/version2", response_model=ValidateRunResponse)
async def validate_version2(request: ValidateVersion2Request) -> dict:
    result = await workflow.run_version2(
        request.previous_run_id, request.idea, request.profile,
        set(request.changed_fields), verdict_config=request.verdict_config,
    )
    return result.__dict__


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    dependencies = {
        "M6": os.environ.get("KB_BASE_URL", "http://kb:8000"),
        "M9": os.environ.get("VALIDATORS_BASE_URL", "http://validators:8000"),
        "M11": os.environ.get("VERDICT_BASE_URL", "http://verdict:8000"),
        "M12": os.environ.get("CRITIC_BASE_URL", "http://critic:8000"),
        "M13": os.environ.get("AGENTOPS_BASE_URL", "http://agentops:8000"),
    }
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            for base in dependencies.values():
                response = await client.get(f"{base.rstrip('/')}/health")
                response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"workflow dependency unavailable ({type(exc).__name__})") from exc
    return {"status": "ready"}
