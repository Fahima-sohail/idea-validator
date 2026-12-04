from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from services.profile.routes import build_router
from services.profile.service import ProfileService

LOGGER = logging.getLogger("profile")


def create_app(service: ProfileService | None = None) -> FastAPI:
    profile_service = service or ProfileService.from_env()
    application = FastAPI(title="M2 Profile, Session and Cache")
    application.state.profile_service = profile_service
    application.include_router(build_router(profile_service))

    @application.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/ready")
    def ready() -> dict[str, str]:
        try:
            profile_service.ping()
        except Exception as exc:
            LOGGER.error("readiness_failed reason=%s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Postgres or Redis unavailable") from exc
        return {"status": "ready"}

    @application.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        counts = profile_service.metrics()
        return "\n".join(f"m2_cache_{name} {value}" for name, value in counts.items()) + "\n"

    return application


app = create_app()
