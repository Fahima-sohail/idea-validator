from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException

service = os.environ.get("STUB_SERVICE_NAME", "unimplemented")
app = FastAPI(title=f"{service} STUB")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "implementation": "STUB", "service": service}


@app.get("/ready")
def ready() -> None:
    raise HTTPException(status_code=503, detail=f"STUB: {service} has no implementation")
