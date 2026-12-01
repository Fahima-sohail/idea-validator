# Handoff

## What works

- M10 hosted scorer routes and M9 validation orchestration are implemented; test status must be taken from the latest run.
- M12 lexical claim checks, injection flagging, input validation and approval decision routes are implemented.

## How to run

- `python -m uvicorn services.scorer.app:app --host 0.0.0.0 --port 8000`
- `python -m uvicorn services.validators.app:app --host 0.0.0.0 --port 8001`
- `python -m uvicorn services.critic.app:app --host 0.0.0.0 --port 8002`
- Hosted scorer needs `SCORER_BACKEND=hosted`, `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY`; validators need M6 at `KB_BASE_URL` and M10 at `SCORER_BASE_URL`.

## Stubs

- M10 local model backend: `STUB:` assigned to Person 2.
- Rubric worked examples sourced from real M6 cards: `STUB:` this bootstrap checkout has no knowledge base/card data.
- M12 approval persistence: `STUB:` current gate is process-local until the M2 approvals repository is available.
- M6 lookup by evidence id: `STUB:` the M6 service is not present in this checkout; critic currently calls `/search` with ids and verifies returned ids.

## Known bugs

- M9/M12 calls to M6 cannot be exercised end to end until the M6 service exists in this checkout.
- M12 above-budget approvals are not durable yet; process restart clears pending decisions.

## Next steps

- Merge or provide the M6/M2 implementation and raw cards.
- Add and review rubric examples for every score level with real source card IDs.
- Confirm M9/M12 API contracts and hosted LLM endpoint compatibility.
- Wire critic approvals to the M2 repository and validate KB evidence lookup against the completed M6 API.
