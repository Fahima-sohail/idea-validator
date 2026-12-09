# Handoff to Person 2

## Latest verified state (2026-12-06)

- Live local Kind cluster `idea-validator`: all 15 deployments (14 application services plus Redis) reported desired=1, ready=1, and Postgres accepted connections after setting 15-second readiness-probe timeouts for KB, Orchestrator and Ideation. Direct `/health` and `/ready` checks passed for all 14 application services; no claim is made about an external/hosted cluster.
- Calico NetworkPolicy script passed on the live cluster: `DNS_OK`; non-M5 public egress was blocked; M5 tools reached the public URL with HTTP 200. Script cleaned up its probe resources.
- Rollout/undo plumbing was exercised and recorded in `evidence/k8s_rollout_rollback_2026-12-06.txt`. The test rolled the same image revision forward and undid to the same prior image; it verifies the mechanism, not rollback to a different application build. Screenshots remain uncollected.
- Live M6 KB currently has 10 indexed GitHub cards only. A real retrieval run against 20 Codex-authored provisional queries produced Recall@5=1.0, MRR@10=0.8958, valid card-ID rate=1.0 and mean latency=474.37 ms (`eval/retrieval/results_codex_provisional.json`). Query authorship and 10-card corpus mean this is a functional diagnostic, not the required human-authored, representative-corpus quality evaluation.
- The fine-tuned local Q4 scorer was run against the 36 held-out DRAFT rows. It returned valid responses and supplied evidence IDs on all 36; exact agreement with stored hosted-model DRAFT labels was 0.1944, MAE=2.0278, average latency=23,764.71 ms. This comparison is explicitly provisional and is not accuracy against human labels. Base-model comparison was not run because its weights were unavailable.
- AgentOps `/evaluation` serves the combined model/retrieval report; the dashboard displays comparison, score-shift by all six dimensions, provisional retrieval metrics and a provisional score-shift alert. On 2026-12-06 the user approved the stored hosted-model DRAFT scores as a provisional reference baseline. The initial operational rule flags any dimension whose mean absolute score shift is at least 1.0 rubric point, compared over the same held-out DRAFT examples. This is a same-example model comparison, not temporal/population drift or human-ground-truth accuracy (Project §4 M13; Guide §§7, 10). The live report is stored in a cluster ConfigMap generated from the local report; do not treat that as durable production artifact management.
- M13 caps are temporarily set to 20,000 tokens, 25 pages, 50 steps and $1.00. Guide §7 specifies cap categories but not these values; team approval is still required.
- Focused tests after the dashboard changes: `17 passed, 1 warning in 0.95s`. Final full suite rerun outside the restricted socket sandbox: `114 passed, 3 skipped, 1 warning in 7.36s`. The first sandboxed attempt exposed the config-source/configmap mismatch (now corrected) and could not bind loopback mock servers; the unrestricted rerun passed.

Initial audit recorded 2026-12-03 on `chore/handoff`; follow-ups are on `feat/verdict`, `feat/tools`, `feat/scouts`, `feat/profile`, `feat/kb`, and current `feat/analyst` work. Source evidence is the local repository, full/targeted tests, the recorded Docker Compose smoke run below, live service probes, and isolated Postgres/Redis integration tests. The stack is not an end-to-end working product.

## What works

- M1 gateway and UI images start and answer `/health` and `/ready`. The gateway has signup/login, M2-backed profile routes, input schemas, a process-local rate limit, workflow routes, SSE trace polling, and metrics. M1 signs JWTs; M2 stores user hashes and profiles in Postgres.
- M2 on `feat/profile` provides layered routes/services/repositories, Argon2id password hashes, Guide Figure 1 migrations, Redis versioned cache entries and visible hit/miss logs. Against isolated Compose Postgres/Redis, `tests/test_profile.py` passed 3/3 including cache misses on changed profile/rubric versions and migration up/down/up. The M1 signup/login/profile flow returned HTTP 201/200/200. Cache clients in M3/M6 remain to be wired.
- M3 has testable Validate/Discover state machines and retry/timeout behavior. M11 is implemented on `feat/verdict`; Validate still lacks grounded gate assessments for estimated hours and duplicate checks. Live M6 is ready but its corpus is only 10 cards. M13's temporary caps are set; the team still needs to approve them.
- M11 on `feat/verdict` implements the deterministic YAML-configured rules, with 18 targeted tests and live container checks passing.
- M5 on `feat/tools` now mediates API fetches through an exact host allow-list, robots check, per-domain rate window, disk cache, page budget and sanitizer. Its 12 local mock-server tests pass. Rebuilt image `tools-local` returned `/health` 200, `/ready` 200, rejected a non-allow-listed domain with HTTP 403, and exposed all three counters at `/metrics`.
- M4 on `feat/scouts` provides an on-demand CLI for HN, public GitHub repository search, and Product Hunt. It calls only M5 `/fetch`, writes public-only JSONL, and has fixture tests for each source, empty results, malformed items, and retries. Live counts and failures are recorded in `docs/scouts.md`: 10 GitHub rows; HN denied by robots; Product Hunt returned 401 pending `PRODUCTHUNT_TOKEN`. No Kubernetes CronJob was created.
- M6/M6i code provides Postgres tables/migration, repeatable JSONL ingestion, SQLite-Vec persisted vectors, FTS5 keyword search, reciprocal-rank reranking, source/date/niche filters and fixture coverage. BGE is running in the local cluster; current live count is 10 indexed GitHub cards. The 1,500-card/3-source goal is unmet.
- M7 code on `feat/analyst` groups source-provided niche labels, persists monthly stats, computes configured trend/gap indicators and reports missing-date coverage. Fixture tests cover rising/flat/saturated, gap criteria and date coverage; real top niches/gaps cannot be listed without real M6 cards.
- The current M6 fixture run is `5 passed in 5.74s`. The full suite did not complete here: it hung in the existing async critic route test because Windows `asyncio` could not create its local socketpair in this restricted environment; the timeout stack was captured from `socket.accept()` in `_fallback_socketpair`.
- M8, M9, hosted M10 interface, M12 and M13 core code are present in the main baseline. The full repository suite passed after the M5 retry-header addition: `python -m pytest -q` → `61 passed in 30.90s`.
- After the M4 implementation, `python -m pytest -q` passed with `69 passed in 15.77s`; this is the latest full-suite result on `feat/scouts`.
- After M2 and Gateway integration, `python -m pytest -q` passed with `69 passed, 3 skipped in 19.08s`. The three skips are the DB-dependent M2 tests, which passed separately against isolated Compose services (`3 passed in 2.91s`).
- M2's targeted integration suite passed against isolated Compose services: `3 passed in 2.91s`; its container built and `/ready` passed. A live Gateway→M2 signup/login/profile read-write flow returned HTTP 201/200/200.
- Docker Compose has Postgres, Redis and the 14 application service names. At the recorded smoke run, six services were still STUBs; the current branch has M5 and M11 implementations but still cannot complete a real verdict.
- The combined M6+M7 fixture command `python -m pytest tests/test_analyst.py tests/test_kb.py -q` passed with **8 passed in 7.35s**; this is fixture-only and not a real data report.
- Dataset scaffolds are on separate branch `feat/datasets` at `16cb68a`; they contain no real-card examples, ideas or queries pending sufficient M6 data.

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
| profile (M2) | `profile:8000` | implemented on `feat/profile`; M3/M6 cache use pending |
| orchestrator (M3) | `orchestrator:8000` | implemented, blocked by dependencies |
| scouts (M4) | `scouts:8000` | implemented on `feat/scouts`; scheduled CronJob remains Person 2 |
| tools (M5) | `tools:8000` | implemented on `feat/tools`; container health/ready verified |
| kb (M6) | `kb:8000` | ready in local Kind; BGE cache initialized; 10 cards indexed |
| analyst (M7) | `analyst:8000` | ready in local Kind; analytics scope limited by 10-card KB |
| ideation (M8) | `ideation:8000` | implemented, integration gaps |
| validators (M9) | `validators:8000` | implemented; direct supplied-evidence path can call M10 without M6 search |
| scorer (M10 interface) | `scorer:8000` | hosted interface and optional llama.cpp GGUF Compose profile run on the Mac; M10 `/score` and direct supplied-evidence M9 `/validate` returned HTTP 200 |
| verdict (M11) | `verdict:8000` | implemented on `feat/verdict`; rebuild required |
| critic (M12) | `critic:8000` | implemented; approval persistence STUB |
| agentops (M13 core) | `agentops:8000` | ready locally with provisional caps; serves provisional model/retrieval report |
| postgres | Compose `postgres:5432`; host `127.0.0.1:5433` | host mapping loopback-only for local integration tests |
| redis | Compose `redis:6379`; host `127.0.0.1:6380` | host mapping loopback-only for local integration tests |

Gateway and UI are published for app use; Postgres and Redis have loopback-only development ports. All other application services listen on container port 8000.

### Environment variables

Compose-required: `IMAGE_TAG`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`. `.env.example` also names `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `PUBLIC_API_BASE_URL`, `SCORER_BACKEND`, `GATEWAY_RATE_LIMIT_PER_MINUTE`, `M2_CACHE_TTL_SECONDS`, `PROFILE_BASE_URL`, `GITHUB_TOKEN`, and `PRODUCTHUNT_TOKEN`. `GITHUB_TOKEN` and `PRODUCTHUNT_TOKEN` are source-specific credentials; do not commit `.env`.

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

- M6 is running in the local Kind cluster with the BGE model cache initialized and 10 existing GitHub cards indexed. The 1,500-card, three-source target remains unmet; M7 reports cover only the available small corpus.
- Local Compose M6 now also indexes the partner checkpoint: 44 distinct cards and 44 exact evidence chunks were added from `finetune/data/draft.jsonl` on 2026-12-06. A live M6 search for `coding agents` returned five `partner_checkpoint` evidence hits. These entries have no original URLs/platform fields, so this is an excerpt index for Discover, not the complete source-backed M6 corpus or retrieval-quality evaluation.
- STUB: the partner fine-tuning checkpoint can be indexed as exact evidence excerpts for local Discover (`partner_checkpoint`), but it has no original URLs/platform fields. It is only a retrieval aid from `finetune/data/draft.jsonl`, not the full M6 source corpus; replace it with the partner's original URL-backed collection before claiming source-linked, representative retrieval.
- M10 local runtime: CPU Transformers startup passed `/health` and `/ready`, but DRAFT-row `/score` exceeded 300 seconds and a 128-token retry exceeded 240 seconds. The user produced a 0.92 GiB Q4_K_M GGUF in Colab; the optional llama.cpp Compose profile is now running on the Mac with one parallel slot. M10 `/score` returned HTTP 200, and the M9 `/validate` route returned HTTP 200 with six dimension outputs. Keep the GGUF outside Git. Outputs contain unsupported/contradictory claims and remain protocol-only, not accuracy evidence.
- M10t fine-tuning: the user completed an exploratory two-epoch Colab LoRA run and merged-model export on the 264-row checkpoint. `eval/labelled/codex_provisional_dimension_scores.jsonl` contains Codex-assigned provisional decisions for the 36 held-out rows, with abstentions where the supplied evidence cannot support a rubric score. These are AI judgments, not human labels; all source DRAFT rows remain `checked: false`, so Guide §6.3 comparison against human scores is still outstanding and Guide §6.1's 300-example/60-human-checked-label requirement is unmet.
- M9→M10 local quantized integration: increased M9/M10 timeouts, made failure abstentions schema-valid, and set llama.cpp to one parallel slot after its KV cache failed under concurrent requests. The final live smoke returned HTTP 200 with all six dimensions. Do not use its scores as valid results: for example, `demand_pain=5` conflicts with the rubric's five-source/two-platform/growth anchor when the request has one source, one platform, and no trend value; the risk reason also contradicts its score. The 264 rows remain unchecked, so model quality is unverified and Guide §6.3 evaluation remains pending.
- 2026-12-06 Validate failure follow-up: Compose scorer and llama.cpp were in separate project networks, so scorer logs showed DNS `ConnectError`. Added the external `idea-validator-scorer` network to both services and moved the existing llama.cpp container onto it; stopped the duplicate model container. M10 protocol smoke returned HTTP 200. Prompts exceeded the original 2,048-token context, and M3's default 8-second call deadline was shorter than CPU inference; raised model context to 4,096 and validation deadlines (M9 210 seconds, M3 260 seconds, Gateway 270 seconds). A live internal Validate run then returned M9 HTTP 200 after 183 seconds, but only one dimension scored before the remaining M10 requests timed out; M11 rejected abstentions with HTTP 422. M11 now handles abstentions as `INSUFFICIENT EVIDENCE`, and the UI labels missing dimensions without fake scores. This is an operational fallback, not acceptable scoring quality or a successful full six-score validation.
- Latest Validate trace: fixed the M8 configuration failure by passing `LLM_*` into the Compose Orchestrator and falling back to `SCORER_LLM_*`; `LLM_TIMEOUT_SECONDS` defaults to 45. Live run `validate-fixed-skeptic-20261206` completed HTTP 200 with 10 partner-checkpoint evidence items and one Skeptic objection; M11 returned `INSUFFICIENT EVIDENCE`. All six M10 dimensions abstained because scorer calls returned HTTP 500 with HTTPX `ReadTimeout` from the one-slot local llama.cpp service. A serial real M10 request also exceeded 220 seconds. Thus the Validate workflow no longer returns `Workflow error: RuntimeError`, but useful six-dimension scoring remains blocked by local inference latency; do not present this run as a successful score evaluation (Project §§3.1, 3.2, 5; Guide §§2.3, 3).
- Final local Compose validation after the fallback and M8 JSON fixes: run `validate-partner-data-jsonrepair-20261206` returned HTTP 200, workflow `complete`, and no workflow error. M6 returned 10 exact partner-checkpoint evidence excerpts. Three of six score dimensions were scored; demand_pain, feasibility and learning abstained. M11 returned `INSUFFICIENT EVIDENCE`: the Project §5.2 evidence gate found 10 source cards but only one platform, and the three abstentions prevent a complete weighted score. M8 returned successfully through M5. This confirms the app flow now completes; it does not turn the incomplete, single-platform excerpt corpus into sufficient evidence or human-validated model quality. New behavior: M9 tries local first for up to 60 seconds, then serialized hosted fallback through M5, validates cited IDs, permits one JSON repair, and displays model/fallback provenance. M5 keeps the API key and enforces the exact configured Groq host plus the M3 run budget. The user must add authentic URL/platform provenance and source material with problem/feasibility/learning evidence before this idea can satisfy the specified gates (Project §5.2; Guide §§3, 6.3).
- M13 trace dashboard is implemented in `services/agentops/dashboard.html`, with trace-derived metrics and summaries. `/evaluation` serves the local provisional comparison/report and the dashboard renders per-dimension score shifts. The user-approved provisional baseline and initial one-point threshold are recorded in `eval/labelled/drift_policy.json`; because labels are unchecked DRAFTs and there are no multiple dated windows, this is a provisional same-example model score-shift alert, not a temporal drift conclusion or human accuracy result (Guide §§7, 10). The GitHub retrieval quality gate and Jenkins nightly evaluation remain `STUB:` in `.github/workflows/pr-checks.yml` and `scripts/check_eval.sh` until a representative query corpus, human-checked labels and approved baseline contract exist. Operational budget caps are provisional local values; team approval is needed.
- M14 foundation includes Kind/Calico manifests, NetworkPolicy tests, GitHub Actions, Jenkins, and a runbook. Local cluster readiness, Calico egress behavior, and rollout/undo plumbing were verified on 2026-12-06. Hosted CI/Jenkins state and submission screenshots have not been verified/captured in this session.
- M2 service and versioned cache endpoints are implemented; M3 verdict and M6 retrieval do not yet call the cache. M1 account/profile integration must be verified end to end.
- M12 approval persistence and M3 version-2 snapshots remain process-local until their M2 repositories are wired.
- STUB: Gateway History now includes both Validate and Discover results, but the list is still process-local and is lost when Gateway restarts; durable idea/run history still needs the M2 repository.
- STUB: M12 Challenge now exact-fetches cited IDs and conservatively checks claim terms against the quoted evidence; it is not a full semantic entailment model, so general claim-check accuracy still needs reviewed examples.
- M1 answer/approval resume, idea version lookup and comparison routes currently return 501 where the corresponding contracts/backends are not implemented.
- The raw source snapshot has 10 GitHub rows and no successful HN/Product Hunt rows; it is not a KB or 1,500 idea cards. The live M6 index currently contains 10 cards, as recorded in the latest verified state above. HN is denied by M5 robots checks and Product Hunt needs a valid API token; do not bypass robots.

## Known bugs and limits

- The recorded pre-M11 Compose smoke had seven `/ready` failures. On `feat/verdict`, M6, missing gate assessments (estimated hours and duplicate assessment), and positive M13 budget limits remain Validate blockers. Compose has not yet been rebuilt to verify M11 readiness.
- The prior local Compose PostgreSQL query returned only `traces_index`; the new M6 migration has not been applied in this session because Docker Desktop was unavailable. `data/raw/github/2026-12-04.jsonl` has 10 rows, but there is no queried KB card count from this session. This is unavailable database evidence, not a measured zero-card KB.
- The current `finetune/data/draft.jsonl` checkpoint contains 264 rows from 44 cards: 228 train and 36 test rows, split by idea with no overlap. All labels remain unchecked DRAFTs; the separate Codex scoring file is explicitly not human ground truth. The 300-example and 60-human-checked-label requirements and the 30 evaluation candidates remain unfulfilled. A 20-query retrieval run exists, but its provisional queries were authored by Codex and evaluated against only 10 cards; the broader retrieval quality requirement is not yet evidenced. The zero-row note on older `feat/datasets` history is historical, not the current checkpoint state.
- Gateway auth/profile persistence now uses M2 Postgres, and M2 cache uses Redis. M3/M6 have not connected as cache clients; gateway JWT signing is process-local if `JWT_SECRET` is unset, and workflow/session records remain process-local.
- Do not use the smoke-only synthetic request as a product result; it failed before a verdict.

## Suggested Person 2 order

1. Merge M2 and agree its trace-index migration with M13; wire M2 repositories for M12 approvals and M3 version-2 snapshots. Connect M3 verdict and M6 retrieval paths to the versioned Redis cache.
2. Merge M11, M5, M4, M2, then M6 in the stacked branch order (`feat/verdict` → `feat/tools` → `feat/scouts` → `feat/profile` → `feat/kb`). Supply a valid `PRODUCTHUNT_TOKEN`; collect through official/robots-permitted endpoints. Download the approved BGE model on a network-enabled machine. Then query real card counts and continue collection toward 1,500 across 3 sources before producing any model/evaluation examples.
3. Have M9/M6 provide grounded estimated build hours and duplicate assessments to M11; configure explicit, team-approved positive M13 budget caps.
4. Review/merge M7, then wire M8/M9 to real niche, gap and trend responses; rerun Validate and Discover workflows with real cards.
5. Build M10 local serving and M10t fine-tuning using reviewed real-card examples, then compare hosted/base/fine-tuned outputs and report confusion matrices.
6. Run the platform steps in `docs/platform.md`; measure workload resources with `kubectl top`, configure protected `main` and Jenkins credentials, then capture the pending evidence in `docs/SCREENSHOT_CHECKLIST.md`.

Keys/credentials needed for that work: `LLM_API_KEY` for hosted scoring/ideation; `GITHUB_TOKEN` if the official GitHub API usage chosen needs authenticated quota; `PRODUCTHUNT_TOKEN` for Product Hunt API access. The GitHub repository account must be able to configure branch protection/actions and Jenkins credentials. No secret value is stored in this document.

## Open questions

The P1-8 through P1-13 items below are copied from `docs/OPEN_QUESTIONS.md` on the `chore/handoff` baseline. M11, M5, M4 and M2 follow-up questions are included below from their feature branches.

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
- **Guide §7:** The spec requires token, page, step and cost caps but gives no numerical values. Temporary local values are configured in `config/agentops.yaml`; the team must approve/replace them before using these as project policy.
- **Guide §2.3 and Figure 1:** M2's migration combines the Figure 1 trace summary columns with the per-step `TraceRecord` fields used by M13. Confirm this combined schema against the deployed database before merging both services.
- **Guide §3 (M13), Guide §7:** Added `/budget/check` for M3 preflight; no budget-check endpoint or request shape is specified in the Guide.
- **Project §3.2 and Guide §3:** Added M3 `/validate`, `/validate/version2` requests and `changes_result` on clarifying questions. The caller marks whether the missing answer can affect the verdict; M3 asks only marked questions.
- **Project §3.2:** M3 calls M11 once before the challenge and again with critic-accepted objections because the workflow orders verdict before challenge while the verdict rules apply challenge adjustments. Confirm this two-pass interpretation with the M11 implementation.
- **Guide §2.3 and §7:** M10/M9 do not return token usage or cost in their documented response schema. M3 records usage only if a service supplies a `usage` object; otherwise those values are zero and token/cost budgets cannot be measured accurately yet.
- **Project §3.2 and M2 row:** Version-2 snapshots are process-local until the M2 run/version repository is available; restarting M3 loses the snapshots needed for incremental reruns.

### P1-11 Ideation

- **Guide §2.1 and Project §3.1:** Added `IdeaCard.gap_evidence_ids` so an M8 idea preserves its required gap citations through M3; not present in the Guide card JSON.
- **Guide §2.3 and §7:** Added `TraceRecord.prompt_versions` so the prompt registry versions used by M8/M3 remain attached to every run trace.
- **Project §3.1 and Guide §3:** M8 assumes M7 GET `/niches`, `/trends`, `/gaps` and M6 POST `/search` with a `query`. M7 response envelopes are documented in `docs/api/m7.md`; verify the existing M8 adapter against them after merging.
- **Project §3.1:** The configured round cap defaults to 3 (the spec maximum); the config may lower, but not exceed, that maximum.
- **Guide §3 (M3):** Added `starting_step_id` and `parent_step` to Validate requests so M8 and M3 can append to one M13 run trace without colliding on step IDs.

### P1-12 Gateway and UI

- **Guide §3:** The public API table names paths and purposes but does not define payloads for answers, approvals, what-if, comparison, or idea versions. Implemented the clearly stated public routes; answer/approval resume and comparison/version lookup remain unavailable until those contracts and M2/M3 repositories are agreed.
- **Guide §3 and Project §4 (M1/M2):** M1 now delegates signup/login/profile to M2. Gateway JWT signing remains process-local when `JWT_SECRET` is unset; set that secret before deployment.
- **Project §2 (U2, U6, U8, U9) and Guide §3:** M2 history and complete evidence-linked UI integration are absent. M11 now has a response schema on `feat/verdict`; UI still needs verification against real results. Two-idea comparison requires M2 storage/contracts.
- **Project §2 (U3–U5):** No specified M3 answer/resume endpoint or approval protocol exists. Gateway `/answer` and `/approve` are present but return 501 until M3 implements a matching resume contract; live SSE uses M13 trace polling and is process-local for the terminal status.
- **Project §4 (M1):** The rate limit is an adjustable process-local default of 60 requests per minute per client address. The spec requires rate limiting but sets no rate or shared-storage requirement; confirm the operational setting and add Redis coordination for multi-replica deployment.
- **Guide §3 (POST `/ideas/{id}/whatif`):** No request shape is defined for applying a what-if. The UI requires the student to review a proposed change, places that text in the idea summary, then requests M3 version 2 with `changed_fields: ["idea"]`. Confirm whether a suggestion should update another idea field instead.

### P1-13 Containers and smoke test

- **Guide §§4.3–4.4:** M2/Profile, M4/Scouts, M5/Tools, M6/KB, M7/Analyst, and M11/Verdict implementations were absent at the original containerization time. M2, M4, M5, M6, M7 and M11 code are now on feature branches. Merge and rebuild before accepting readiness or a Validate run; M6/M7 still need real data and model readiness.
- **Guide §7:** M13's local configuration uses provisional positive cap values to unblock readiness; the spec supplies no numeric values, so team approval remains open.
- **Guide §4.4:** Docker build context is the repository root so service images can copy shared schemas and code. Root `.dockerignore` is the active ignore file for Compose builds; each service also has `.dockerignore` for direct service-context builds.
- **Guide §4.3:** Compose contains PostgreSQL and Redis plus all 14 app service names; M2 uses both stores, but M1's rate limiter and M3/M6 cache consumers remain process-local/unwired.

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

### P1-6 Knowledge Base and Ingestion

- **Project §4 and Guide §§2–3:** `feat/kb` adds M6/M6i code and fixture tests. Applying the migration and running real ingestion still require reachable Postgres and BGE model weights.
- **Project §4 (M6i):** Current raw collection has 10 GitHub records only; the 1,500-card/3-source target remains unmet. HN is denied by M5 robots checks and Product Hunt returned 401. Supply a valid `PRODUCTHUNT_TOKEN`; do not bypass robots for HN.
- **Guide §3:** M6's added search contract fields and vector/ranking choices are recorded in `docs/api/m6.md` and `docs/decisions/001-kb-stack.md`.

### P1-7 Niche and Trend Analyst

- **Project §4 (M7), Guide §3:** `feat/analyst` exposes the new M7 JSON envelopes; see `docs/api/m7.md`. Niche labels are source-provided; trend and gap definitions are documented as project choices in `docs/decisions/003-analyst-rules.md` and `config/analyst.yaml`.
- **Project §4 (M7):** Fixture tests pass, but the requested real top 10 niches, five gaps and missing-date share cannot be reported until real M6 cards exist.

### P1-5 Profile and Cache

- **Guide §3 and Figure 1:** The Guide specifies M2 tables but no internal route contract. Added `POST /users`, `POST /users/authenticate`, profile GET/PUT, and versioned cache GET/PUT in `services/profile/routes.py`, using ADDED shared request/response schemas. Confirm these internal paths and envelopes with M1/M13 integration.
- **Guide Figure 1 and Guide §2.1:** `StudentProfile` uses `hours_per_week` and `team_size`, while the Figure 1 table names `hours` and `team`. M2 stores the JSON schema fields in those Figure 1 columns and adds `weeks_available`, `compute`, and `interests` from the Guide profile example. Confirm this mapping.
- **Project §4 (M2):** Added `profiles.version` so cache keys can include the profile version; this storage field is not shown in Figure 1. Redis cache keys include this version and the supplied rubric version. M2 defaults `M2_CACHE_TTL_SECONDS` to 3,600 seconds because no TTL value is specified; tune it if needed.
- **Guide Figure 1, Guide §2.3, M13:** `traces_index` combines Figure 1's `run_id/cost/latency/status` with the per-step fields consumed by M13. The migration adds summary columns to an existing M13-created trace table, and M13 writes them when indexing. Confirm the merged schema before deployment.
- **Project §4 (M2):** M1 delegates account/profile persistence to M2; JWT signing remains in M1. M2's user routes are internal-network endpoints and have no route-level service token; M14 NetworkPolicy must restrict access to the gateway.
- **Project §4 (M2), M3/M6:** The versioned cache API is implemented, but M3 verdict and M6 retrieval callers are not wired to it yet. Agree the cache key identity/invalidation fields with those services before relying on cache hits in production.
- **Project §4 (M2), M1:** M1 issues stateless JWTs after M2 password verification. There is no persisted session/revocation table; confirm that stateless JWT logout/revocation behavior is sufficient for the assignment.
