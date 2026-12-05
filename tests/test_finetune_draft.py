import httpx
import pytest

from finetune.prepare_drafts import citation_issues, extract_answer, keep_only_cards_with_evidence, response_with_backoff, split_cards


def test_split_is_by_card_and_exactly_80_20_for_30_cards():
    ids = [f"card_{index:03d}" for index in range(30)]
    result = split_cards(ids)
    train = set(result["train_card_ids"])
    test = set(result["test_card_ids"])
    assert train.isdisjoint(test)
    assert train | test == set(ids)
    assert len(train) == 24
    assert len(test) == 6
    assert split_cards(ids) == result


def test_hosted_answer_extraction_accepts_answer_and_scorer_chat_contract():
    assert extract_answer({"answer": '{"score": 3}'}) == ('{"score": 3}', "answer")
    assert extract_answer({"choices": [{"message": {"content": '{"score": 4}'}}]}) == (
        '{"score": 4}', "choices[0].message.content"
    )


def test_cards_without_kb_chunks_are_excluded_and_reportable():
    cards = [
        {"id": "card_with_evidence", "evidence": [{"evidence_id": "card_with_evidence#c1", "quote": "real chunk"}]},
        {"id": "card_without_evidence", "evidence": []},
    ]
    usable, omitted = keep_only_cards_with_evidence(cards)
    assert [card["id"] for card in usable] == ["card_with_evidence"]
    assert omitted == ["card_without_evidence"]


def test_citations_require_nonempty_ids_from_supplied_evidence():
    supplied = {"card_a#c1"}
    on_card = {"card_a#c1", "card_a#c2"}
    assert citation_issues(["card_a#c1"], supplied, on_card) == (False, [], [])
    assert citation_issues([], supplied, on_card) == (True, [], [])
    assert citation_issues(["card_a#c2"], supplied, on_card) == (False, ["card_a#c2"], [])
    assert citation_issues(["card_b#c1"], supplied, on_card) == (False, ["card_b#c1"], ["card_b#c1"])


def test_long_retry_after_stops_instead_of_sleeping_and_keeps_resume_possible():
    class Client:
        def post(self, *args, **kwargs):
            return httpx.Response(429, headers={"Retry-After": "3600"}, request=httpx.Request("POST", "https://llm.invalid"))

    with pytest.raises(RuntimeError, match="exceeding the 600s wait limit"):
        response_with_backoff(Client(), "https://llm.invalid", {}, {}, retries=5)


def test_retry_after_under_ten_minutes_is_honored(monkeypatch):
    class Client:
        def __init__(self):
            self.responses = [
                httpx.Response(429, headers={"Retry-After": "331"}, request=httpx.Request("POST", "https://llm.invalid")),
                httpx.Response(200, json={"ok": True}, request=httpx.Request("POST", "https://llm.invalid")),
            ]

        def post(self, *args, **kwargs):
            return self.responses.pop(0)

    waits = []
    monkeypatch.setattr("finetune.prepare_drafts.time.sleep", waits.append)
    response = response_with_backoff(Client(), "https://llm.invalid", {}, {}, retries=5)
    assert response.status_code == 200
    assert waits == [331.0]
