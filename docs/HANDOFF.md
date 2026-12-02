# Handoff

## What works

- M10 hosted scorer routes and M9 validation orchestration are implemented.
- M12 lexical claim checks, injection flagging, input validation and approval routes are implemented.
- M13 JSONL trace storage/index adapter, run metrics, configurable budget checks and replay entrypoint are implemented.
- M3 Validate state machine, retry/timeout handling, budget pause, and incremental version-2 execution are implemented.

## How to run

- `python -m uvicorn services.scorer.app:app --host 0.0.0.0 --port 8000`
- `python -m uvicorn services.validators.app:app --host 0.0.0.0 --port 8001`
- `python -m uvicorn services.critic.app:app --host 0.0.0.0 --port 8002`
- `python -m uvicorn services.agentops.app:app --host 0.0.0.0 --port 8003`
- `python -m uvicorn services.orchestrator.app:app --host 0.0.0.0 --port 8004`
- `python -m services.agentops.replay RUN_ID`
- Hosted scorer needs `SCORER_BACKEND=hosted`, `LLM_BASE_URL`, `LLM_MODEL`, and `LLM_API_KEY`. M3 needs reachable M6, M9, M11, M12 and M13 services. M13 needs `DATABASE_URL`, `TRACE_DIR` and positive caps in `config/agentops.yaml`.

## Stubs

- M10 local model backend: `STUB:` assigned to Person 2.
- Rubric examples sourced from real M6 cards: `STUB:` this checkout has no knowledge base/card data.
- M12 approval persistence: `STUB:` pending the M2 approvals repository.
- M6 lookup by evidence id: `STUB:` the service is absent; critic searches by ID and verifies returned IDs.
- M3 Skeptic: `STUB:` M8 implementation is on `feat/ideation`.
- M3 version-2 snapshot persistence: `STUB:` state is process-local pending M2 run/version persistence.
- M13 budgets: `STUB:` the spec gives no numeric caps; positive values must be supplied in `config/agentops.yaml`.

## Known bugs

- M3/M9/M12/M11/M13 integration has not been exercised end-to-end because M6, M11 and M2 services are absent from this checkout.
- M3 records token and cost usage as zero unless a downstream service returns a `usage` object.
- The proposed `traces_index` DDL must be reconciled with the M2 migration before integration.

## Next steps

- Merge or provide M2, M6 and M11; confirm M9/M12 contracts against those services.
- Add real-card rubric examples for every score level.
- Set per-run budget caps and reconcile the M13 trace index schema.
- Replace the M8 Skeptic stub with the `feat/ideation` implementation.
