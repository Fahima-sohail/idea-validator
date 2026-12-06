from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException

from libs.schemas import VerdictRequest, VerdictResponse, WhatIfRequest, WhatIfResponse
from services.verdict.core import evaluate, what_would_make_go

app = FastAPI(title="M11 Verdict Engine")


def load_config() -> dict[str, Any]:
    path = Path(os.environ.get("VERDICT_CONFIG_PATH", "config/verdict.yaml"))
    try:
        with path.open(encoding="utf-8") as stream:
            config = yaml.safe_load(stream)
    except (OSError, yaml.YAMLError) as exc:
        raise RuntimeError(f"unable to load verdict config: {type(exc).__name__}") from exc
    if not isinstance(config, dict):
        raise RuntimeError("verdict config must be a YAML mapping")
    required = {"weights_by_goal", "T_go", "T_no", "floor"}
    if not required.issubset(config):
        raise RuntimeError(f"verdict config missing keys: {', '.join(sorted(required - config.keys()))}")
    if not float(config["T_no"]) < float(config["T_go"]):
        raise RuntimeError("T_no must be lower than T_go")
    if float(config["floor"]) < 0:
        raise RuntimeError("floor must be non-negative")
    return config


def evaluate_request(request: VerdictRequest | WhatIfRequest) -> dict[str, Any]:
    config = load_config()
    if request.config and request.config != config:
        raise HTTPException(status_code=422, detail="request config must match the configured YAML verdict rules")
    return evaluate(
        [item.model_dump(mode="json") for item in request.scores],
        request.profile.model_dump(mode="json"), config,
        gate_inputs=request.gate_inputs,
        challenges=request.challenges,
        idea_id=request.idea_id,
        run_id=request.run_id,
        version=request.version,
    )


@app.post("/verdict", response_model=VerdictResponse)
def verdict(request: VerdictRequest) -> dict[str, Any]:
    try:
        result = evaluate_request(request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if any(item.get("abstained") is True for item in request.model_dump(mode="json").get("scores", [])):
        result["what_would_make_go"] = []
        return result
    result["what_would_make_go"] = [
        proposal for proposal in [what_would_make_go(
            [item.model_dump(mode="json") for item in request.scores],
            request.profile.model_dump(mode="json"), load_config(),
            request.gate_inputs, request.challenges,
        )] if proposal is not None
    ]
    return result


@app.post("/whatif", response_model=WhatIfResponse)
def whatif(request: WhatIfRequest) -> dict[str, Any]:
    result = evaluate_request(request)
    proposal = what_would_make_go(
        [item.model_dump(mode="json") for item in request.scores],
        request.profile.model_dump(mode="json"), load_config(),
        request.gate_inputs, request.challenges,
    )
    return {
        "idea_id": request.idea_id,
        "run_id": request.run_id,
        "version": request.version,
        "current_verdict": result["verdict"],
        "what_would_make_go": [proposal] if proposal else [],
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    try:
        load_config()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "ready"}
