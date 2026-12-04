from __future__ import annotations

import argparse
import json
import logging
import os
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from jobs.ingestion.pipeline import _card_id_for_url, _card_source_id
from services.kb.models import Card, CardSource

LOGGER = logging.getLogger("source_backfill")


def collect_raw_matches(raw_dir: str | Path, target_ids: set[str]) -> dict[str, dict[tuple[str, str], datetime]]:
    """Index exact URL-key matches; never infer a source from card text or hostnames."""
    matches: dict[str, dict[tuple[str, str], datetime]] = defaultdict(dict)
    for path in sorted(Path(raw_dir).glob("*/*.jsonl")):
        directory_source = path.parent.name
        with path.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    LOGGER.warning("skip_invalid_json path=%s line=%d", path, line_number)
                    continue
                if not isinstance(row, dict):
                    continue
                url = str(row.get("url", "")).strip()
                card_id = _card_id_for_url(url) if url else ""
                if card_id not in target_ids:
                    continue
                source = str(row.get("source", "")).strip()
                fetched = str(row.get("fetched_at", "")).strip()
                if source != directory_source or not fetched:
                    LOGGER.warning("skip_incomplete_match path=%s line=%d card_id=%s", path, line_number, card_id)
                    continue
                try:
                    fetched_at = datetime.fromisoformat(fetched.replace("Z", "+00:00"))
                    if fetched_at.tzinfo is None:
                        fetched_at = fetched_at.replace(tzinfo=timezone.utc)
                except ValueError:
                    LOGGER.warning("skip_invalid_fetched_at path=%s line=%d card_id=%s", path, line_number, card_id)
                    continue
                link_key = (source, url)
                previous = matches[card_id].get(link_key)
                if previous is None or fetched_at > previous:
                    matches[card_id][link_key] = fetched_at
    return matches


def _source_insert(db: Session, values: dict[str, Any]) -> bool:
    dialect = db.bind.dialect.name
    if dialect == "postgresql":
        statement = postgresql_insert(CardSource).values(**values).on_conflict_do_nothing().returning(CardSource.id)
    elif dialect == "sqlite":
        statement = sqlite_insert(CardSource).values(**values).on_conflict_do_nothing().returning(CardSource.id)
    else:
        raise RuntimeError(f"source backfill is unsupported for SQL dialect {dialect}")
    return db.execute(statement).scalar_one_or_none() is not None


def backfill(database_url: str, raw_dir: str | Path, *, apply: bool) -> dict[str, Any]:
    engine = create_engine(database_url)
    with Session(engine) as db:
        orphan_ids = set(db.scalars(
            select(Card.id).outerjoin(CardSource, CardSource.card_id == Card.id)
            .where(CardSource.id.is_(None)).order_by(Card.id)
        ))

    all_matches = collect_raw_matches(raw_dir, orphan_ids)
    ambiguous = {
        card_id for card_id, records in all_matches.items()
        if len({url for _source, url in records}) > 1
    }
    matched_ids = set(all_matches) - ambiguous
    unmatched_ids = orphan_ids - set(all_matches)
    matched_by_source: dict[str, set[str]] = defaultdict(set)
    links: list[tuple[str, str, str, datetime]] = []
    for card_id in sorted(matched_ids):
        for (source, url), fetched_at in sorted(all_matches[card_id].items()):
            matched_by_source[source].add(card_id)
            links.append((card_id, source, url, fetched_at))

    added_by_source: dict[str, int] = defaultdict(int)
    if apply:
        with Session(engine) as db:
            for card_id, source, url, fetched_at in links:
                values = {"id": _card_source_id(source, url), "card_id": card_id,
                          "platform": source, "url": url, "fetched_at": fetched_at}
                if _source_insert(db, values):
                    added_by_source[source] += 1
            db.commit()

    return {
        "orphan_cards": len(orphan_ids),
        "matched_unique_cards": len(matched_ids),
        "matched_cards_by_source": {key: len(value) for key, value in sorted(matched_by_source.items())},
        "source_links_to_add_by_source": {key: sum(1 for _, source, _, _ in links if source == key)
                                          for key in sorted({source for _, source, _, _ in links})},
        "source_links_added_by_source": dict(sorted(added_by_source.items())) if apply else None,
        "unmatched_cards": len(unmatched_ids),
        "ambiguous_cards_different_urls": len(ambiguous),
        "unmatched_ids": sorted(unmatched_ids),
        "ambiguous_ids": sorted(ambiguous),
        "applied": apply,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Backfill missing card_sources only from exact raw URL-key matches.")
    parser.add_argument("--raw-dir", default=os.getenv("SCOUTS_RAW_DIR", "data/raw"))
    parser.add_argument("--apply", action="store_true", help="write exact matches; default is dry-run")
    args = parser.parse_args()
    database_url = os.environ["DATABASE_URL"]
    result = backfill(database_url, args.raw_dir, apply=args.apply)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
