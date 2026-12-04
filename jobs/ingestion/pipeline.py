from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from fastembed import TextEmbedding
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from libs.schemas.models import IdeaCard
from services.kb.models import Card, CardChunk, CardSource, IngestionRun
from services.kb.vector_store import EmbeddedVectorStore

LOGGER = logging.getLogger("ingestion")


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
    digest = hashlib.sha256(url.encode()).hexdigest()[:24]
    niche_values = raw.get("niche_tags", [])
    niche = raw.get("niche") or (niche_values[0] if isinstance(niche_values, list) and niche_values else None)
    IdeaCard(id=f"card_{digest}", name=name, summary=text[:500], niche_tags=niche_values if isinstance(niche_values, list) else [],
             source=source, url=url, published_at=published.isoformat() if published else None, text=text,
             stage=str(raw.get("stage", "unknown")))
    return {"id": f"card_{digest}", "name": name, "normalized_name": normalized, "one_liner": text[:500],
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
        with Path(path).open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                try:
                    value = json.loads(line)
                    row = _record(value, source) if isinstance(value, dict) else None
                except (json.JSONDecodeError, TypeError, ValueError) as exc:
                    LOGGER.warning("ingestion_skip path=%s line=%d error=%s", path, line_number, type(exc).__name__)
                    row = None
                if row is None:
                    dropped += 1
                else:
                    input_rows.append(row)

        pending: list[dict[str, Any]] = []
        seen_names: set[str] = set()
        seen_urls: set[str] = set()
        with Session(self.engine) as db:
            for row in input_rows:
                exists_url = db.scalar(select(CardSource.id).where(CardSource.platform == source, CardSource.url == row["url"]))
                exists_name = db.scalar(select(Card.id).where(Card.normalized_name == row["normalized_name"]))
                if exists_url or exists_name or row["url"] in seen_urls or row["normalized_name"] in seen_names:
                    dropped += 1
                    continue
                seen_urls.add(row["url"])
                seen_names.add(row["normalized_name"])
                row["chunks"] = _chunks(row["full_text"])
                if row["chunks"]:
                    pending.append(row)
                else:
                    dropped += 1

        parts = [part for row in pending for part in row["chunks"]]
        vectors = self._embed(parts) if parts else []
        vector_index = 0
        for row in pending:
            for index, part in enumerate(row["chunks"], start=1):
                self.vector_store.upsert(f"{row['id']}#c{index}", part, vectors[vector_index])
                vector_index += 1

        added = len(pending)
        with Session(self.engine) as db:
            for row in pending:
                db.add(Card(id=row["id"], name=row["name"], normalized_name=row["normalized_name"],
                            one_liner=row["one_liner"], full_text=row["full_text"], published_at=row["published_at"],
                            niche=row.get("niche"), stage=row["stage"]))
                db.add(CardSource(id=f"src_{hashlib.sha256((source + row['url']).encode()).hexdigest()[:24]}",
                                  card_id=row["id"], platform=source, url=row["url"], fetched_at=row["fetched_at"]))
                for index, part in enumerate(row["chunks"], start=1):
                    db.add(CardChunk(id=f"{row['id']}#c{index}", card_id=row["id"], chunk_no=index, text=part,
                                     source=source, url=row["url"], published_at=row["published_at"]))
            db.add(IngestionRun(run_id=f"ing_{hashlib.sha256((str(path)+started.isoformat()).encode()).hexdigest()[:24]}",
                                source=source, added=added, dropped=dropped, started_at=started,
                                finished_at=datetime.now(timezone.utc)))
            db.commit()
        return {"added": added, "dropped": dropped}
