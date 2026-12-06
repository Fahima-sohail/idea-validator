from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml


def _mean_absolute_error(pairs: list[tuple[float, float]]) -> float | None:
    return sum(abs(left - right) for left, right in pairs) / len(pairs) if pairs else None


def compute_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [row for row in rows if row.get("finetuned_score") is not None]
    teacher_pairs = [(float(row["hosted_score"]), float(row["finetuned_score"])) for row in scored]
    codex_pairs = [(float(row["codex_score"]), float(row["finetuned_score"]))
                   for row in scored if row.get("codex_score") is not None]
    return {
        "examples": len(rows),
        "valid_response_rate": sum(bool(row.get("valid_response")) for row in rows) / len(rows) if rows else 0.0,
        "scored_rate": len(scored) / len(rows) if rows else 0.0,
        "teacher_exact_agreement": (sum(left == right for left, right in teacher_pairs) / len(teacher_pairs)
                                    if teacher_pairs else None),
        "teacher_mae": _mean_absolute_error(teacher_pairs),
        "codex_overlap": len(codex_pairs),
        "codex_exact_agreement": (sum(left == right for left, right in codex_pairs) / len(codex_pairs)
                                  if codex_pairs else None),
        "mean_latency_ms": (round(sum(float(row["latency_ms"]) for row in rows) / len(rows), 2) if rows else 0.0),
        "valid_evidence_id_rate": (sum(bool(row.get("evidence_ids_valid")) for row in scored) / len(scored)
                                   if scored else None),
    }


def compute_score_shift(rows: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("finetuned_score") is not None and row.get("hosted_score") is not None:
            grouped.setdefault(str(row["dimension"]), []).append(row)
    report: dict[str, Any] = {}
    for dimension, group in sorted(grouped.items()):
        reference = [float(row["hosted_score"]) for row in group]
        finetuned = [float(row["finetuned_score"]) for row in group]
        deltas = [current - baseline for current, baseline in zip(finetuned, reference)]
        report[dimension] = {
            "examples": len(group),
            "mean_hosted_draft_score": sum(reference) / len(reference),
            "mean_finetuned_score": sum(finetuned) / len(finetuned),
            "mean_score_shift": sum(deltas) / len(deltas),
            "mean_absolute_score_shift": sum(abs(value) for value in deltas) / len(deltas),
        }
    return report


def compute_drift_report(score_shift: dict[str, Any], *, baseline_name: str,
                         comparison_window_examples: int, threshold: float) -> dict[str, Any]:
    """Flag provisional score shifts against a fixed reference on the same examples.

    This is a model-comparison diagnostic, not temporal or population drift.
    """
    alerts = sorted(
        dimension for dimension, values in score_shift.items()
        if values.get("mean_absolute_score_shift") is not None
        and float(values["mean_absolute_score_shift"]) >= threshold
    )
    status = "PROVISIONAL_ALERT" if alerts else "PROVISIONAL_NO_ALERT"
    return {
        "status": status,
        "baseline": baseline_name,
        "comparison_window_examples": comparison_window_examples,
        "metric": "per-dimension mean absolute score shift",
        "threshold_score_points": threshold,
        "alert_dimensions": alerts,
        "limitation": "This compares two models on the same held-out DRAFT rows; it is not temporal drift or human-ground-truth evaluation.",
    }


def _payload(row: dict[str, Any], rubric_dir: Path) -> dict[str, Any]:
    dimension = row["dimension"]
    prompt = row["messages"][1]["content"]
    first_line = prompt.splitlines()[0]
    summary = first_line.split(" — ", 1)[1] if " — " in first_line else ""
    evidence = [
        {"evidence_id": item["evidence_id"], "card_id": item["evidence_id"].split("#", 1)[0],
         "quote": item["quote"]}
        for item in row.get("evidence_quotes", [])
    ]
    rubric_path = rubric_dir / f"{dimension}@v1.yaml"
    rubric = yaml.safe_load(rubric_path.read_text(encoding="utf-8"))
    score_shift = compute_score_shift(results)
    policy_path = Path(__file__).with_name("drift_policy.json")
    drift_policy = json.loads(policy_path.read_text(encoding="utf-8"))
    drift_report = compute_drift_report(
        score_shift,
        baseline_name=drift_policy["baseline_name"],
        comparison_window_examples=len(test_rows),
        threshold=float(drift_policy["threshold_score_points"]),
    )
    drift_report["policy_status"] = drift_policy["policy_status"]
    drift_report["baseline_artifact"] = drift_policy["baseline_artifact"]
    drift_report["comparison_artifact"] = drift_policy["comparison_artifact"]
    drift_report["comparison_window"] = drift_policy["comparison_window"]
    drift_report["threshold_rationale"] = drift_policy["threshold_rationale"]
    drift_report["limitation"] = drift_policy["limitations"]
    return {
        "rubric": rubric,
        "idea": {"id": row["idea_id"], "name": row["idea_name"], "summary": summary, "text": summary},
        "evidence": evidence,
        "computed_features": {},
    }


def evaluate(data_path: Path, rubric_dir: Path, base_url: str, codex_path: Path | None = None) -> dict[str, Any]:
    data_rows = [json.loads(line) for line in data_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    test_rows = [row for row in data_rows if row.get("split") == "test"]
    codex_labels: dict[tuple[str, str], dict[str, Any]] = {}
    if codex_path and codex_path.exists():
        for line in codex_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                codex_labels[(item["idea_id"], item["dimension"])] = item

    results: list[dict[str, Any]] = []
    for row in test_rows:
        payload = json.dumps(_payload(row, rubric_dir), ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            base_url.rstrip("/") + "/score", data=payload,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        started = time.perf_counter()
        with urllib.request.urlopen(request, timeout=240) as response:
            output = json.loads(response.read())
        latency_ms = (time.perf_counter() - started) * 1000
        evidence_ids = {item["evidence_id"] for item in payload_obj_evidence(row)}
        codex = codex_labels.get((row["idea_id"], row["dimension"]), {})
        results.append({
            "idea_id": row["idea_id"],
            "dimension": row["dimension"],
            "reference_hosted_model": row.get("model"),
            "hosted_score": row.get("score", {}).get("score"),
            "codex_score": codex.get("codex_score"),
            "codex_decision": codex.get("decision"),
            "finetuned_output": output,
            "finetuned_score": output.get("score") if not output.get("abstained") else None,
            "valid_response": isinstance(output, dict),
            "evidence_ids_valid": (not output.get("abstained") and bool(output.get("evidence_ids"))
                                   and set(output.get("evidence_ids", [])).issubset(evidence_ids)),
            "latency_ms": round(latency_ms, 2),
        })

    return {
        "evaluation_status": "PROVISIONAL",
        "dataset": str(data_path),
        "examples": len(test_rows),
        "reference_labels": "Stored openai/gpt-oss-20b draft labels; not human ground truth",
        "codex_labels": "AI-generated provisional judgments; not human ground truth",
        "base_model_comparison": "NOT RUN: base model weights were not available in this run",
        "hosted_reference_comparison": "Agreement with stored hosted-model labels, not accuracy",
        "evaluated_at": datetime.now(UTC).isoformat(),
        "endpoint": base_url.rstrip("/"),
        "metrics": compute_metrics(results),
        "score_shift_vs_hosted": score_shift,
        "drift_report": drift_report,
        "drift_detail": (
            f"{drift_report['status']}: {', '.join(drift_report['alert_dimensions']) or 'no dimensions'} "
            f"crossed the provisional {drift_report['threshold_score_points']:.1f}-point mean-absolute-shift threshold. "
            f"{drift_report['limitation']}"
        ),
        "results": results,
    }


def payload_obj_evidence(row: dict[str, Any]) -> list[dict[str, str]]:
    return [{"evidence_id": item["evidence_id"]} for item in row.get("evidence_quotes", [])]


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare the fine-tuned local scorer on held-out draft rows.")
    parser.add_argument("--data", type=Path, default=Path("finetune/data/draft.jsonl"))
    parser.add_argument("--rubrics", type=Path, default=Path("rubrics"))
    parser.add_argument("--codex-labels", type=Path, default=Path("eval/labelled/codex_provisional_dimension_scores.jsonl"))
    parser.add_argument("--base-url", default=os.getenv("SCORER_URL", "http://127.0.0.1:18001"))
    parser.add_argument("--output", type=Path, default=Path("eval/labelled/results_finetuned_vs_hosted_draft.json"))
    args = parser.parse_args()
    report = evaluate(args.data, args.rubrics, args.base_url, args.codex_labels)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2))
    print("Saved:", args.output)


if __name__ == "__main__":
    main()
