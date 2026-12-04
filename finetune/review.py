"""DRAFT: Review generated examples one at a time; test-split rows are shown first."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from libs.schemas.models import DimensionScore

DATA = Path(__file__).resolve().parent / "data" / "draft.jsonl"


def read_rows() -> list[dict[str, Any]]:
    if not DATA.exists():
        return []
    rows = []
    for number, line in enumerate(DATA.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            DimensionScore.model_validate(row["score"])
            rows.append(row)
        except Exception as exc:
            raise ValueError(f"Invalid DRAFT record at line {number}: {type(exc).__name__}") from exc
    return rows


def save_rows(rows: list[dict[str, Any]]) -> None:
    DATA.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="draft-", suffix=".jsonl", dir=DATA.parent, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        os.replace(name, DATA)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def review() -> None:
    rows = read_rows()
    # Review test examples first, then training examples; checked examples are skipped.
    indexes = [i for i, row in enumerate(rows) if not row.get("checked", False)]
    indexes.sort(key=lambda i: (rows[i].get("split") != "test", rows[i].get("idea_id", ""), rows[i].get("dimension", "")))
    if not indexes:
        print("No unchecked DRAFT examples.")
        return
    for index in indexes:
        row = rows[index]
        print(f"\nDRAFT {index + 1}/{len(rows)} | {row['split']} | {row['idea_id']} | {row['dimension']} | {row['rubric_version']} | {row['model']}")
        print(row["messages"][1]["content"])
        print("Current score JSON:")
        print(json.dumps(row["score"], ensure_ascii=False, indent=2))
        action = input("Enter=keep and mark checked, e=edit JSON, s=skip, q=save and quit: ").strip().lower()
        if action == "q":
            break
        if action == "s":
            continue
        if action == "e":
            print("Paste one JSON object on a single line with score, confidence, evidence_ids, reason.")
            raw = input("> ")
            try:
                edited = json.loads(raw)
                allowed = set(row.get("available_evidence_ids", []))
                score = DimensionScore.model_validate({
                    **edited,
                    "dimension": row["dimension"], "features": edited.get("features", {}),
                    "rubric_version": row["rubric_version"], "model": row["model"],
                })
                if not score.evidence_ids or not set(score.evidence_ids) <= allowed:
                    raise ValueError("evidence_ids must be nonempty and drawn from this record's available_evidence_ids")
                row["score"] = score.model_dump()
                row["messages"][2]["content"] = json.dumps(row["score"], ensure_ascii=False)
            except Exception as exc:
                print(f"Rejected edit; example remains unchecked ({type(exc).__name__}: {exc})")
                continue
        elif action:
            print("Unknown action; example remains unchecked.")
            continue
        row["checked"] = True
        save_rows(rows)
        print("Saved checked=true.")


if __name__ == "__main__":
    review()
