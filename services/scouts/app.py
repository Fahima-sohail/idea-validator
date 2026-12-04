from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException

from services.scouts.core import load_config

app = FastAPI(title="M4 Scouts")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    try:
        load_config(os.environ.get("SCOUTS_CONFIG_PATH", "config/scouts.yaml"))
        if not os.environ.get("M5_BASE_URL", "http://tools:8000"):
            raise RuntimeError("M5_BASE_URL is required")
    except (OSError, RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"status": "ready"}
