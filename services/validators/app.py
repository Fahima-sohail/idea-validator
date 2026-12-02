from __future__ import annotations

import os
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException

from libs.schemas import EvidenceItem, ScoreRequest, ValidationRequest, ValidationResponse
from services.validators.core import FEATURES, collect_scores

app = FastAPI(title="M9 validators")


async def search_kb(idea: str) -> list[dict[str, Any]]:
    base = os.environ.get("KB_BASE_URL", "http://kb:8000").rstrip("/")
    timeout = float(os.environ.get("KB_TIMEOUT_SECONDS", "8"))
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(f"{base}/search", json={"query": idea})
        response.raise_for_status()
        body = response.json()
    return body.get("evidence", body.get("items", []))


async def score_dimension(dimension: str, idea: Any, evidence: list[dict[str, Any]], features: dict[str, Any]) -> dict[str, Any]:
    base = os.environ.get("SCORER_BASE_URL", "http://scorer:8000").rstrip("/")
    rubric_path = os.path.join(os.environ.get("RUBRICS_DIR", "rubrics"), f"{dimension}@v1.yaml")
    # Load the checked-in versioned rubric as data; PyYAML is pinned in this service.
    import yaml
    with open(rubric_path, encoding="utf-8") as rubric_file:
        rubric = yaml.safe_load(rubric_file)
    payload = ScoreRequest(
        rubric=rubric,
        idea=idea,
        evidence=[EvidenceItem.model_validate(item) for item in evidence],
        computed_features=features,
    )
    async with httpx.AsyncClient(timeout=35) as client:
        response = await client.post(f"{base}/score", json=payload.model_dump(mode="json"))
        response.raise_for_status()
        return response.json()


@app.post("/validate", response_model=ValidationResponse)
async def validate(request: ValidationRequest) -> dict[str, Any]:
    if request.evidence is not None:
        evidence = [item.model_dump() for item in request.evidence]
    else:
        try:
            evidence = await search_kb(" ".join(filter(None, [request.idea.name, request.idea.text, request.idea.problem])))
        except httpx.TimeoutException:
            evidence = []
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"knowledge base unavailable ({type(exc).__name__})") from exc
    evidence = [EvidenceItem.model_validate(item).model_dump() for item in evidence]
    features = FEATURES.compute(evidence, request.idea.text, request.profile.model_dump())
    async def scorer(dimension: str, found: list[dict[str, Any]], feature_values: dict[str, Any]) -> dict[str, Any]:
        return await score_dimension(dimension, request.idea, found, feature_values)
    # Five scorer groups run concurrently. The competition scorer owns both related dimensions.
    scores = await collect_scores(evidence, features, scorer)
    return {"scores": scores, "evidence": evidence, "features": features}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}
