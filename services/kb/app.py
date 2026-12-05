from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse

from libs.schemas.models import SearchRequest, SearchResponse
from services.kb.service import KnowledgeBase, from_env

LOGGER = logging.getLogger("kb")


def create_app(kb: KnowledgeBase | None = None) -> FastAPI:
    knowledge_base = kb or from_env()
    app = FastAPI(title="M6 Knowledge Base")
    app.state.kb = knowledge_base

    @app.post("/search", response_model=SearchResponse)
    def search(request: SearchRequest) -> SearchResponse:
        try:
            return knowledge_base.search(request)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready")
    def ready() -> dict[str, str]:
        try:
            knowledge_base.ping()
        except Exception as exc:
            LOGGER.error("readiness_failed reason=%s", type(exc).__name__)
            raise HTTPException(status_code=503, detail="Postgres or embedded vector store unavailable") from exc
        return {"status": "ready"}

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics() -> str:
        return "kb_search_requests_total 0\n"

    return app


app = create_app()
