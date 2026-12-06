"""Send one existing draft record to a local M10 scorer for protocol smoke testing."""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parents[2]


def load_smoke_payload() -> dict:
    data_path = ROOT / "finetune/data/draft.jsonl"
    rubric_path = ROOT / "rubrics/demand_pain@v1.yaml"
    with data_path.open(encoding="utf-8") as data_file:
        row = None
        for line in data_file:
            candidate = json.loads(line)
            if candidate.get("dimension") == "demand_pain":
                row = candidate
                break
    if row is None:
        raise RuntimeError(f"No demand_pain draft row found in {data_path}")
    quote = row["evidence_quotes"][0]
    return {
        "rubric": yaml.safe_load(rubric_path.read_text(encoding="utf-8")),
        "idea": {
            "id": row["idea_id"],
            "name": row["idea_name"],
            "text": row["idea_name"],
        },
        "evidence": [{
            "evidence_id": quote["evidence_id"],
            "card_id": row["source_card_id"],
            "quote": quote["quote"],
        }],
    }


def main() -> None:
    url = os.environ.get("SCORER_URL", "http://127.0.0.1:18001").rstrip("/")
    print("Protocol smoke only: this uses an unchecked DRAFT row, not an accuracy evaluation.")
    response = httpx.post(f"{url}/score", json=load_smoke_payload(), timeout=600)
    print(f"HTTP {response.status_code}")
    print(json.dumps(response.json(), indent=2, ensure_ascii=False))
    response.raise_for_status()


if __name__ == "__main__":
    main()
