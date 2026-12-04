# M9 and M10 scorer interfaces

## M10 `POST /score`

The request uses the Guide §3 fields `rubric`, `idea`, and `evidence`, with the added `computed_features` map described in `OPEN_QUESTIONS.md`. The response is the Guide §2.2 `DimensionScore`. If any cited evidence ID was absent from the request, or the request had no evidence, the service returns the added abstention shape.

Set `SCORER_BACKEND=hosted` and provide `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY`. `LLM_BASE_URL` must serve OpenAI-compatible `/chat/completions`. `SCORER_BACKEND=local` currently logs the local STUB failure then uses hosted scoring.

Set `SCORER_RECORD_FILE` to append model response JSONL records keyed by a prompt hash, or `SCORER_REPLAY_FILE` to replay a matching response without an LLM call. Do not use recording on inputs that must not be retained.

## M9 `POST /validate`

This added workflow request takes `idea` and `profile`. M9 searches M6 using the concatenated idea text, computes profile/evidence features in code, then concurrently requests all six dimension outputs through M10. Five groups run: Demand/Pain; Competition and Differentiation; Feasibility; Risk; and Learning. The fifth group is an implementation response to Project §5.1 defining six dimensions while Project §4 names four scorers.

`/health` and `/ready` return a small JSON status object. Service packages use pinned dependencies in each service `requirements.txt`.
