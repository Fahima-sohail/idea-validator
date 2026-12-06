from __future__ import annotations

import argparse
import csv
import json
import os
import re
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_CARD_ID = re.compile(r"^card_[0-9a-f]{24}$")


def compute_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        raise ValueError("retrieval evaluation requires at least one query")
    hits_at_5 = 0
    reciprocal_ranks: list[float] = []
    returned_ids = [card_id for row in rows for card_id in row["returned_card_ids"]]
    for row in rows:
        expected = row["expected_card_id"]
        ranked = row["returned_card_ids"]
        if expected in ranked[:5]:
            hits_at_5 += 1
        try:
            rank = ranked[:10].index(expected) + 1
        except ValueError:
            reciprocal_ranks.append(0.0)
        else:
            reciprocal_ranks.append(1.0 / rank)
    return {
        "queries": len(rows),
        "recall_at_5": hits_at_5 / len(rows),
        "mean_reciprocal_rank_at_10": sum(reciprocal_ranks) / len(rows),
        "valid_card_id_rate": (sum(bool(_CARD_ID.fullmatch(value)) for value in returned_ids) / len(returned_ids)
                               if returned_ids else 0.0),
    }


def evaluate(queries_path: Path, base_url: str, limit: int) -> dict[str, Any]:
    with queries_path.open(encoding="utf-8", newline="") as stream:
        queries = list(csv.DictReader(stream))
    results: list[dict[str, Any]] = []
    coverage: dict[str, Any] | None = None
    latencies: list[float] = []
    for row in queries:
        payload = json.dumps({"query": row["query"], "limit": limit}).encode("utf-8")
        request = urllib.request.Request(
            base_url.rstrip("/") + "/search", data=payload,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        started = time.perf_counter()
        with urllib.request.urlopen(request, timeout=90) as response:
            body = json.loads(response.read())
        latency_ms = (time.perf_counter() - started) * 1000
        latencies.append(latency_ms)
        if coverage is None:
            coverage = body.get("coverage")
        ranked: list[str] = []
        for evidence in body.get("evidence", []):
            card_id = evidence.get("card_id")
            if isinstance(card_id, str) and card_id not in ranked:
                ranked.append(card_id)
        results.append({
            "query_id": row["query_id"],
            "expected_card_id": row["expected_card_id"],
            "returned_card_ids": ranked,
            "expected_in_top_5": row["expected_card_id"] in ranked[:5],
            "latency_ms": round(latency_ms, 2),
        })
    metrics = compute_metrics(results)
    metrics["mean_latency_ms"] = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    return {
        "evaluation_status": "PROVISIONAL",
        "query_set": str(queries_path),
        "query_set_status": "PROVISIONAL; Codex-authored from the available raw GitHub rows; not human-reviewed",
        "endpoint": base_url.rstrip("/"),
        "limit": limit,
        "evaluated_at": datetime.now(UTC).isoformat(),
        "coverage": coverage,
        "metrics": metrics,
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate M6 retrieval on a CSV query set.")
    parser.add_argument("--queries", type=Path, default=Path("eval/retrieval/queries_codex_provisional.csv"))
    parser.add_argument("--base-url", default=os.getenv("KB_SEARCH_URL", "http://127.0.0.1:18006"))
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--output", type=Path, default=Path("eval/retrieval/results_codex_provisional.json"))
    args = parser.parse_args()
    report = evaluate(args.queries, args.base_url, args.limit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2))
    print("Saved:", args.output)


if __name__ == "__main__":
    main()
