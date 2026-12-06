from __future__ import annotations

import hashlib
import json
import logging
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from libs.schemas.models import IdeaCard
from services.kb.models import Card, CardChunk, CardSource, IngestionRun
from services.kb.vector_store import EmbeddedVectorStore

LOGGER = logging.getLogger("ingestion")


def _card_id_for_url(url: str) -> str:
    """Canonical card key: card_ + first 24 hex chars of SHA-256(URL UTF-8)."""
    return f"card_{hashlib.sha256(url.encode('utf-8')).hexdigest()[:24]}"


def _card_source_id(source: str, url: str) -> str:
    return f"src_{hashlib.sha256((source + url).encode('utf-8')).hexdigest()[:24]}"


def _insert_card_do_nothing(db: Session, values: dict[str, Any]) -> bool:
    """Insert a card unless its primary-key id appeared after preflight dedupe."""
    dialect = db.bind.dialect.name
    if dialect == "postgresql":
        statement = postgresql_insert(Card).values(**values).on_conflict_do_nothing(index_elements=[Card.id])
    elif dialect == "sqlite":
        statement = sqlite_insert(Card).values(**values).on_conflict_do_nothing(index_elements=[Card.id])
    else:
        raise RuntimeError(f"card conflict-safe ingestion is unsupported for SQL dialect {dialect}")
    return db.execute(statement).rowcount == 1


def clean_text(text: str) -> str:
    text = re.sub(r"<script\b[^>]*>.*?</script\s*>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<style\b[^>]*>.*?</style\s*>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _normalized_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.casefold()).strip()


def _chunks(text: str, max_chars: int = 700, overlap: int = 80) -> list[str]:
    text = text.strip()
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        if end < len(text):
            sentence = text.rfind(". ", start, end)
            if sentence > start + max_chars // 2:
                end = sentence + 1
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _record(raw: dict[str, Any], source: str) -> dict[str, Any] | None:
    url = str(raw.get("url", "")).strip()
    raw_text = str(raw.get("text", ""))
    text = clean_text(raw_text)
    if not url or not text:
        return None
    name = clean_text(str(raw.get("name", "")))
    if not name:
        name = clean_text(raw_text.splitlines()[0] if raw_text.splitlines() else "").split(" | ", 1)[0][:180]
    normalized = _normalized_name(name)
    if not normalized:
        return None
    published: date | None = None
    value = raw.get("published_at")
    if value:
        try:
            published = date.fromisoformat(str(value)[:10])
        except ValueError:
            pass
    fetched = raw.get("fetched_at")
    try:
        fetched_at = datetime.fromisoformat(str(fetched).replace("Z", "+00:00")) if fetched else datetime.now(timezone.utc)
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=timezone.utc)
    except ValueError:
        fetched_at = datetime.now(timezone.utc)
    card_id = _card_id_for_url(url)
    niche_values = raw.get("niche_tags", [])
    niche = raw.get("niche") or (niche_values[0] if isinstance(niche_values, list) and niche_values else None)
    IdeaCard(id=card_id, name=name, summary=text[:500], niche_tags=niche_values if isinstance(niche_values, list) else [],
             source=source, url=url, published_at=published.isoformat() if published else None, text=text,
             stage=str(raw.get("stage", "unknown")))
    return {"id": card_id, "name": name, "normalized_name": normalized, "one_liner": text[:500],
            "full_text": text, "source": source, "url": url, "fetched_at": fetched_at,
            "published_at": published, "niche": niche, "stage": str(raw.get("stage", "unknown"))}


class IngestionPipeline:
    def __init__(self, database_url: str, vector_path: str | Path, model_name: str,
                 cache_dir: str | Path, *, encoder=None, vector_store=None):
        self.engine = create_engine(database_url)
        self.cache_dir = str(cache_dir)
        self.model_name = model_name
        self.encoder = encoder
        self.vector_store = vector_store or EmbeddedVectorStore(vector_path, 384)

    def _embed(self, texts: list[str]):
        if self.encoder is None:
            self.encoder = TextEmbedding(model_name=self.model_name, cache_dir=self.cache_dir)
        return list(self.encoder.embed(texts))

    def ingest_file(self, path: str | Path, source: str) -> dict[str, int]:
        started = datetime.now(timezone.utc)
        input_rows: list[dict[str, Any]] = []
        dropped = 0
        dropped_by_reason: dict[str, int] = defaultdict(int)

        def drop(reason: str, card_id: str | None = None) -> None:
            nonlocal dropped
            dropped += 1
            dropped_by_reason[reason] += 1
            LOGGER.info("ingestion_drop source=%s reason=%s card_id=%s", source, reason, card_id or "unknown")

        with Path(path).open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                try:
                    value = json.loads(line)
                    row = _record(value, source) if isinstance(value, dict) else None
                except (json.JSONDecodeError, TypeError, ValueError) as exc:
                    LOGGER.warning("ingestion_skip path=%s line=%d error=%s", path, line_number, type(exc).__name__)
                    row = None
                if row is None:
                    drop("invalid_or_empty_record")
                else:
                    input_rows.append(row)

        pending: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        seen_urls: set[str] = set()
        seen_ids: set[str] = set()
        with Session(self.engine) as db:
            for row in input_rows:
                card_id = row["id"]
                if card_id in seen_ids:
                    drop("card_id_duplicate_in_batch", card_id)
                    continue
                seen_ids.add(card_id)

                exists_id = db.scalar(select(Card.id).where(Card.id == card_id))
                if exists_id:
                    drop("card_id_exists", card_id)
                    continue
                exists_url = db.scalar(select(CardSource.id).where(CardSource.platform == source, CardSource.url == row["url"]))
                if exists_url:
                    drop("source_url_exists", card_id)
                    continue
                exists_name = db.scalar(select(Card.id).where(Card.normalized_name == row["normalized_name"]))
                if exists_name:
                    drop("normalized_name_exists", card_id)
                    continue
                if row["url"] in seen_urls:
                    drop("source_url_duplicate_in_batch", card_id)
                    continue
                if row["normalized_name"] in seen_names:
                    drop("normalized_name_duplicate_in_batch", card_id)
                    continue
                seen_urls.add(row["url"])
                seen_names.add(row["normalized_name"])
                row["chunks"] = _chunks(row["full_text"])
                if row["chunks"]:
                    pending.append(row)
                else:
                    drop("empty_chunks", card_id)

        parts = [part for row in pending for part in row["chunks"]]
        vectors = self._embed(parts) if parts else []
        vector_index = 0
        for row in pending:
            for index, part in enumerate(row["chunks"], start=1):
                self.vector_store.upsert(f"{row['id']}#c{index}", part, vectors[vector_index])
                vector_index += 1

        inserted_rows: list[dict[str, Any]] = []
        with Session(self.engine) as db:
            for row in pending:
                values = {
                    "id": row["id"], "name": row["name"], "normalized_name": row["normalized_name"],
                    "one_liner": row["one_liner"], "full_text": row["full_text"],
                    "published_at": row["published_at"], "niche": row.get("niche"), "stage": row["stage"],
                }
                if not _insert_card_do_nothing(db, values):
                    drop("card_id_conflict_at_insert", row["id"])
                    continue

                inserted_rows.append(row)
                db.add(CardSource(id=_card_source_id(source, row["url"]),
                                  card_id=row["id"], platform=source, url=row["url"], fetched_at=row["fetched_at"]))
                for index, part in enumerate(row["chunks"], start=1):
                    db.add(CardChunk(id=f"{row['id']}#c{index}", card_id=row["id"], chunk_no=index, text=part,
                                     source=source, url=row["url"], published_at=row["published_at"]))
            db.add(IngestionRun(run_id=f"ing_{hashlib.sha256((str(path)+started.isoformat()).encode()).hexdigest()[:24]}",
                                source=source, added=len(inserted_rows), dropped=dropped, started_at=started,
                                finished_at=datetime.now(timezone.utc)))
            db.commit()
        if dropped_by_reason:
            LOGGER.info("ingestion_drop_summary source=%s counts=%s", source, dict(sorted(dropped_by_reason.items())))
        return {"added": len(inserted_rows), "dropped": dropped}


def backfill_missing_chunks(pipeline: IngestionPipeline) -> dict[str, int]:
    """Index existing card text when exact source provenance exists but chunks do not."""
    missing_chunks = ~select(CardChunk.id).where(CardChunk.card_id == Card.id).exists()
    with Session(pipeline.engine) as db:
        rows = db.execute(
            select(Card, CardSource)
            .outerjoin(CardSource, CardSource.card_id == Card.id)
            .where(missing_chunks)
            .order_by(Card.id, CardSource.platform, CardSource.url)
        ).all()

    cards: dict[str, tuple[Card, CardSource | None]] = {}
    for card, source in rows:
        cards.setdefault(card.id, (card, source))
    without_source = sum(source is None for _card, source in cards.values())
    pending = [
        (card, source, _chunks(card.full_text))
        for card, source in cards.values()
        if source is not None and _chunks(card.full_text)
    ]
    parts = [part for _card, _source, chunks in pending for part in chunks]
    vectors = pipeline._embed(parts) if parts else []

    vector_index = 0
    with Session(pipeline.engine) as db:
        for card, source, chunks in pending:
            assert source is not None
            for index, part in enumerate(chunks, start=1):
                chunk_id = f"{card.id}#c{index}"
                pipeline.vector_store.upsert(chunk_id, part, vectors[vector_index])
                vector_index += 1
                db.add(CardChunk(id=chunk_id, card_id=card.id, chunk_no=index, text=part,
                                 source=source.platform, url=source.url, published_at=card.published_at))
        db.commit()

    return {
        "cards_indexed": len(pending),
        "chunks_indexed": len(parts),
        "cards_without_source": without_source,
    }
