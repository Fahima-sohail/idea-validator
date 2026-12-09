from __future__ import annotations

import os
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from libs.schemas.models import EvidenceItem, SearchRequest, SearchResponse
from services.kb.models import Card, CardChunk, CardSource
from services.kb.vector_store import EmbeddedVectorStore


class KnowledgeBase:
    def __init__(self, database_url: str, vector_path: str | Path, model_name: str,
                 cache_dir: str | Path, *, encoder=None, vector_store=None):
        self.engine = create_engine(database_url)
        self.vector_store = vector_store or EmbeddedVectorStore(vector_path, 384)
        self.model_name = model_name
        self.cache_dir = str(cache_dir)
        self.encoder = encoder

    def ping(self) -> None:
        with self.engine.connect() as connection:
            connection.execute(select(1))
        with self.vector_store.connect() as connection:
            connection.execute("SELECT count(*) FROM embeddings").fetchone()
        # Readiness means the configured embedder can actually serve a query.
        self._query_vector("readiness probe")

    def _query_vector(self, query: str):
        if self.encoder is None:
            self.encoder = TextEmbedding(model_name=self.model_name, cache_dir=self.cache_dir)
        return list(self.encoder.query_embed(query))[0]

    def search(self, request: SearchRequest) -> SearchResponse:
        query_parts = request.query.split()
        exact_ids = [part for part in query_parts if re.fullmatch(r"card_[0-9a-f]{24}#c\d+", part)]
        exact_lookup = bool(exact_ids and len(exact_ids) == len(query_parts))
        if exact_lookup:
            # Critic submits evidence IDs, not a semantic query. Resolve those directly so
            # an indexed chunk is not reported missing just because vector search ranks it out.
            ranks = {evidence_id: 1.0 for evidence_id in dict.fromkeys(exact_ids)}
        else:
            vector_ranked = self.vector_store.search_vector(self._query_vector(request.query), max(50, request.limit * 5))
            lexical_ranked = self.vector_store.search_text(request.query, max(50, request.limit * 5))
            ranks: dict[str, float] = {}
            for rank, (key, _) in enumerate(vector_ranked, start=1):
                ranks[key] = ranks.get(key, 0.0) + 1 / (60 + rank)
            for rank, (key, _) in enumerate(lexical_ranked, start=1):
                ranks[key] = ranks.get(key, 0.0) + 1 / (60 + rank)
        candidate_ids = list(ranks)
        with Session(self.engine) as db:
            rows = db.execute(
                select(CardChunk, Card, CardSource)
                .join(Card, Card.id == CardChunk.card_id)
                .outerjoin(CardSource, CardSource.card_id == Card.id)
                .where(CardChunk.id.in_(candidate_ids))
            ).all() if candidate_ids else []
            filtered = []
            for chunk, card, source in rows:
                source_name = source.platform if source is not None else chunk.source
                if request.source and source_name.casefold() != request.source.casefold():
                    continue
                if request.niche and (not card.niche or request.niche.casefold() not in card.niche.casefold()):
                    continue
                if request.date_from:
                    if card.published_at is None or card.published_at < date.fromisoformat(request.date_from[:10]):
                        continue
                if request.date_to:
                    if card.published_at is None or card.published_at > date.fromisoformat(request.date_to[:10]):
                        continue
                filtered.append((chunk, card, source, source_name))
            # A card may have more than one source link; return each evidence chunk once.
            by_chunk = {chunk.id: (chunk, card, source, source_name)
                        for chunk, card, source, source_name in filtered}
            filtered = list(by_chunk.values())
            filtered.sort(key=lambda value: (-ranks.get(value[0].id, 0.0), value[0].id))
            evidence = [EvidenceItem(
                    evidence_id=chunk.id, card_id=card.id, name=card.name, quote=chunk.text, source=source_name,
                    url=(source.url if source is not None else chunk.url or None),
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
            ) for chunk, card, source, source_name in filtered[:max(request.limit, len(exact_ids)) if exact_lookup else request.limit]]
            total_cards = db.scalar(select(func.count(Card.id))) or 0
            source_rows = db.execute(select(CardSource.platform, func.count(CardSource.id)).group_by(CardSource.platform)).all()
            source_counts = {str(key): int(count) for key, count in source_rows}
            checkpoint_rows = db.execute(
                select(CardChunk.source, func.count(func.distinct(CardChunk.card_id)))
                .outerjoin(CardSource, CardSource.card_id == CardChunk.card_id)
                .where(CardSource.id.is_(None))
                .group_by(CardChunk.source)
            ).all()
            for key, count in checkpoint_rows:
                source_counts[str(key)] = source_counts.get(str(key), 0) + int(count)
            latest = db.scalar(select(func.max(CardSource.fetched_at)))
        counts: dict[str, int] = {}
        for item in evidence:
            counts[item.source or "unknown"] = counts.get(item.source or "unknown", 0) + 1
        return SearchResponse(evidence=evidence,
                              freshness={"latest_fetched_at": latest.isoformat() if latest else None},
                              coverage={"total_cards": int(total_cards), "matched_evidence": len(evidence),
                                        "sources_in_results": counts,
                                        "cards_by_source": source_counts})


def from_env() -> KnowledgeBase:
    return KnowledgeBase(os.environ["DATABASE_URL"], os.getenv("VECTOR_DB_PATH", "data/vector_store/kb.sqlite3"),
                         os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"),
                         os.getenv("FASTEMBED_CACHE_PATH", ".cache/fastembed"))
