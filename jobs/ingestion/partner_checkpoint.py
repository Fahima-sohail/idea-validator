"""Index exact evidence excerpts from the partner's fine-tuning checkpoint.

The checkpoint intentionally does not contain original source URLs. Imported
chunks keep their original card/evidence IDs and are labeled partner_checkpoint;
this must not be presented as the complete, URL-backed M6 corpus.
"""
from __future__ import annotations

import json
import os
import re
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastembed import TextEmbedding
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from services.kb.models import Card, CardChunk, CardSource, IngestionRun
from services.kb.vector_store import EmbeddedVectorStore

SOURCE = "partner_checkpoint"


def _normalized_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.casefold()).strip()


def read_checkpoint(path: str | Path) -> list[dict[str, object]]:
    cards: OrderedDict[str, dict[str, object]] = OrderedDict()
    with Path(path).open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, start=1):
            row = json.loads(line)
            if row.get("draft_status") != "DRAFT":
                continue
            card_id = str(row.get("source_card_id") or "")
            idea_id = str(row.get("idea_id") or "")
            name = str(row.get("idea_name") or "").strip()
            if not card_id or card_id != idea_id or not name:
                raise ValueError(f"line {line_no}: missing or inconsistent source card identity")
            user_message = next((item.get("content", "") for item in row.get("messages", [])
                                 if item.get("role") == "user"), "")
            idea_line = next((part for part in user_message.splitlines() if part.startswith("IDEA: ")), "")
            prefix = f"IDEA: {name} — "
            if not idea_line.startswith(prefix):
                raise ValueError(f"line {line_no}: cannot parse idea text for {card_id}")
            one_liner = idea_line[len(prefix):].strip()
            card = cards.setdefault(card_id, {
                "id": card_id, "name": name, "normalized_name": _normalized_name(name),
                "one_liner": one_liner, "full_text": "", "evidence": OrderedDict(),
            })
            if card["name"] != name or card["one_liner"] != one_liner:
                raise ValueError(f"line {line_no}: inconsistent repeated card metadata for {card_id}")
            evidence_rows = row.get("evidence_quotes")
            if not isinstance(evidence_rows, list) or not evidence_rows:
                raise ValueError(f"line {line_no}: missing evidence quotes for {card_id}")
            for evidence in evidence_rows:
                evidence_id = str(evidence.get("evidence_id") or "")
                quote = str(evidence.get("quote") or "").strip()
                suffix = evidence_id.rsplit("#c", 1)[-1]
                if not evidence_id.startswith(f"{card_id}#c") or not suffix.isdigit() or not quote:
                    raise ValueError(f"line {line_no}: invalid evidence for {card_id}")
                prior = card["evidence"].get(evidence_id)
                if prior is not None and prior != quote:
                    raise ValueError(f"line {line_no}: conflicting quote for {evidence_id}")
                card["evidence"][evidence_id] = quote
    if not cards:
        raise ValueError("checkpoint contains no DRAFT evidence rows")
    for card in cards.values():
        card["full_text"] = "\n".join([card["one_liner"], *card["evidence"].values()])
    return list(cards.values())


def main() -> None:
    path = Path(os.getenv("PARTNER_DRAFTS_PATH", "/app/data/partner/draft.jsonl"))
    database_url = os.environ["DATABASE_URL"]
    vector_path = os.getenv("VECTOR_DB_PATH", "/app/data/vector_store/kb.sqlite3")
    model_name = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    cache_dir = os.getenv("FASTEMBED_CACHE_PATH", "/app/model-cache")
    cards = read_checkpoint(path)
    engine = create_engine(database_url)
    vector_store = EmbeddedVectorStore(vector_path, 384)
    embedder = TextEmbedding(model_name=model_name, cache_dir=cache_dir)

    pending: list[tuple[dict[str, object], list[tuple[str, str]]]] = []
    skipped = 0
    with Session(engine) as db:
        for card in cards:
            existing = db.get(Card, card["id"])
            if existing is not None and existing.normalized_name != card["normalized_name"]:
                raise ValueError(f"card ID collision with different name: {card['id']}")
            if existing is None and db.scalar(select(Card.id).where(Card.normalized_name == card["normalized_name"])):
                skipped += 1
                continue
            expected = card["evidence"]
            existing_chunks = set(db.scalars(select(CardChunk.id).where(CardChunk.card_id == card["id"])))
            if existing is not None and db.scalar(select(CardSource.id).where(CardSource.card_id == card["id"])):
                # Preserve existing original source links; the DRAFT checkpoint lacks URLs.
                skipped += 1
                continue
            missing = [(evidence_id, quote) for evidence_id, quote in expected.items()
                       if evidence_id not in existing_chunks]
            if not missing:
                skipped += 1
                continue
            pending.append((card, missing))

    embeddings_text = [f"{card['name']}\n{card['one_liner']}\n{quote}"
                       for card, chunks in pending for _evidence_id, quote in chunks]
    vectors = list(embedder.embed(embeddings_text)) if embeddings_text else []
    now = datetime.now(timezone.utc)
    added_cards = 0
    vector_index = 0
    with Session(engine) as db:
        for card, chunks in pending:
            if db.get(Card, card["id"]) is None:
                db.add(Card(
                    id=card["id"], name=card["name"], normalized_name=card["normalized_name"],
                    one_liner=card["one_liner"], full_text=card["full_text"], niche=None, stage="unknown",
                ))
                added_cards += 1
            for evidence_id, quote in chunks:
                vector_store.upsert(evidence_id, embeddings_text[vector_index], vectors[vector_index])
                vector_index += 1
                chunk_no = int(evidence_id.rsplit("#c", 1)[1])
                # STUB: the partner checkpoint omits source URLs; keep the exact
                # evidence ID/quote and mark the source without inventing a URL.
                db.add(CardChunk(id=evidence_id, card_id=card["id"],
                                 chunk_no=chunk_no,
                                 text=quote, source=SOURCE, url="", published_at=None))
        db.add(IngestionRun(run_id=f"ing_{uuid4().hex[:24]}", source=SOURCE,
                            added=added_cards, dropped=skipped, started_at=now,
                            finished_at=datetime.now(timezone.utc)))
        db.commit()
    print(json.dumps({"file": str(path), "source": SOURCE, "unique_cards": len(cards),
                      "added_cards": added_cards, "chunks_indexed": vector_index,
                      "skipped_cards": skipped, "original_urls_available": False}, sort_keys=True))


if __name__ == "__main__":
    main()
