"""Update rubric examples only from checked DRAFT labels and verified KB evidence."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from libs.schemas.models import DimensionScore
from finetune.prepare_drafts import DIMENSIONS
from services.kb.models import Card, CardChunk

ROOT = Path(__file__).resolve().parents[1]
LEVELS = range(6)


def checked_rows(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("checked") is True:
            DimensionScore.model_validate(row["score"])
            rows.append(row)
    return rows


def update(database_url: str, draft_path: Path | None = None) -> dict[str, dict[int, str]]:
    draft_path = draft_path or ROOT / "finetune/data/draft.jsonl"
    labels = checked_rows(draft_path)
    engine = create_engine(database_url)
    try:
        with Session(engine) as db:
            report: dict[str, dict[int, str]] = {}
            for dimension in DIMENSIONS:
                rubric_path = ROOT / "rubrics" / f"{dimension}@v1.yaml"
                rubric = yaml.safe_load(rubric_path.read_text(encoding="utf-8"))
                examples: list[dict[str, Any]] = []
                report[dimension] = {}
                for level in LEVELS:
                    chosen = None
                    for row in labels:
                        if row.get("dimension") != dimension or float(row["score"]["score"]) != level:
                            continue
                        card_id = row.get("source_card_id") or row.get("idea_id")
                        cited = row["score"].get("evidence_ids", [])
                        if not cited:
                            continue
                        chunk = db.scalar(select(CardChunk).where(
                            CardChunk.id == cited[0], CardChunk.card_id == card_id,
                        ))
                        card = db.get(Card, card_id)
                        if card is None or chunk is None:
                            continue
                        chosen = {
                            "score": level,
                            "status": "VERIFIED",
                            "source_card_id": card.id,
                            "idea": card.name,
                            "evidence_id": chunk.id,
                            "quote": chunk.text,
                            "reason": row["score"]["reason"],
                            "rubric_version": row.get("rubric_version", row["score"].get("rubric_version")),
                            "model": row.get("model", row["score"].get("model")),
                            "human_checked": True,
                        }
                        break
                    if chosen is None:
                        chosen = {"score": level, "status": "NO VERIFIED EXAMPLE YET"}
                    examples.append(chosen)
                    report[dimension][level] = chosen["status"]
                rubric["examples"] = examples
                rubric_path.write_text(yaml.safe_dump(rubric, sort_keys=False, allow_unicode=True), encoding="utf-8")
            return report
    finally:
        engine.dispose()


def main() -> int:
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url:
        raise SystemExit("DATABASE_URL must be injected by Compose; no value was printed")
    report = update(database_url)
    for dimension, levels in report.items():
        print(f"{dimension}: " + ", ".join(f"{level}={status}" for level, status in levels.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
