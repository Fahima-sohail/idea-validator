from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from libs.schemas import DiscoverRequest, IdeaCard, StudentProfile, UserAuthRequest, UserCreateRequest, ValidateRunRequest


RegisterRequest = UserCreateRequest


LoginRequest = UserAuthRequest


class ChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(min_length=1)
    quote: str = Field(min_length=1, max_length=4000)


class WhatIfRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    change: str = Field(min_length=1, max_length=2000)
    idea: IdeaCard
    profile: StudentProfile
    previous_run_id: str | None = None
    changed_fields: list[str] = Field(default_factory=list)


class AnswerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=2000)


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str


app = FastAPI(title="M1 Gateway")
_cors_origins = [
    origin.strip()
    for origin in os.environ.get(
        "GATEWAY_CORS_ORIGINS",
        "http://localhost:18080,http://127.0.0.1:18080",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
_run_results: dict[str, dict[str, Any]] = {}
_users_by_token: dict[str, str] = {}
_rate_events: dict[str, deque[float]] = defaultdict(deque)
_metrics: dict[str, int] = defaultdict(int)
_rate_limit = int(os.environ.get("GATEWAY_RATE_LIMIT_PER_MINUTE", "60"))


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _jwt(user_id: str) -> str:
    secret = os.environ.get("JWT_SECRET")
    if not secret:
        # Ephemeral local secret: tokens expire on process restart. Configure JWT_SECRET for deployment.
        secret = app.state.ephemeral_secret
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    payload = _b64(json.dumps({"sub": user_id, "exp": int(time.time()) + 3600}, separators=(",", ":")).encode())
    signature = _b64(hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{signature}"


def _user_id_from_token(token: str) -> str:
    try:
        header, payload, signature = token.split(".")
        secret = os.environ.get("JWT_SECRET") or app.state.ephemeral_secret
        expected = _b64(hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            raise ValueError("signature")
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if int(claims["exp"]) < time.time():
            raise ValueError("expired")
        return str(claims["sub"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=401, detail="invalid or expired bearer token") from exc


def current_user(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="bearer token required")
    return _user_id_from_token(authorization[7:])


@app.middleware("http")
async def rate_limit(request: Request, call_next):
    now = time.monotonic()
    key = request.client.host if request.client else "unknown"
    events = _rate_events[key]
    while events and now - events[0] >= 60:
        events.popleft()
    if len(events) >= max(1, _rate_limit):
        _metrics["rate_limited"] += 1
        return fastapi_json(429, {"detail": "rate limit exceeded"})
    events.append(now)
    return await call_next(request)


def fastapi_json(status: int, body: dict[str, Any]):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=status, content=body)


@app.on_event("startup")
def startup() -> None:
    app.state.ephemeral_secret = secrets.token_urlsafe(32)


async def _profile(user_id: str) -> dict[str, Any] | None:
    try:
        result = await _profile_request("GET", f"/profiles/{user_id}")
    except HTTPException as exc:
        if exc.status_code == 404:
            return None
        raise
    return result["profile"]


async def _profile_request(method: str, path: str, body: Any = None) -> Any:
    base = os.environ.get("PROFILE_BASE_URL", "http://profile:8000").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.request(method, f"{base}{path}", json=body)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"M2 profile service unavailable ({type(exc).__name__})") from exc
    if response.is_error:
        try:
            detail = response.json().get("detail", "M2 request failed")
        except ValueError:
            detail = "M2 request failed"
        raise HTTPException(status_code=response.status_code, detail=detail)
    return response.json() if response.content else {}


async def _request(service_env: str, default: str, path: str, method: str = "GET", body: Any = None,
                   timeout: float = 20) -> Any:
    base = os.environ.get(service_env, default).rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.request(method, f"{base}{path}", json=body)
            response.raise_for_status()
            return response.json() if response.content else {}
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"{service_env} unavailable ({type(exc).__name__})") from exc


@app.post("/auth/register", status_code=201)
async def register(request: RegisterRequest) -> dict[str, str]:
    user = await _profile_request("POST", "/users", request.model_dump(mode="json"))
    return {"access_token": _jwt(user["id"]), "token_type": "bearer"}


@app.post("/auth/login")
async def login(request: LoginRequest) -> dict[str, str]:
    user = await _profile_request("POST", "/users/authenticate", request.model_dump(mode="json"))
    return {"access_token": _jwt(user["id"]), "token_type": "bearer"}


@app.get("/profile")
async def get_profile(user_id: str = Depends(current_user)) -> dict[str, Any]:
    profile = await _profile(user_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="profile not set")
    return profile


@app.put("/profile")
async def put_profile(profile: StudentProfile, user_id: str = Depends(current_user)) -> dict[str, Any]:
    body = profile.model_copy(update={"user_id": user_id}).model_dump(mode="json")
    result = await _profile_request("PUT", f"/profiles/{user_id}", body)
    return result["profile"]


@app.post("/discover")
async def discover(request: DiscoverRequest, user_id: str = Depends(current_user)) -> dict[str, Any]:
    profile = await _profile(user_id)
    if profile is None:
        raise HTTPException(status_code=409, detail="save a profile before Discover")
    result = await _request(
        "IDEATION_BASE_URL", "http://ideation:8000", "/discover", "POST",
        {**request.model_dump(mode="json"), "profile": profile},
        timeout=float(os.environ.get("GATEWAY_DISCOVER_TIMEOUT_SECONDS", "300")),
    )
    _run_results[result["run_id"]] = {"kind": "discover", **result}
    return result


@app.post("/validate")
async def validate(request: ValidateRunRequest, user_id: str = Depends(current_user)) -> dict[str, Any]:
    profile = await _profile(user_id)
    if profile is None:
        raise HTTPException(status_code=409, detail="save a profile before Validate")
    body = request.model_copy(update={"profile": StudentProfile.model_validate(profile)}).model_dump(mode="json")
    result = await _request(
        "ORCHESTRATOR_BASE_URL", "http://orchestrator:8000", "/validate", "POST", body,
        timeout=float(os.environ.get("GATEWAY_VALIDATE_TIMEOUT_SECONDS", "270")),
    )
    _run_results[result["run_id"]] = {"kind": "validate", **result}
    return result


@app.get("/runs/{run_id}")
async def run_status(run_id: str, email: str = Depends(current_user)) -> dict[str, Any]:
    if run_id in _run_results:
        return _run_results[run_id]
    records = await _request("AGENTOPS_BASE_URL", "http://agentops:8000", f"/runs/{run_id}/trace")
    return {"run_id": run_id, "status": "unknown", "trace": records}


@app.get("/runs/{run_id}/events")
async def run_events(run_id: str, request: Request, access_token: str | None = None) -> StreamingResponse:
    authorization = request.headers.get("authorization", "")
    token = authorization[7:] if authorization.startswith("Bearer ") else access_token
    if not token:
        raise HTTPException(status_code=401, detail="bearer token required")
    _user_id_from_token(token)
    async def events():
        cursor = 0
        for _ in range(60):
            try:
                records = await _request("AGENTOPS_BASE_URL", "http://agentops:8000", f"/runs/{run_id}/trace")
            except HTTPException:
                records = []
            for record in records[cursor:]:
                yield f"data: {json.dumps(record, separators=(',', ':'))}\n\n"
            cursor = len(records)
            result = _run_results.get(run_id)
            if result and result.get("status") in {"complete", "failed", "awaiting_approval", "awaiting_clarification"}:
                yield f"event: status\ndata: {json.dumps(result)}\n\n"
                return
            yield ": keep-alive\n\n"
            await asyncio.sleep(1)
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.post("/runs/{run_id}/answer")
async def answer(run_id: str, request: AnswerRequest, email: str = Depends(current_user)) -> dict[str, Any]:
    del email
    if run_id not in _run_results:
        raise HTTPException(status_code=404, detail="run not found in this gateway process")
    # STUB: Guide §3 has no M3 answer-resume request contract.
    raise HTTPException(status_code=501, detail="M3 answer-resume interface is not defined in Guide §3")


@app.post("/runs/{run_id}/approve")
async def approve(run_id: str, request: ApprovalRequest, email: str = Depends(current_user)) -> dict[str, Any]:
    del email
    if request.decision not in {"approved", "declined"}:
        raise HTTPException(status_code=422, detail="decision must be approved or declined")
    # STUB: M3 approval resume contract is not defined in the available interfaces.
    raise HTTPException(status_code=501, detail="approval resume requires the M3 approval interface")


@app.post("/ideas/{idea_id}/challenge")
async def challenge(idea_id: str, request: ChallengeRequest, email: str = Depends(current_user)) -> dict[str, Any]:
    del idea_id, email
    return await _request("CRITIC_BASE_URL", "http://critic:8000", "/check", "POST", {"claims": [request.model_dump()]})


@app.post("/ideas/{idea_id}/whatif")
async def whatif(idea_id: str, request: WhatIfRequest, email: str = Depends(current_user)) -> dict[str, Any]:
    del idea_id, email
    if not request.previous_run_id:
        raise HTTPException(status_code=409, detail="a completed run id is required to apply a version-2 change")
    changed_idea = request.idea.model_copy(update={
        "summary": request.change,
        "text": "\n".join(filter(None, [request.change, request.idea.problem])),
    })
    body = {
        "previous_run_id": request.previous_run_id,
        "idea": changed_idea.model_dump(mode="json"),
        "profile": request.profile.model_dump(mode="json"),
        "changed_fields": request.changed_fields or ["idea"],
    }
    result = await _request("ORCHESTRATOR_BASE_URL", "http://orchestrator:8000", "/validate/version2", "POST", body)
    _run_results[result["run_id"]] = {"kind": "validate", **result}
    return result


@app.get("/ideas")
def ideas(email: str = Depends(current_user)) -> list[dict[str, Any]]:
    del email
    return [result for result in _run_results.values() if result.get("kind") in {"discover", "validate"}]


@app.get("/ideas/{idea_id}/versions")
def idea_versions(idea_id: str, email: str = Depends(current_user)) -> dict[str, Any]:
    del email
    # STUB: awaiting M2 idea/version repository.
    raise HTTPException(status_code=501, detail=f"M2 idea version repository unavailable for {idea_id}")


@app.get("/compare")
def compare(left: str, right: str, email: str = Depends(current_user)) -> dict[str, Any]:
    del email
    # STUB: awaiting M2 history and M11 score response contracts.
    raise HTTPException(status_code=501, detail="comparison requires M2 idea history and M11 scores")


@app.get("/metrics")
def metrics() -> dict[str, int]:
    return {"requests_limited_total": _metrics["rate_limited"]}


@app.get("/runtime-config.json")
def runtime_config() -> dict[str, str]:
    # Blank means same-origin; deployment may inject a gateway URL at container start.
    return {"apiBaseUrl": os.environ.get("PUBLIC_API_BASE_URL", "").rstrip("/")}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
async def ready() -> dict[str, str]:
    try:
        await _profile_request("GET", "/ready")
    except HTTPException as exc:
        raise HTTPException(status_code=503, detail="M2 profile service unavailable") from exc
    return {"status": "ready"}
