from __future__ import annotations

import os
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from libs.schemas import (
    ApprovalDecisionRequest, ApprovalDecisionResponse, BudgetCheckRequest,
    BudgetCheckResponse, CheckRequest, CheckResponse, ClaimResult,
    CriticInputRequest, CriticInputResponse, IdeaCard,
)
from services.critic.approvals import ApprovalGate
from services.critic.guardrails import claim_terms_supported, injection_detected, input_rail, quote_matches

app = FastAPI(title="M12 critic")
approval_gate = ApprovalGate()


def load_config() -> dict[str, Any]:
    path = os.environ.get("CRITIC_CONFIG_PATH", "config/critic.yaml")
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


async def fetch_evidence(evidence_ids: list[str]) -> dict[str, dict[str, Any]]:
    """M6 adapter: exact ids are searched through its POST /search contract."""
    base = os.environ.get("KB_BASE_URL", "http://kb:8000").rstrip("/")
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.post(f"{base}/search", json={"query": " ".join(evidence_ids)})
        response.raise_for_status()
        body = response.json()
    items = body.get("evidence", body.get("items", []))
    return {item["evidence_id"]: item for item in items if item.get("evidence_id") in evidence_ids}


def check_claim(claim: Any, evidence: dict[str, dict[str, Any]]) -> ClaimResult:
    cited = [evidence.get(item) for item in claim.evidence_ids]
    exists = bool(cited) and all(item is not None for item in cited)
    matches = exists and all(quote_matches(claim.quote, str(item.get("quote", ""))) for item in cited if item)
    claim_matches = exists and all(claim_terms_supported(claim.claim, str(item.get("quote", ""))) for item in cited if item)
    poisoned = any(injection_detected(str(item.get("quote", ""))) for item in cited if item)
    supported = bool(exists and matches and claim_matches)
    reason = (
        "all cited evidence IDs exist, contain the supplied quote, and include the claim's key terms"
        if supported else
        "one or more cited evidence ids do not exist" if not exists else
        "quoted text did not match every cited evidence item" if not matches else
        "the cited text does not support all key terms in the claim"
    )
    if poisoned:
        reason += "; injection-like text was detected and treated as data"
    return ClaimResult(claim=claim.claim, supported=supported, reason=reason, injection_detected=poisoned)


@app.post("/check", response_model=CheckResponse)
async def check(request: CheckRequest) -> dict[str, Any]:
    ids = sorted({item for claim in request.claims for item in claim.evidence_ids})
    try:
        evidence = await fetch_evidence(ids) if ids else {}
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"knowledge base unavailable ({type(exc).__name__})") from exc
    results = []
    for claim in request.claims:
        results.append(check_claim(claim, evidence))
    return {"claims": results}


@app.post("/input/check", response_model=CriticInputResponse)
def check_input(request: CriticInputRequest) -> dict[str, Any]:
    try:
        idea = IdeaCard.model_validate(request.idea).model_dump()
    except ValidationError as exc:
        return {"accepted": False, "reasons": ["idea schema validation failed"], "schema_errors": exc.errors(include_input=False)}
    accepted, reasons = input_rail(idea, load_config())
    return {"accepted": accepted, "reasons": reasons}


@app.post("/budget/check", response_model=BudgetCheckResponse)
def check_budget(request: BudgetCheckRequest) -> dict[str, Any]:
    approval = approval_gate.check(request.action, request.estimated, request.limit)
    if approval is None:
        return {"allowed": True, "approval_id": None, "decision": "not_required"}
    return {"allowed": False, "approval_id": approval.id, "decision": approval.decision}


@app.post("/approval/{approval_id}/decision", response_model=ApprovalDecisionResponse)
def decide(approval_id: str, request: ApprovalDecisionRequest) -> dict[str, Any]:
    approval = approval_gate.decide(approval_id, request.decision)
    if approval is None:
        raise HTTPException(status_code=404, detail="approval not found")
    return {"approval_id": approval.id, "decision": approval.decision, "allowed": approval.decision == "approved"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready"}
