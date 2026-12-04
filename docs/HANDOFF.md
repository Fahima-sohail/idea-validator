# Handoff to Person 2

Initial audit recorded 2026-12-03 on `chore/handoff`; M11, M5, and M4 follow-ups were implemented 2026-12-04 on `feat/verdict`, `feat/tools`, and `feat/scouts`. Source evidence is the local repository, full/targeted tests, the recorded Docker Compose smoke run below, live M11/M5 container probes, and the local Postgres table query. The stack is not an end-to-end working product.

## What works

- M1 gateway and UI images start and answer `/health` and `/ready`. The gateway has signup/login, profile routes, input schemas, a process-local rate limit, workflow routes, SSE trace polling, and metrics. Accounts are temporarily SQLite-backed in M1.
- M3 has testable Validate/Discover state machines and retry/timeout behavior. M11 is implemented on `feat/verdict`; Validate remains blocked on M6 and missing gate assessments, and M13 budget caps are unset.
- M11 on `feat/verdict` implements the deterministic YAML-configured rules, with 18 targeted tests and live container checks passing.
- M5 on `feat/tools` now mediates API fetches through an exact host allow-list, robots check, per-domain rate window, disk cache, page budget and sanitizer. Its 12 local mock-server tests pass. Rebuilt image `tools-local` returned `/health` 200, `/ready` 200, rejected a non-allow-listed domain with HTTP 403, and exposed all three counters at `/metrics`.
- M4 on `feat/scouts` provides an on-demand CLI for HN, public GitHub repository search, and Product Hunt. It calls only M5 `/fetch`, writes public-only JSONL, and has fixture tests for each source, empty results, malformed items, and retries. Live counts and failures are recorded in `docs/scouts.md`: 10 GitHub rows; HN denied by robots; Product Hunt returned 401 pending `PRODUCTHUNT_TOKEN`. No Kubernetes CronJob was created.
- M8, M9, hosted M10 interface, M12 and M13 core code are present. The full repository suite passed after the M5 retry-header addition: `python -m pytest -q` → `61 passed in 30.90s`.
- After the M4 implementation, `python -m pytest -q` passed with `69 passed in 15.77s`; this is the latest full-suite result on `feat/scouts`.
- Docker Compose has Postgres, Redis and the 14 application service names. At the recorded smoke run, six services were still STUBs; the current branch has M5 and M11 implementations but still cannot complete a real verdict.
- Dataset scaffolds are on separate branch `feat/datasets` at `16cb68a`; they intentionally contain no real-card examples, ideas or queries pending M6 data.

## How to run

From a fresh clone, in PowerShell:

```powershell
git clone https://github.com/Fahima-sohail/idea-validator.git
Set-Location idea-validator
Copy-Item .env.example .env
```

Edit `.env` locally and set `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB`. To use hosted scoring/ideation, also set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` (the configured base URL must support the OpenAI-compatible chat completions route). Then:

```powershell
$env:IMAGE_TAG = (git rev-parse HEAD).Trim()
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

UI: `http://localhost:8080`; gateway: `http://localhost:8000`. Run the Python tests with `python -m pytest -q`. On Git Bash, run smoke checks with `IMAGE_TAG="$(git rev-parse HEAD)" bash scripts/smoke_test.sh`; Compose must already be running and its required Postgres values must be available to Compose.

### Service ports

| Service | Compose address / port | Status |
| --- | --- | --- |
| gateway (M1) | host `8000` → container `8000` | implemented, integration gaps |
| ui | host `8080` → container `8000` | implemented |
| profile (M2) | `profile:8000` | STUB |
| orchestrator (M3) | `orchestrator:8000` | implemented, blocked by dependencies |
| scouts (M4) | `scouts:8000` | implemented on `feat/scouts`; scheduled CronJob remains Person 2 |
| tools (M5) | `tools:8000` | implemented on `feat/tools`; container health/ready verified |
| kb (M6) | `kb:8000` | STUB |
| analyst (M7) | `analyst:8000` | STUB |
| ideation (M8) | `ideation:8000` | implemented, integration gaps |
| validators (M9) | `validators:8000` | implemented, depends on unavailable KB/scorer paths |
| scorer (M10 interface) | `scorer:8000` | hosted interface implemented; local model STUB |
| verdict (M11) | `verdict:8000` | implemented on `feat/verdict`; rebuild required |
| critic (M12) | `critic:8000` | implemented; approval persistence STUB |
| agentops (M13 core) | `agentops:8000` | core present; readiness blocked by unset caps |
| postgres | Compose network `postgres:5432` | internal only |
| redis | Compose network `redis:6379` | internal only |

Only gateway and UI are published to host ports. All other application services listen on container port 8000.

### Environment variables

Compose-required: `IMAGE_TAG`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`. `.env.example` also names `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `PUBLIC_API_BASE_URL`, `SCORER_BACKEND`, `GATEWAY_RATE_LIMIT_PER_MINUTE`, `GITHUB_TOKEN`, and `PRODUCTHUNT_TOKEN`. `GITHUB_TOKEN` and `PRODUCTHUNT_TOKEN` are source-specific credentials; do not commit `.env`.

Additional runtime settings read in code/config include `AGENTOPS_CONFIG_PATH`, `TRACE_DIR`, `CRITIC_CONFIG_PATH`, `KB_BASE_URL`, `IDEATION_CONFIG_PATH`, `PROMPTS_DIR`, `ANALYST_BASE_URL`, `ORCHESTRATOR_BASE_URL`, `AGENTOPS_BASE_URL`, `VALIDATORS_BASE_URL`, `VERDICT_BASE_URL`, `M8_BASE_URL`, `SCORER_BASE_URL`, `KB_TIMEOUT_SECONDS`, `RUBRICS_DIR`, `SCORER_REPLAY_FILE`, `SCORER_RECORD_FILE`, `LLM_REPLAY_FILE`, `LLM_RECORD_FILE`, and `GATEWAY_DB_PATH`. See each service's `os.environ` reads for defaults and behavior.

## Verification output

Full test suite, run on this branch:

```text
...............................                                          [100%]
31 passed in 1.00s
```

Docker Compose smoke command (Git Bash; local-only Compose credentials were supplied via environment for this run). This recorded run predates M11 and M5 implementations (image tag `7109dab`); rebuild and rerun before treating it as current evidence.

```text
gateway        /health HTTP 200
gateway        /ready  HTTP 200
ui             /health HTTP 200
ui             /ready  HTTP 200
profile        /health HTTP 200
profile        /ready  FAIL urllib.error.HTTPError: HTTP Error 503: Service Unavailable
orchestrator   /health HTTP 200
orchestrator   /ready  HTTP 200
scouts         /health HTTP 200
scouts         /ready  FAIL urllib.error.HTTPError: HTTP Error 503: Service Unavailable
tools          /health HTTP 200
tools          /ready  FAIL urllib.error.HTTPError: HTTP Error 503: Service Unavailable
kb             /health HTTP 200
kb             /ready  FAIL urllib.error.HTTPError: HTTP Error 503: Service Unavailable
analyst        /health HTTP 200
analyst        /ready  FAIL urllib.error.HTTPError: HTTP Error 503: Service Unavailable
ideation       /health HTTP 200
ideation       /ready  HTTP 200
validators     /health HTTP 200
validators     /ready  HTTP 200
scorer         /health HTTP 200
scorer         /ready  HTTP 200
verdict        /health HTTP 200
verdict        /ready  FAIL urllib.error.HTTPError: HTTP Error 503: Service Unavailable
critic         /health HTTP 200
critic         /ready  HTTP 200
agentops       /health HTTP 200
agentops       /ready  FAIL urllib.error.HTTPError: HTTP Error 503: Service Unavailable
--- Validate smoke request (synthetic smoke-only idea) ---
Validate HTTP 200 run_id=run_e29b9b4b1a19479ca721fc2baedd6f40 status=failed verdict=None
smoke_test failures=7
```

The Validate smoke request was synthetic and returned no verdict. At that recorded commit, M2, M4, M5, M6, M7 and M11 were explicit STUBs and returned 503 from `/ready`. M13 `/ready` failed because `config/agentops.yaml` has null caps; the specification requires token/page/step/cost caps but does not give values. Do not present this historical run as a passing end-to-end run.

## Stubs

- M2 Profile/session/cache, M6 Knowledge Base and M7 Analyst: container-only STUBs on `feat/scouts`.
- M10 local fine-tuned model serving: Person 2 STUB. Hosted scoring interface is implemented.
- M10t fine-tuning dataset/training/comparison: only draft scaffolds and a manual reviewer are present on `feat/datasets`; no examples, labels, training or comparison results.
- M13 dashboard, evaluation harness and drift reports: not started (Person 2). M13 core is present, but caps are unset.
- M12 approval persistence, M3 version-2 snapshots, and M1 account/profile storage integration: process-local or temporary until M2 is available.
- M1 answer/approval resume, idea version lookup and comparison routes currently return 501 where the corresponding contracts/backends are not implemented.
- Rubric real-card examples and KB-derived counts are unavailable because M6 is absent. The raw source snapshot currently has 10 GitHub rows and no successful HN/Product Hunt rows; it is not a KB or 1,500 idea cards.

## Known bugs and limits

- The recorded pre-M11 Compose smoke had seven `/ready` failures. On `feat/verdict`, M6, missing gate assessments (estimated hours and duplicate assessment), and positive M13 budget limits remain Validate blockers. Compose has not yet been rebuilt to verify M11 readiness.
- The local Compose PostgreSQL public-table query returned only `traces_index`; it did not contain a card table. `Test-Path data` returned `False`, and `services/kb/STUB.md` confirms no KB implementation. Therefore raw item/card counts cannot be reported from a database. This is unavailable data, not a measured zero-card KB.
- On `feat/datasets`, `finetune/data/draft.jsonl` has 0 rows, `eval/labelled/ideas.csv` has only its header, and `eval/retrieval/queries_draft.csv` has only its header. The 300 examples, 30 evaluation candidates, 20 retrieval queries and dimension/score-level counts remain unfulfilled until real cards exist.
- Redis is in Compose but not connected to gateway auth/profile storage. Gateway temporary SQLite and workflow/session records are local or process-local.
- Do not use the smoke-only synthetic request as a product result; it failed before a verdict.

## Suggested Person 2 order

1. Merge/implement M2 and agree its migrations/repositories with M13 trace indexing, M12 approvals and gateway auth/profile storage.
2. Merge M11, M5, and M4 in dependency order (or review stacked PRs); supply `PRODUCTHUNT_TOKEN` and resolve the HN robots policy if permitted by the source. Then implement M6i/M6 and verify the 1,500-card target before producing any model/evaluation examples.
3. Have M9/M6 provide grounded estimated build hours and duplicate assessments to M11; configure explicit, team-approved positive M13 budget caps.
4. Implement M7 and integrate M8/M9 evidence and endpoint contracts; rerun Validate and Discover workflows with real cards.
5. Build M10 local serving and M10t fine-tuning using reviewed real-card examples, then compare hosted/base/fine-tuned outputs and report confusion matrices.
6. Finish M13 dashboard/evaluation/drift work and M14 GitHub Actions, Jenkins, Kubernetes deployment, NetworkPolicy, rollout/rollback and proof screenshots.

Keys/credentials needed for that work: `LLM_API_KEY` for hosted scoring/ideation; `GITHUB_TOKEN` if the official GitHub API usage chosen needs authenticated quota; `PRODUCTHUNT_TOKEN` for Product Hunt API access. The GitHub repository account must be able to configure branch protection/actions and Jenkins credentials. No secret value is stored in this document.

## Open questions

The P1-8 through P1-13 items below are copied from `docs/OPEN_QUESTIONS.md` on the `chore/handoff` baseline; the M11 and M5 follow-up questions were added to both files on their task branches.

### P1-8 scorer

- **Project §4 (M9), Project §5.1 (six dimensions), Guide §3 (M10 `/score`), Guide §10:** M9 names four scorers but the verdict has six dimensions. Implemented a fifth scorer group for Learning, as requested. Confirm whether Learning should remain a separate fifth scorer.
- **Guide §3 (M10 `/score`):** The request only specifies rubric, idea and evidence, but M9 must send computed features. Added optional `computed_features` to `ScoreRequest` and service calls. Confirm this contract addition.
- **Guide §3 and Guide §2.2:** No abstention JSON shape is given. Added `ScoreAbstention` with `abstained`, `dimension`, `reason`, `rubric_version`.
- **Project §5.1 and Guide §10:** The bootstrap checkout has no M6 service/database or real cards. Each rubric therefore has anchors and an empty `examples` list. The required worked examples for levels 0–5, each tied to a real source card id, cannot be authored or validated here. Add them after M6 cards are available; do not treat Guide's illustrative IDs as KB records.
- **Guide §3 (M6 `/search`), Guide §3 (M10 `/score`):** Search request/response shape beyond “query with filters” and the `/score` model field contract are not fully enumerated. M9 currently sends `{"query": ...}` and accepts `evidence` or `items`; confirm against the M6 implementation.
- **Guide §6.2:** Hosted endpoint protocol is unspecified. M10 currently assumes OpenAI-compatible `POST {LLM_BASE_URL}/chat/completions` with `LLM_API_KEY` and `LLM_MODEL`.
- **Guide §3 (M9 `/validate`):** Added optional evidence on the existing M9 request so M3 can do the distinct evidence-retrieval workflow step; if omitted, M9 still searches M6 itself.
- **Project §4 (M9):** Implemented operational feature proxies from evidence text. `n_sources` counts distinct card ids, `n_platforms` counts source labels, trend growth remains null without persisted dated M7 statistics, and risk/competition/language features are keyword counts. Review these proxies before interpreting scores.

### P1-9 critic

- **Guide §3 (M12 `/check`):** Added required `quote` to each claim; the Guide only lists claims and evidence ids. Added per-claim reason and injection flag to results. Confirm these response fields.
- **Guide §3 and Project §4 (M12):** No API shape is specified for the input rail, budget approval gate, evidence lookup, or approval decision. Added `/input/check`, `/budget/check`, and `/approval/{id}/decision` with request/response models in `services/critic/app.py`.
- **Guide §3 and Project §4 (M12):** M6 exposes only the documented `/search` route, not lookup-by-evidence-id. The critic searches with the cited IDs and requires exact returned ids; confirm this retrieval path with the M6 service.
- **Project §4 (M12):** The spec requires length limits and above-budget approval but gives no numerical limits or persistence contract. The input maxima in `config/critic.yaml` are adjustable operational defaults, and approval state is currently process-local pending the M2 `approvals` repository.
- **Guide §5:** Near-exact quote matching is defined here as Unicode NFKC/case-folded token normalization followed by an exact normalized substring match, or a `difflib.SequenceMatcher` ratio of at least 0.90 against token windows one token shorter, equal, or one token longer than the quote. This threshold and matching rule are implementation choices, not course-specified values.

### P1-10 AgenticOps and orchestrator

- **Guide §2.3 and §7:** The trace example has no page count or explicit fallback/approval/injection metric signal fields. Added `pages` and `signals` to the shared trace record so M13 can enforce page caps and report the requested counters.
- **Guide §7:** The spec requires token, page, step and cost caps but gives no numerical values. `config/agentops.yaml` leaves them unset; AgenticOps `/ready` and budget checks remain unavailable until the team sets positive limits.
- **Guide §2.3 and Figure 1:** The existing M2 `traces_index` schema is absent from this checkout. M13 creates a PostgreSQL table with `run_id`, `step_id`, metadata, path and JSONB record fields. Confirm this schema against the M2 migration before merging both services.
- **Guide §3 (M13), Guide §7:** Added `/budget/check` for M3 preflight; no budget-check endpoint or request shape is specified in the Guide.
- **Project §3.2 and Guide §3:** Added M3 `/validate`, `/validate/version2` requests and `changes_result` on clarifying questions. The caller marks whether the missing answer can affect the verdict; M3 asks only marked questions.
- **Project §3.2:** M3 calls M11 once before the challenge and again with critic-accepted objections because the workflow orders verdict before challenge while the verdict rules apply challenge adjustments. Confirm this two-pass interpretation with the M11 implementation.
- **Guide §2.3 and §7:** M10/M9 do not return token usage or cost in their documented response schema. M3 records usage only if a service supplies a `usage` object; otherwise those values are zero and token/cost budgets cannot be measured accurately yet.
- **Project §3.2 and M2 row:** Version-2 snapshots are process-local until the M2 run/version repository is available; restarting M3 loses the snapshots needed for incremental reruns.

### P1-11 Ideation

- **Guide §2.1 and Project §3.1:** Added `IdeaCard.gap_evidence_ids` so an M8 idea preserves its required gap citations through M3; not present in the Guide card JSON.
- **Guide §2.3 and §7:** Added `TraceRecord.prompt_versions` so the prompt registry versions used by M8/M3 remain attached to every run trace.
- **Project §3.1 and Guide §3:** M8 assumes M7 GET `/niches`, `/trends`, `/gaps` and M6 POST `/search` with a `query`; the guides do not state the M7 endpoint envelopes, so verify after merging M6/M7.
- **Project §3.1:** The configured round cap defaults to 3 (the spec maximum); the config may lower, but not exceed, that maximum.
- **Guide §3 (M3):** Added `starting_step_id` and `parent_step` to Validate requests so M8 and M3 can append to one M13 run trace without colliding on step IDs.

### P1-12 Gateway and UI

- **Guide §3:** The public API table names paths and purposes but does not define payloads for answers, approvals, what-if, comparison, or idea versions. Implemented the clearly stated public routes; answer/approval resume and comparison/version lookup remain unavailable until those contracts and M2/M3 repositories are agreed.
- **Guide §3 and Project §4 (M1):** M2 auth/profile service is absent from this checkout. Gateway temporarily stores accounts and profiles in a local SQLite file (`GATEWAY_DB_PATH`) so signup/login/profile can work standalone. Move this repository into M2 when its service is merged.
- **Project §2 (U2, U6, U8, U9) and Guide §3:** M2 history and complete evidence-linked UI integration are absent. M11 now has a response schema on `feat/verdict`; UI still needs verification against real results. Two-idea comparison requires M2 storage/contracts.
- **Project §2 (U3–U5):** No specified M3 answer/resume endpoint or approval protocol exists. Gateway `/answer` and `/approve` are present but return 501 until M3 implements a matching resume contract; live SSE uses M13 trace polling and is process-local for the terminal status.
- **Project §4 (M1):** The rate limit is an adjustable process-local default of 60 requests per minute per client address. The spec requires rate limiting but sets no rate or shared-storage requirement; confirm the operational setting and add Redis coordination when M2/Redis is integrated.
- **Guide §3 (POST `/ideas/{id}/whatif`):** No request shape is defined for applying a what-if. The UI requires the student to review a proposed change, places that text in the idea summary, then requests M3 version 2 with `changed_fields: ["idea"]`. Confirm whether a suggestion should update another idea field instead.

### P1-13 Containers and smoke test

- **Guide §§4.3–4.4:** M2/Profile, M4/Scouts, M5/Tools, M6/KB, M7/Analyst, and M11/Verdict implementations were absent at the original containerization time. M4, M5, and M11 have since been added on feature branches; M2, M6, and M7 remain Compose STUBs. Merge the implemented branches and rebuild before accepting readiness or a Validate run.
- **Guide §7:** M13's config has no numeric budget limits because the spec gives none. Its `/ready` remains unavailable until the team selects positive limits; no values were invented for Compose.
- **Guide §4.4:** Docker build context is the repository root so service images can copy shared schemas and code. Root `.dockerignore` is the active ignore file for Compose builds; each service also has `.dockerignore` for direct service-context builds.
- **Guide §4.3:** Compose contains PostgreSQL and Redis plus all 14 app service names, but the Redis instance is not yet wired into the gateway's temporary local account store; move that state to M2 before multi-replica use.

### P1-4 Verdict Engine (added 2026-12-04)

- **Project §5.2 and Guide §3 (M11):** M11 needs estimated build hours and a same-user duplicate assessment for the hard gates, but M9 currently emits neither. The M11 request therefore accepts ADDED `gate_inputs`; missing values stay `unknown` and produce `INSUFFICIENT EVIDENCE`. Decide how M9/M6 will provide these assessments from grounded data.
- **Project §5.2–5.3 and Guide §3:** The M8 Skeptic/M12 Critic objection contracts do not include the affected verdict dimension. M11 adjusts only accepted objections that carry a dimension; decide where that dimension is assigned and add it to the shared contract before expecting challenge score reductions in Validate.
- **Project §5.3:** “Smallest change” does not define a search domain. M11 uses the smallest single-dimension score increase in 0.1 steps, tied by dimension order, as documented in `docs/decisions/002-verdict-whatif.md`. Confirm this constrained search; the hypothetical still requires M9 rescoring and supporting evidence.

### P1-3 Tool Layer (added 2026-12-04)

- **Guide §3 (M5 `/fetch`):** The Guide names the endpoint but does not define its request/response fields. Added `url`, `run_id`, `method`, optional JSON `body`, and the response envelope in `libs/schemas`; see `docs/api/m5.md`.
- **Project §4 (M5), Guide §§3 and 5:** The spec requires a per-run page budget and cache TTL but gives no numeric values. `config/tools.yaml` currently sets 25 pages/run and 3,600 seconds; confirm or tune these operational defaults.
- **Guide §5:** The API sources have different published quota units. M5 caps GitHub by unauthenticated requests/hour and Product Hunt by requests/window; Product Hunt's official GraphQL quota is complexity-based, which M5 does not estimate. Upstream 429s are surfaced; confirm whether M4 should store rate-limit headers for scheduling/backoff.
- **Project §4 and Guide §5:** M5 keeps GitHub public-only by not attaching `GITHUB_TOKEN`, since an unrestricted PAT could expose private data. Confirm that public unauthenticated GitHub collection is sufficient; if a token is required, scope and enforce it to public data only.
- **Guide §9.3:** M5 code, Compose cache volume and unit tests are present, but the Kubernetes NetworkPolicy that restricts internet egress to M5 remains Person 2/M14 work.
