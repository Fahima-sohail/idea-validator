from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from libs.schemas import RunBudgetCheckRequest, RunBudgetCheckResponse, TraceRecord
from services.agentops.budgets import BudgetLedger, BudgetLimits
from services.agentops.metrics import calculate_metrics
from services.agentops.storage import TraceStore

app = FastAPI(title="M13 AgenticOps core")
_store: TraceStore | None = None


def get_store() -> TraceStore:
    global _store
    if _store is None:
        try:
            _store = TraceStore.from_env()
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
    return _store


def load_limits() -> BudgetLimits:
    path = os.environ.get("AGENTOPS_CONFIG_PATH", "config/agentops.yaml")
    try:
        with open(path, encoding="utf-8") as config_file:
            values = yaml.safe_load(config_file) or {}
        return BudgetLimits.from_mapping(values["budgets"])
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=f"configure positive per-run caps in {path}") from exc


def traces_root() -> Path:
    return Path(os.environ.get("TRACE_DIR", "traces"))


@app.post("/trace")
def write_trace(record: TraceRecord) -> dict[str, Any]:
    if not record.ts:
        record = record.model_copy(update={"ts": datetime.now(UTC).isoformat()})
    try:
        path = get_store().append(record)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"trace persistence failed ({type(exc).__name__})") from exc
    return {"stored": True, "run_id": record.run_id, "step_id": record.step_id, "path": str(path)}


@app.get("/runs/{run_id}/trace", response_model=list[TraceRecord])
def read_trace(run_id: str) -> list[TraceRecord]:
    try:
        return TraceStore.read_from(traces_root(), run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/budget/check", response_model=RunBudgetCheckResponse)
def check_budget(request: RunBudgetCheckRequest) -> dict[str, Any]:
    limits = load_limits()
    try:
        records = TraceStore.read_from(traces_root(), request.run_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    usage = {
        "tokens": sum(item.tokens_in + item.tokens_out for item in records),
        "pages": sum(item.pages for item in records),
        "steps": len(records),
        "cost_usd": sum(item.cost_usd for item in records),
    }
    result = BudgetLedger(limits, usage).check(
        tokens=request.tokens, pages=request.pages, steps=request.steps, cost_usd=request.cost_usd
    )
    return {"allowed": result.allowed, "exceeded": list(result.exceeded),
            "usage": result.usage, "limits": limits.__dict__}


@app.get("/metrics")
def metrics() -> dict[str, Any]:
    records = []
    root = traces_root()
    for path in root.glob("*.jsonl") if root.exists() else []:
        try:
            records.extend(TraceStore.read_from(root, path.stem))
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"could not read trace file ({type(exc).__name__})") from exc
    return calculate_metrics(records)


@app.get("/evaluation")
def evaluation() -> dict[str, Any]:
    path = os.environ.get("AGENTOPS_EVALUATION_REPORT_PATH")
    if not path:
        return {"evaluation_status": "PENDING",
                "detail": "No evaluation report is configured; this does not mean zero performance."}
    try:
        with open(path, encoding="utf-8") as report_file:
            report = json.load(report_file)
    except FileNotFoundError:
        return {"evaluation_status": "PENDING",
                "detail": "The configured evaluation report file is not present yet."}
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail=f"evaluation report unavailable ({type(exc).__name__})") from exc
    if not isinstance(report, dict):
        raise HTTPException(status_code=503, detail="evaluation report must contain a JSON object")
    return report


@app.get("/dashboard", response_class=FileResponse)
def dashboard() -> FileResponse:
    return FileResponse(Path(__file__).with_name("dashboard.html"), media_type="text/html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    load_limits()
    try:
        get_store().ping()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"database unavailable ({type(exc).__name__})") from exc
    return {"status": "ready"}
