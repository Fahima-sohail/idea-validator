from __future__ import annotations

import os
from typing import Any

from libs.schemas import IdeaCard, StudentProfile
from services.agentops.replay import load_records
from services.orchestrator.clients import HttpWorkflowServices
from services.orchestrator.core import ValidateWorkflow
from services.ideation.agents import Skeptic
from services.ideation.prompts import PromptRegistry
from services.ideation.replay import HostedPromptRunner


async def replay_run(*, run_id: str, replay_results: dict[str, Any], trace_dir: str | None = None) -> dict[str, Any]:
    records = load_records(run_id, trace_dir or os.environ.get("TRACE_DIR", "traces"))
    intake = next((row for row in records if isinstance(row.input, dict) and row.input.get("stage") == "intake" and row.input.get("idea")), None)
    if intake is None:
        raise ValueError("stored run has no intake record")
    idea = IdeaCard.model_validate(intake.input["idea"])
    profile = StudentProfile.model_validate(intake.input["profile"])
    workflow = ValidateWorkflow(
        HttpWorkflowServices(replay_results),
        skeptic=Skeptic(HostedPromptRunner(), PromptRegistry(os.environ.get("PROMPTS_DIR", "prompts"))),
    )
    result = await workflow.run(idea, profile, run_id=f"{run_id}_replay",
                                verdict_config=intake.input.get("verdict_config", {}))
    return result.__dict__
