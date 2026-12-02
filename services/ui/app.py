from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Idea Validator UI")
_root = Path(__file__).resolve().parent
app.mount("/assets", StaticFiles(directory=_root), name="assets")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(_root / "index.html")


@app.get("/app.js")
def javascript() -> FileResponse:
    return FileResponse(_root / "app.js", media_type="application/javascript")


@app.get("/runtime-config.json")
def runtime_config() -> dict[str, str]:
    # Read at request time so the container can receive API origin when it starts.
    return {"apiBaseUrl": os.environ.get("PUBLIC_API_BASE_URL", "").rstrip("/")}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready() -> dict[str, str]:
    if not (_root / "index.html").is_file() or not (_root / "app.js").is_file():
        from fastapi import HTTPException
        raise HTTPException(status_code=503, detail="UI assets unavailable")
    return {"status": "ready"}
