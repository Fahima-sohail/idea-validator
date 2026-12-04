from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from libs.schemas import FetchRequest, FetchResponse
from services.tools.core import ToolError, ToolLayer

app = FastAPI(title="M5 Controlled Tool Layer")


def load_config() -> dict[str, Any]:
    path = Path(os.environ.get("TOOL_CONFIG_PATH", "config/tools.yaml"))
    try:
        with path.open(encoding="utf-8") as stream:
            data = yaml.safe_load(stream)
    except (OSError, yaml.YAMLError) as exc:
        raise RuntimeError(f"unable to load M5 config ({type(exc).__name__})") from exc
    if not isinstance(data, dict):
        raise RuntimeError("M5 config must be a YAML mapping")
    domains = data.get("allowed_domains")
    if not isinstance(domains, list) or not domains:
        raise RuntimeError("M5 config must define allowed_domains")
    for domain in domains:
        if domain not in data.get("rate_limits", {}):
            raise RuntimeError(f"M5 config has no rate limit for {domain}")
    if int(data.get("per_run_page_budget", 0)) < 1:
        raise RuntimeError("M5 config requires a positive per-run page budget")
    if float(data.get("cache_ttl_seconds", 0)) <= 0:
        raise RuntimeError("M5 config requires a positive cache TTL")
    return data


def _build_layer() -> ToolLayer:
    return ToolLayer(load_config(), cache_dir=os.environ.get("TOOL_CACHE_DIR", "data/cache/tools"))


tool_layer = _build_layer()


@app.post("/fetch", response_model=FetchResponse)
async def fetch(request: FetchRequest) -> dict[str, Any]:
    try:
        return await tool_layer.fetch(request.model_dump(mode="json"))
    except ToolError as exc:
        headers = {"Retry-After": exc.retry_after} if getattr(exc, "retry_after", None) else None
        raise HTTPException(status_code=exc.status_code, detail=str(exc), headers=headers) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    try:
        config = load_config()
        cache_dir = Path(os.environ.get("TOOL_CACHE_DIR", "data/cache/tools"))
        cache_dir.mkdir(parents=True, exist_ok=True)
        if not config.get("allowed_domains"):
            raise RuntimeError("M5 allowed-domain list is empty")
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "ready"}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    counts = tool_layer.metrics()
    return "\n".join(
        f"# TYPE tools_{name} counter\ntools_{name} {value}"
        for name, value in counts.items()
    ) + "\n"
