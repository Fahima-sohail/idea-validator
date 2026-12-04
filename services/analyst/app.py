from __future__ import annotations

import logging
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from libs.schemas import NicheGapRecord, NicheRecord, NicheTrendRecord
from services.analyst.analyst import NicheAnalyst, load_config

LOGGER = logging.getLogger("analyst")


def create_app(analyst: NicheAnalyst | None = None) -> FastAPI:
    service = analyst or NicheAnalyst(
        os.environ["DATABASE_URL"],
        load_config(os.getenv("ANALYST_CONFIG_PATH", "config/analyst.yaml")),
    )
    app = FastAPI(title="M7 Niche and Trend Analyst")
    app.state.analyst = service

    def current():
        try:
            return service.refresh()
        except Exception as exc:
            LOGGER.exception("analyst_refresh_failed reason=%s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="knowledge base unavailable") from exc

    @app.get("/niches", response_model=list[NicheRecord])
    def niches():
        return current()["niches"]

    @app.get("/trends", response_model=list[NicheTrendRecord])
    def trends():
        return current()["trends"]

    @app.get("/gaps", response_model=list[NicheGapRecord])
    def gaps():
        return current()["gaps"]

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        try:
            service.ping()
        except Exception as exc:
            LOGGER.error("readiness_failed reason=%s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Postgres unavailable") from exc
        return {"status": "ready"}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics():
        try:
            coverage = service.refresh()["coverage"]
        except Exception as exc:
            LOGGER.error("metrics_failed reason=%s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="knowledge base unavailable") from exc
        return (f"analyst_cards_total {coverage['cards']}\n"
                f"analyst_cards_missing_published_at {coverage['missing_published_at']}\n"
                f"analyst_cards_missing_published_at_share {coverage['missing_published_at_share']}\n")

    return app


app = create_app()
