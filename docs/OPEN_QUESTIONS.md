# Open questions

## P1-6 Knowledge Base and ingestion

- **Guide §3 (M6 `/search`):** The Guide says “query with filters” but gives no request/response envelope or exact filter field names. Added `SearchRequest`/`SearchResponse` with `query`, `date_from`, `date_to`, `source`, `niche`, `limit`, and evidence/freshness/coverage; documented in `docs/api/m6.md`.
- **Project §4 (M6):** The project requires retrieval quality on at least 20 hand-written queries but does not give a ranking formula. Implemented vector plus FTS5 reciprocal rank fusion. A provisional 20-query functional run exists, but its queries were authored by Codex and its corpus is only 10 GitHub cards; the team should review the queries and repeat on a representative corpus before calling quality measured.
- **Project §4 (M6i):** The target is at least 1,500 cards from at least 3 sources. Current raw snapshot contains only 10 GitHub rows. HN requests are denied by the M5 robots policy and Product Hunt returned HTTP 401; successful collection requires a valid `PRODUCTHUNT_TOKEN` and a permitted official-source path for HN. No cards were fabricated.
- **Guide §2 and Project §4 (M6i):** Chosen model BAAI/bge-small-en-v1.5 is listed by FastEmbed as 384-dimensional and 0.067 GB. A real embedding attempt failed because this environment cannot resolve `huggingface.co`; the model must be downloaded into ignored `.cache/fastembed` on a network-enabled machine before production ingestion/search readiness can be verified. See `docs/decisions/001-kb-stack.md`.
- **Guide §2 (evidence item) and Project §5.2:** Added `name` to M6 evidence responses so Discover can show a readable title. M9 now counts only URL-backed records and excludes the `partner_checkpoint` import label from platform totals; verify future source labels always identify actual publishing platforms.
- **Project §§4–5.2:** M11 requires an estimated build-hours value and a same-user duplicate assessment, but the spec does not define how to calculate either. `FeatureComputer` currently does not produce `estimated_hours` or `duplicate_found`. Choice: keep those gates `unknown` until the team defines and records a defensible estimator/assessment; do not invent values. The feasibility feature set now includes the profile's stated `compute` field, which was previously omitted.

## Partner checkpoint retrieval (2026-12-06)

- **Project §3.1; Guide §3 (M8/M6):** The PR #20 checkpoint has exact card IDs and evidence excerpts but no original source URL/platform metadata. Added a clearly labeled `partner_checkpoint` excerpt index for local Discover and `retrieved_evidence` in the M8 response so exact retrieval hits remain visible even when no idea is proposed. The original source links and full source corpus are still needed for complete M6 provenance; do not report this excerpt index as the full partner collection or representative retrieval evaluation.
- **Project §3.1:** The Guide names Discover's behavior but does not define an evidence array on its response. `retrieved_evidence` is an ADDED response field that exposes the exact M6 hits to the UI; confirm this envelope with the team if strict API conformance is required.

## P1-7 Niche and Trend Analyst

- **Project §4 (M7), Guide §3:** Guide §3 does not define M7 request/response envelopes. Added `GET /niches`, `GET /trends`, and `GET /gaps` with shared response records; implementation and exact payloads are in `docs/api/m7.md`.
- **Project §4 (M7):** The spec does not define trend/gap thresholds or term lists. The implementation's rising/flat/saturated rule and complaint/demand gap proxy are our definitions in `docs/api/m7.md`, with editable thresholds in `config/analyst.yaml`.
- **Project §4 (M7):** Real top-ten niches, five gaps, and missing-date share cannot be reported until M6 migration/cards are available. Current branch tests use a small synthetic fixture and are not real analysis results.
- **Guide Figure 1 and Project §4 (M7):** Added `cards.niche_id` and a foreign key to `niches` so each assigned card links to the persisted M7 niche; added in Alembic revision `004_card_niche_link`. This relational field is not shown in the card JSON example and is recorded as an implementation field.

## Platform foundation (Guide §§8–9.3, Project §4 M13–M14)

- **Guide §9.1:** The API gateway autoscaler is required, but target utilization and minimum/maximum replicas are not specified. No HPA was added until the team chooses those values.
- **Guide §9.1–9.2:** Resource requests/limits reuse the example in Guide §9.2 because measured values (`kubectl top`) are unavailable without a running cluster. Measure and tune before treating them as final.
- **Guide §9.1:** PVC requests are initial local-development defaults, not requirements or measured capacity. Confirm storage class and sizing for the target cluster.
- **Guide §9.1:** The vector-store product and M6 persistence contract are not defined in this checkout. Add a vector database only after M6 is selected/merged.
- **Guide §9.2:** The example Scout CronJob uses `--source hn`, but the current M4 service is a stub and its command contract is unavailable. Do not schedule it until M4 implements and documents that CLI.
- **Guide §9.1 and Figure 3:** Ingress class, hostnames, and DNS/TLS are cluster-specific and not defined. The sample Ingress hosts need confirmation for the actual cluster/controller.
- **Guide §8:** Retrieval quality thresholds and the required hand-written query provenance are not specified. A local 20-query retrieval run exists in `eval/retrieval/results_codex_provisional.json`, but its queries were authored provisionally by Codex against only the 10 currently available GitHub cards; it is a functional check, not the required real-corpus retrieval-quality evaluation. See Guide §6.1 for the corpus/data prerequisites.
- **Project §4 M13, Guide §§7 and 10:** The spec asks for evaluation/drift reports but does not define a baseline or drift threshold. On 2026-12-06 the user approved a provisional reference baseline: stored `openai/gpt-oss-20b` DRAFT scores compared with the fine-tuned model on the same held-out rows in `eval/labelled/results_finetuned_vs_hosted_draft.json`. The initial operational threshold is a per-dimension mean absolute score shift of 1.0 point (one full rubric score step); it is an explicit project choice, not a course-prescribed value. The report is labeled `PROVISIONAL_ALERT` when any dimension meets/exceeds that threshold. This same-example model comparison is not temporal/population drift and is not human-ground-truth accuracy: the 36 rows span 6 ideas and are unchecked DRAFT labels. Revisit the policy when human-checked labels and multiple dated evaluation windows are available.
- **Guide §9.1:** The GHCR image namespace in the workflow is based on the configured repository owner. Confirm package visibility and Jenkins credentials before publishing/deploying.

## P1-8 scorer

- **Guide §3 (M5 `/fetch`, M9 `/validate`, M10 `/score`):** The Guide does not specify an automatic scorer failover contract or hosted-provider hostname/auth policy. Added M9 local-first scoring with hosted fallback through M5; the current exact API allow-list is `api.groq.com`, and M5 attaches the configured key only for the exact `LLM_BASE_URL` host. A local-score timeout is 60 seconds and hosted API timeout is 90 seconds by default. Fallback model/provider is exposed in validation output and the UI. Confirm these operational choices; no fallback is attempted if the provider is unconfigured or the returned JSON/evidence IDs fail validation.
- **Guide §3 (M5/M8):** Compose routes M8 hosted prompts through M5, using the M3 run ID for fetch-budget accounting; the API key remains only in M5. M8 requests JSON mode and retries one malformed response with a schema reminder. The provider API and same per-run budget apply. Discover-stage timeout defaults may need tuning if hosted rate limits require long `Retry-After` delays.

- **Project §4 (M9), Project §5.1 (six dimensions), Guide §3 (M10 `/score`), Guide §10:** M9 names four scorers but the verdict has six dimensions. Implemented a fifth scorer group for Learning, as requested. Confirm whether Learning should remain a separate fifth scorer.
- **Guide §3 (M10 `/score`):** The request only specifies rubric, idea and evidence, but M9 must send computed features. Added optional `computed_features` to `ScoreRequest` and service calls. Confirm this contract addition.
- **Guide §3 and Guide §2.2:** No abstention JSON shape is given. Added `ScoreAbstention` with `abstained`, `dimension`, `reason`, `rubric_version`.
- **Project §5.1 and Guide §10:** The current raw snapshot is only 10 GitHub rows and not a set of 1,500 indexed cards. Rubric examples tied to real source card ids, all-level worked examples and the required draft labels remain pending sufficient real KB data.
- **Guide §3 (M6 `/search`), Guide §3 (M10 `/score`):** The M6 request/response envelope is now in `libs/schemas/models.py` and `docs/api/m6.md`; those request/response field names were added because the Guide does not list them. M9 currently sends `{"query": ...}` and accepts `evidence` or `items`; verify the integration after merging M6.
- **Guide §6.2:** Hosted endpoint protocol is unspecified. M10 currently assumes OpenAI-compatible `POST {LLM_BASE_URL}/chat/completions` with `LLM_API_KEY` and `LLM_MODEL`.
- **Guide §6.2:** The Colab notebook records the actual PyTorch version in the generated `settings.json`; use that exact `torch` value as the local image build argument. The local CPU image loads successfully, but one real DRAFT-row score request exceeded 300 seconds and a 128-token retry exceeded 240 seconds. The scorer now selects MPS for native Apple Silicon if available; its PyTorch wheel was not installed in this session, so MPS is unverified. The response model label defaults to `qwen2.5-1.5b-instruct-lora-264` to distinguish this fine-tuned artifact from the base model.
- **Guide §3 (M9 `/validate`):** Added optional evidence on the existing M9 request so M3 can do the distinct evidence-retrieval workflow step; if omitted, M9 still searches M6 itself.
- **Project §4 (M9):** Implemented operational feature proxies from evidence text. `n_sources` counts distinct card ids, `n_platforms` counts source labels, trend growth remains null without persisted dated M7 statistics, and risk/competition/language features are keyword counts. Review these proxies before interpreting scores.

## P1-9 critic

- **Guide §3 (M12 `/check`):** Added required `quote` to each claim; the Guide only lists claims and evidence ids. Added per-claim reason and injection flag to results. Confirm these response fields.
- **Guide §3 and Project §4 (M12):** No API shape is specified for the input rail, budget approval gate, evidence lookup, or approval decision. Added `/input/check`, `/budget/check`, and `/approval/{id}/decision` with request/response models in `services/critic/app.py`.
- **Guide §3 and Project §4 (M12):** M6 exposes only the documented `/search` route, not lookup-by-evidence-id. The critic searches with the cited IDs and requires exact returned ids; confirm this retrieval path with the M6 service.
- **Project §4 (M12):** The spec requires length limits and above-budget approval but gives no numerical limits or persistence contract. The input maxima in `config/critic.yaml` are adjustable operational defaults, and approval state is currently process-local pending the M2 `approvals` repository.
- **Guide §5:** Near-exact quote matching is defined here as Unicode NFKC/case-folded token normalization followed by an exact normalized substring match, or a `difflib.SequenceMatcher` ratio of at least 0.90 against token windows one token shorter, equal, or one token longer than the quote. This threshold and matching rule are implementation choices, not course-specified values.

## P1-10 AgenticOps and orchestrator

- **Guide §2.3 and §7:** The trace example has no page count or explicit fallback/approval/injection metric signal fields. Added `pages` and `signals` to the shared trace record so M13 can enforce page caps and report the requested counters.
- **Guide §7:** The spec requires token, page, step and cost caps but gives no numerical values. Temporary local-cluster values of 20,000 tokens, 25 pages, 50 steps and $1.00 are set in `config/agentops.yaml` and `k8s/base/configmaps.yaml` to make M13 readiness/budget checks operational. These are implementation defaults, not spec values; the team must approve or replace them before treating budgets as project policy.
- **Guide §2.3 and Figure 1:** M2's migration now combines the Figure 1 trace summary columns with the per-step `TraceRecord` fields used by M13. Confirm this combined schema against the deployed database before merging both services.
- **Guide §3 (M13), Guide §7:** Added `/budget/check` for M3 preflight; no budget-check endpoint or request shape is specified in the Guide.
- **Project §3.2 and Guide §3:** Added M3 `/validate`, `/validate/version2` requests and `changes_result` on clarifying questions. The caller marks whether the missing answer can affect the verdict; M3 asks only marked questions.
- **Project §3.2:** M3 calls M11 once before the challenge and again with critic-accepted objections because the workflow orders verdict before challenge while the verdict rules apply challenge adjustments. Confirm this two-pass interpretation with the M11 implementation.
- **Guide §2.3 and §7:** M10/M9 do not return token usage or cost in their documented response schema. M3 records usage only if a service supplies a `usage` object; otherwise those values are zero and token/cost budgets cannot be measured accurately yet.
- **Project §3.2 and M2 row:** Version-2 snapshots are process-local until the M2 run/version repository is available; restarting M3 loses the snapshots needed for incremental reruns.

## P1-11 Ideation

- **Guide §2.1 and Project §3.1:** Added `IdeaCard.gap_evidence_ids` so an M8 idea preserves its required gap citations through M3; not present in the Guide card JSON.
- **Guide §2.3 and §7:** Added `TraceRecord.prompt_versions` so the prompt registry versions used by M8/M3 remain attached to every run trace.
- **Project §3.1 and Guide §3:** M8 assumes M7 GET `/niches`, `/trends`, `/gaps` and M6 POST `/search` with a `query`. M7 response envelopes are now documented in `docs/api/m7.md`; verify the M8 adapter against these contracts after merging.
- **Project §3.1:** The configured round cap defaults to 3 (the spec maximum); the config may lower, but not exceed, that maximum.
- **Guide §3 (M3):** Added `starting_step_id` and `parent_step` to Validate requests so M8 and M3 can append to one M13 run trace without colliding on step IDs.

## P1-12 Gateway and UI

- **Guide §3:** The public API table names paths and purposes but does not define payloads for answers, approvals, what-if, comparison, or idea versions. Implemented the clearly stated public routes; answer/approval resume and comparison/version lookup remain unavailable until those contracts and M2/M3 repositories are agreed.
- **Guide §3 and Project §4 (M1/M2):** M1 delegates account/profile persistence to M2 and signs JWTs after M2 verifies credentials. `JWT_SECRET` must be configured outside development; cache callers in M3/M6 remain unwired.
- **Project §2 (U2, U6, U8, U9) and Guide §3:** M11, M2 history and detailed verdict-card response schemas are absent. UI currently displays returned workflow JSON and simple ranked proposal cards; evidence-linked six-dimension rendering, per-claim controls, and two-idea comparison require the actual M11/M2 response contracts.
- **Project §2 (U3–U5):** No specified M3 answer/resume endpoint or approval protocol exists. Gateway `/answer` and `/approve` are present but return 501 until M3 implements a matching resume contract; live SSE uses M13 trace polling and is process-local for the terminal status.
- **Project §4 (M1):** The rate limit is an adjustable process-local default of 60 requests per minute per client address. The spec requires rate limiting but sets no rate or shared-storage requirement; Redis coordination is still needed for multi-replica deployment.
- **Guide §3 (POST `/ideas/{id}/whatif`):** No request shape is defined for applying a what-if. The UI requires the student to review a proposed change, places that text in the idea summary, then requests M3 version 2 with `changed_fields: ["idea"]`. Confirm whether a suggestion should update another idea field instead.

## P1-13 Containers and smoke test

- **Guide §§4.3–4.4:** M2/Profile, M4/Scouts, M5/Tools, M6/KB, M7/Analyst, and M11/Verdict implementations were absent at initial containerization. M2, M4, M5, M6, M7 code and M11 now have feature-branch implementations. M6 needs BGE model weights and real input before retrieval is ready; M7 needs real cards. Merge the implemented branches and rebuild before accepting a Validate run.
- **Guide §7:** M13's local configuration uses provisional positive cap values to unblock readiness; the spec supplies no numeric values, so team approval remains open.
- **Guide §4.4:** Docker build context is the repository root so service images can copy shared schemas and code. Root `.dockerignore` is the active ignore file for Compose builds; each service also has `.dockerignore` for direct service-context builds.
- **Guide §4.3:** Compose contains PostgreSQL and Redis plus all 14 app service names; M2 uses both stores, while M1's rate limiter and M3/M6 cache clients still need multi-replica/shared-cache integration.

## P1-4 Verdict Engine

- **Project §5.2 and Guide §3 (M11):** M11 needs estimated build hours and a same-user duplicate assessment for the hard gates, but M9 currently emits neither. The M11 request therefore accepts ADDED `gate_inputs`; missing values stay `unknown` and produce `INSUFFICIENT EVIDENCE`. Decide how M9/M6 will provide these assessments from grounded data.
- **Project §5.2–5.3 and Guide §3:** The M8 Skeptic/M12 Critic objection contracts do not include the affected verdict dimension. M11 adjusts only accepted objections that carry a dimension; decide where that dimension is assigned and add it to the shared contract before expecting challenge score reductions in Validate.
- **Project §5.3:** “Smallest change” does not define a search domain. M11 currently uses the documented-in-`docs/decisions/002-verdict-whatif.md` smallest single-dimension score increase in 0.1 steps, tied by the six-dimension order. Confirm whether this constrained score-space search is acceptable; the returned hypothetical still requires M9 rescoring and new evidence.

## P1-3 Tool Layer

- **Guide §3 (M5 `/fetch`):** The Guide names the endpoint but does not define its request/response fields. Added `url`, `run_id`, `method`, optional JSON `body`, and the response envelope in `libs/schemas`; see `docs/api/m5.md`.
- **Project §4 (M5), Guide §§3 and 5:** The spec requires a per-run page budget and cache TTL but gives no numeric values. `config/tools.yaml` currently sets 25 pages/run and 3,600 seconds; confirm or tune these operational defaults.
- **Guide §5:** The API sources have different published quota units. M5 caps GitHub by unauthenticated requests/hour and Product Hunt by requests/window; Product Hunt's official GraphQL quota is complexity-based, which M5 does not estimate. M5 returns upstream 429s (and GitHub exhausted-quota 403s) as HTTP 429 with `Retry-After` when available. M4 should honor that header when retrying.
- **Project §4 and Guide §5:** M5 keeps GitHub public-only by not attaching `GITHUB_TOKEN`, since an unrestricted PAT could expose private data. Confirm that public unauthenticated GitHub collection is sufficient; if a token is required, scope and enforce it to public data only.
- **Guide §9.3:** M5 code, Compose cache volume and unit tests are present, but the Kubernetes NetworkPolicy that restricts internet egress to M5 remains Person 2/M14 work.
## P1-3 Scouts (added 2026-12-04)

- **Project §4 (M4), Guide §5:** The source documentation specifies per-domain rate limits/back-off but gives no local operational targets. `config/scouts.yaml` uses HN 60 requests/min, GitHub's documented unauthenticated search quota of 10/min, and Product Hunt 50 requests/15 min (also matching the current M5 cap). Review the HN/Product Hunt operational caps before scheduled collection.
- **Guide §5:** Product Hunt's GraphQL quota is complexity-based (6,250 points per 15 minutes) and request complexity depends on selected fields. M4 selects name/tagline/description/URL fields and does not estimate complexity; the requested `first` value has no documented maximum in the official schema reference.
- **Project §4 (M4):** M4 provides the on-demand CLI and container readiness routes. A scheduled CronJob is Kubernetes/platform configuration and remains Person 2/M14 work, per the task split.
## P1-5 Profile and Cache (added 2026-12-04)

- **Guide §3 and Figure 1:** The Guide specifies M2 tables but no internal route contract. Added `POST /users`, `POST /users/authenticate`, profile GET/PUT, and versioned cache GET/PUT in `services/profile/routes.py`, using ADDED shared request/response schemas. Confirm these internal paths and envelopes with M1/M13 integration.
- **Guide Figure 1 and Guide §2.1:** `StudentProfile` uses `hours_per_week` and `team_size`, while the Figure 1 table names `hours` and `team`. M2 stores the JSON schema fields in those Figure 1 columns and adds `weeks_available`, `compute`, and `interests` from the Guide profile example. Confirm this mapping.
- **Project §4 (M2):** Added `profiles.version` so cache keys can include the profile version; this storage field is not shown in Figure 1. Redis cache keys include this version and the supplied rubric version. M2 defaults `M2_CACHE_TTL_SECONDS` to 3,600 seconds because no TTL value is specified; tune it if needed.
- **Guide Figure 1, Guide §2.3, M13:** `traces_index` combines Figure 1's `run_id/cost/latency/status` with the per-step fields consumed by M13. The migration adds summary columns to an existing M13-created trace table, and M13 writes them when indexing. Confirm the merged schema before deployment.
- **Project §4 (M2):** M1 delegates account/profile persistence to M2; JWT signing remains in M1. M2's user routes are internal-network endpoints and have no route-level service token; M14 NetworkPolicy must restrict access to the gateway.
- **Project §4 (M2), M3/M6:** The versioned cache API is implemented, but M3 verdict and M6 retrieval callers are not wired to it yet. Agree the cache key identity/invalidation fields with those services before relying on cache hits in production.
- **Project §4 (M2), M1:** M1 issues stateless JWTs after M2 password verification. There is no persisted session/revocation table; confirm that stateless JWT logout/revocation behavior is sufficient for the assignment.

## Real-data M6/M7 follow-up (2026-12-04)

- **Project §4 (M6i), Guide §2.2:** Resolved the 806 missing `card_sources` links by matching existing Postgres card IDs against `data/raw/*/*.jsonl` with the ingestion URL key (`card_` + first 24 hex chars of SHA-256 of the trimmed URL's UTF-8 bytes). Exact-match audit: 1 orphan card matched GitHub, 441 HN, and 365 Product Hunt; 806 unique cards matched, 807 source links because one card appeared on two sources, 0 unmatched, 0 different-URL ambiguous IDs, 0 malformed matched rows. After backfill the DB contains 3,202 GitHub, 441 HN, and 365 Product Hunt card links (4,008 links, 4,007 unique cards) and 0 cards without a source link. Evidence: the raw matching script output and before/after SQLAlchemy/Postgres queries run on 2026-12-04. No records were inferred from card text or URL hostnames.
## P1-14 DRAFT artifacts (2026-12-04)

- **Guide §6.1:** Hosted labels, score counts and M6 retrieval outcomes cannot be reported from this session: the Docker daemon exposes a `scdproject-postgres-1` container, but its advertised `idea-validator` login role is absent; the repository `.env` has placeholder connection values. No raw rows were substituted for KB evidence. Run `python -m finetune.prepare_drafts` in PowerShell after setting a valid host-reachable `DATABASE_URL`, starting M6 with the published local port, and setting `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`. The JSONL flushes every accepted example and resumes after rate limits.
- **Guide §§6.1 and 10:** Draft generation uses the repository's current `@v1` rubric files and six score dimensions. The 30 `review_case` categories are sampling prompts, not verdict labels; the two human verdict columns remain empty. Fine-tuning card IDs are rejected if they overlap the human-label card IDs.
- **Guide §6.1:** Score-level coverage is not guaranteed by a hosted model. The generator reports dimension/score counts and identifies levels with fewer than five examples as thin; do not synthesize examples to fill a thin level.

## P1-14 partial checkpoint (2026-12-05)

- **Guide §6.1:** The pushed DRAFT checkpoint contains 264 JSONL examples from 44 real KB cards; all 264 have `checked: false`, with 228 train and 36 test rows. These counts come from parsing `finetune/data/draft.jsonl` on 2026-12-05. The 300-example minimum is short by 36, and the student's requested 60 hand-checked test examples exceed the current 36 test rows. This checkpoint is suitable for Person 2 to prepare or smoke-test the fine-tuning pipeline only; it is not the completed or reviewed dataset. Actual fine-tuning has not been run.

# Discover request timeout

- Guide/Project do not specify request timeouts for Discover. The gateway timeout is configurable and defaults to 420 seconds; M8 model steps default to 120 seconds (the generic tool-step deadline was 8 seconds, shorter than hosted model requests) and a nested validation call defaults to 260 seconds. These settings allow the multi-step workflow to finish but do not remove hosted-provider rate limits; repeated upstream 429 responses can still fail a run. Revisit if the course spec or deployment platform defines stricter deadlines.

## M8 transient M5 errors

- **Project §3.2 / Guide §3 (M5 and M8):** The spec does not define retry counts or delays for temporary M5/upstream errors during the skeptic model call. After a live run received repeated Groq HTTP 429 responses, M8 was changed to allow five bounded retries for 429 (honoring `Retry-After`, capped at 60 seconds), alongside four total attempts for HTTP 502/503/504 and transport failures. The M8 stage deadline is configurable and defaults to 140 seconds so a provider reset can be honored within the outer validation deadline. These retries cannot override a provider quota; confirm operational defaults with the deployment limits.

## Hosted scorer concurrency

- **Project §4 (M9) / Guide §3:** The spec requires four parallel scorers but does not set a hosted-provider concurrency limit. The M9 service now allows up to three concurrent hosted fallback calls (configurable with `VALIDATORS_HOSTED_SCORE_CONCURRENCY`) to reduce queue timeouts; upstream rate limits can still cause a dimension to abstain. Confirm this cap against the hosted provider's current limits.

## Claim-support rule

- **Project §4 (M12) / Guide §3:** The spec requires M12 to decide whether a claim is supported but does not define an entailment method. The current deterministic check requires all non-stopword claim terms (with the common `devs`/`developers` equivalent), exact evidence-ID existence, and quote membership; it fails closed on negation mismatch. This is intentionally conservative and is not a full natural-language entailment model; review representative challenge examples before treating it as a general-purpose fact checker.

## Provider usage telemetry

- **Guide §2.3 and §7:** Trace fields include model, token counts, and cost, but provider response-to-trace mapping is not specified. M9 and M8 now pass through provider-reported prompt/completion tokens, model, and only explicit `cost_usd`. If the provider omits usage or cost, the UI reports it as unreported; previous traces cannot be backfilled.
