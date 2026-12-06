from eval.labelled.evaluate_finetuned import compute_drift_report, compute_metrics, compute_score_shift


def test_compute_metrics_separates_teacher_and_codex_agreement():
    rows = [
        {"hosted_score": 2.0, "finetuned_score": 2.0, "codex_score": 2.0, "latency_ms": 100.0,
         "valid_response": True, "evidence_ids_valid": True},
        {"hosted_score": 4.0, "finetuned_score": 3.0, "codex_score": None, "latency_ms": 300.0,
         "valid_response": True, "evidence_ids_valid": True},
    ]

    metrics = compute_metrics(rows)

    assert metrics == {
        "examples": 2,
        "valid_response_rate": 1.0,
        "scored_rate": 1.0,
        "teacher_exact_agreement": 0.5,
        "teacher_mae": 0.5,
        "codex_overlap": 1,
        "codex_exact_agreement": 1.0,
        "mean_latency_ms": 200.0,
        "valid_evidence_id_rate": 1.0,
    }


def test_score_shift_is_descriptive_and_grouped_by_dimension():
    rows = [
        {"dimension": "risk", "hosted_score": 1.0, "finetuned_score": 3.0},
        {"dimension": "risk", "hosted_score": 4.0, "finetuned_score": 3.0},
        {"dimension": "learning", "hosted_score": 2.0, "finetuned_score": 1.0},
    ]

    report = compute_score_shift(rows)

    assert report["risk"] == {
        "examples": 2,
        "mean_hosted_draft_score": 2.5,
        "mean_finetuned_score": 3.0,
        "mean_score_shift": 0.5,
        "mean_absolute_score_shift": 1.5,
    }


def test_drift_report_compares_same_heldout_rows_to_approved_reference_and_flags_large_shift():
    report = compute_drift_report(
        {"risk": {"examples": 6, "mean_absolute_score_shift": 1.5},
         "learning": {"examples": 6, "mean_absolute_score_shift": 0.5}},
        baseline_name="hosted-draft-reference",
        comparison_window_examples=12,
        threshold=1.0,
    )

    assert report["status"] == "PROVISIONAL_ALERT"
    assert report["baseline"] == "hosted-draft-reference"
    assert report["comparison_window_examples"] == 12
    assert report["threshold_score_points"] == 1.0
    assert report["alert_dimensions"] == ["risk"]
    assert "not temporal drift" in report["limitation"]
