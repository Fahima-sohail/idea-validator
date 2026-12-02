# Handoff

## What works

- M1 Gateway signup/login, profile save/read, public workflow routes, runtime UI API configuration, health/readiness, and a minimal browser UI are implemented on `feat/gateway-ui`.
- The UI maps U1–U10 to manual checks in `docs/UI_CHECKLIST.md`.

## How to run

- Gateway: `python -m uvicorn services.gateway.app:app --host 0.0.0.0 --port 8000` from the repository root.
- Set `GATEWAY_DB_PATH` to a writable location. Set `JWT_SECRET` to a deployment secret. Set backend service URLs in environment variables; browser API origin is injected using `PUBLIC_API_BASE_URL` at runtime.
- UI is served as static assets by the Compose/web setup planned in P1-13; this checkout does not yet contain Compose configuration.

## Stubs

- `services/gateway/app.py`: `/runs/{id}/answer` and `/runs/{id}/approve` return 501 because M3 has no resume API contract; idea versions and comparison return 501 because M2 repositories are absent.
- Gateway SQLite account/profile storage and process-local run state are temporary M2 integration stubs. The SSE view polls M13 trace records and uses gateway-local run status.
- UI now renders the Guide §2.3 card fields and the six scores, shows evidence links when M6 includes URLs, and provides per-score Challenge actions. This needs manual checking against the actual M11/M6 response data.

## Known bugs

- The requested full-stack run is not possible in this checkout: profile/M2, scouts/M4, tools/M5, KB/M6, analyst/M7, verdict/M11, and Compose are absent.
- Rate limits and gateway run-state storage are per-process; multiple gateway replicas need shared M2/Redis storage.

## Next steps

- Merge the required M2–M13 branches, align the gateway contracts with actual M11/M2 responses, then run `docs/UI_CHECKLIST.md` against Compose.
- Add persistent approval and answer-resume workflows, detailed verdict card presentation, and complete the two-idea comparison.
- `feat/docker` adds Dockerfiles and Compose. Six module images remain `STUB:` containers (M2, M4, M5, M6, M7, M11); replace them before treating Compose readiness or a Validate run as successful.
- Docker Desktop became reachable with elevated tool access; Compose configuration validated and all 14 images built. `psycopg[binary]` and writable volume ownership were fixed after runtime smoke checks. See `docs/docker.md` for observed image sizes and real smoke output.
- The latest synthetic smoke Validate returned run id `run_6f07eeb0fa134fb9899405c2a8841eed`, status `failed`, and no verdict. M13 budget preflight returns 503 until positive caps are chosen; the six module stubs also prevent actual end-to-end validation.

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
- M3 version-2 snapshot persistence: `STUB:` state is process-local pending M2 run/version persistence.
- M13 budgets: `STUB:` the spec gives no numeric caps; positive values must be supplied in `config/agentops.yaml`.
- M7/M6 endpoint integration: `STUB:` current Discover adapter targets inferred M7/M6 route envelopes; validate against those services.

## Known bugs

- M3/M9/M12/M11/M13 integration has not been exercised end-to-end because M6, M11 and M2 services are absent from this checkout.
- M3 records token and cost usage as zero unless a downstream service returns a `usage` object.
- The proposed `traces_index` DDL must be reconciled with the M2 migration before integration.

## Next steps

- Merge or provide M2, M6 and M11; confirm M9/M12 contracts against those services.
- Add real-card rubric examples for every score level.
- Set per-run budget caps and reconcile the M13 trace index schema.
- Confirm the shared M8 Skeptic prompt versions and critic objection behavior with both project members.
- Verify the M8 route adapter against M6/M7 and configure hosted model/AgenticOps budgets.
