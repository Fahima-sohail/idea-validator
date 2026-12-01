from services.scorer.replay import ResponseTape


def test_model_response_record_and_replay(tmp_path):
    tape = ResponseTape(tmp_path / "responses.jsonl")
    tape.record("same prompt", '{"score": 3}')
    assert tape.replay("same prompt") == '{"score": 3}'
