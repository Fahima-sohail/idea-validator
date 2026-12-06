from eval.retrieval.evaluate import compute_metrics


def test_compute_metrics_reports_recall_mrr_and_valid_id_rate():
    rows = [
        {"expected_card_id": "card_00000000000000000000000a",
         "returned_card_ids": ["card_00000000000000000000000b", "card_00000000000000000000000a"]},
        {"expected_card_id": "card_00000000000000000000000c",
         "returned_card_ids": ["card_00000000000000000000000c"]},
        {"expected_card_id": "card_00000000000000000000000d", "returned_card_ids": []},
    ]

    metrics = compute_metrics(rows)

    assert metrics == {
        "queries": 3,
        "recall_at_5": 2 / 3,
        "mean_reciprocal_rank_at_10": 0.5,
        "valid_card_id_rate": 1.0,
    }
