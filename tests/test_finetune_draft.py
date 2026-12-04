from finetune.prepare_drafts import split_cards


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
