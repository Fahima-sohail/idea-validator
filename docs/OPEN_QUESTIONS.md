# Open questions

## Platform foundation (Guide §§8–9.3, Project §4 M13–M14)

- **Guide §9.1:** The API gateway autoscaler is required, but target utilization and minimum/maximum replicas are not specified. No HPA was added until the team chooses those values.
- **Guide §9.1–9.2:** Metrics Server is now installed on the local Kind cluster, and an idle `kubectl top` baseline is recorded in `docs/platform.md`. Requests/limits still reuse Guide §9.2 examples; measure under representative workload before tuning them or treating them as final.
- **Guide §9.1:** PVC requests are initial local-development defaults, not requirements or measured capacity. Confirm storage class and sizing for the target cluster.
- **Guide §9.1:** The vector-store product and M6 persistence contract are not defined in this checkout. Add a vector database only after M6 is selected/merged.
- **Guide §9.2:** The example Scout CronJob uses `--source hn`, but the current M4 service is a stub and its command contract is unavailable. Do not schedule it until M4 implements and documents that CLI.
- **Guide §9.1 and Figure 3:** Ingress class, hostnames, and DNS/TLS are cluster-specific and not defined. The sample Ingress hosts need confirmation for the actual cluster/controller.
- **Guide §§4.3–4.4, §9.2:** The known M2/M4/M5/M6/M7 STUB containers return 503 from `/ready`, so Kubernetes omits their pods from Service endpoints. Ideation and Orchestrator check dependency `/health` through those Services and remain unready while those modules are stubs. Keep this fail-closed; do not set `publishNotReadyAddresses` just to make the readiness probes pass, since that would route application traffic to unready STUBs. Revisit after the module implementations replace the STUBs.
- **Guide §8:** Retrieval quality thresholds and a real evaluation dataset are absent because Hacker News/M6 data is pending. The CI job marks this quality gate `STUB:` rather than reporting fabricated results.
- **Project §4 M13, Guide §7/§10:** Evaluation and drift schemas/baselines are not defined and labelled data is absent. Dashboard evaluation/drift reporting and nightly evaluation remain `STUB:`.

## P1-8 scorer

- **Project §4 (M9), Project §5.1 (six dimensions), Guide §3 (M10 `/score`), Guide §10:** M9 names four scorers but the verdict has six dimensions. Implemented a fifth scorer group for Learning, as requested. Confirm whether Learning should remain a separate fifth scorer.
- **Guide §3 (M10 `/score`):** The request only specifies rubric, idea and evidence, but M9 must send computed features. Added optional `computed_features` to `ScoreRequest` and service calls. Confirm this contract addition.
- **Guide §3 and Guide §2.2:** No abstention JSON shape is given. Added `ScoreAbstention` with `abstained`, `dimension`, `reason`, `rubric_version`.
- **Project §5.1 and Guide §10:** The bootstrap checkout has no M6 service/database or real cards. Each rubric therefore has anchors and an empty `examples` list. The required worked examples for levels 0–5, each tied to a real source card id, cannot be authored or validated here. Add them after M6 cards are available; do not treat Guide's illustrative IDs as KB records.
- **Guide §3 (M6 `/search`), Guide §3 (M10 `/score`):** Search request/response shape beyond “query with filters” and the `/score` model field contract are not fully enumerated. M9 currently sends `{"query": ...}` and accepts `evidence` or `items`; confirm against the M6 implementation.
- **Guide §6.2:** Hosted endpoint protocol is unspecified. M10 currently assumes OpenAI-compatible `POST {LLM_BASE_URL}/chat/completions` with `LLM_API_KEY` and `LLM_MODEL`.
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
- **Guide §7:** The spec requires token, page, step and cost caps but gives no numerical values. `config/agentops.yaml` leaves them unset; AgenticOps `/ready` and budget checks remain unavailable until the team sets positive limits.
- **Guide §2.3 and Figure 1:** The existing M2 `traces_index` schema is absent from this checkout. M13 creates a PostgreSQL table with `run_id`, `step_id`, metadata, path and JSONB record fields. Confirm this schema against the M2 migration before merging both services.
- **Guide §3 (M13), Guide §7:** Added `/budget/check` for M3 preflight; no budget-check endpoint or request shape is specified in the Guide.
- **Project §3.2 and Guide §3:** Added M3 `/validate`, `/validate/version2` requests and `changes_result` on clarifying questions. The caller marks whether the missing answer can affect the verdict; M3 asks only marked questions.
- **Project §3.2:** M3 calls M11 once before the challenge and again with critic-accepted objections because the workflow orders verdict before challenge while the verdict rules apply challenge adjustments. Confirm this two-pass interpretation with the M11 implementation.
- **Guide §2.3 and §7:** M10/M9 do not return token usage or cost in their documented response schema. M3 records usage only if a service supplies a `usage` object; otherwise those values are zero and token/cost budgets cannot be measured accurately yet.
- **Project §3.2 and M2 row:** Version-2 snapshots are process-local until the M2 run/version repository is available; restarting M3 loses the snapshots needed for incremental reruns.

## P1-11 Ideation

- **Guide §2.1 and Project §3.1:** Added `IdeaCard.gap_evidence_ids` so an M8 idea preserves its required gap citations through M3; not present in the Guide card JSON.
- **Guide §2.3 and §7:** Added `TraceRecord.prompt_versions` so the prompt registry versions used by M8/M3 remain attached to every run trace.
- **Project §3.1 and Guide §3:** M8 assumes M7 GET `/niches`, `/trends`, `/gaps` and M6 POST `/search` with a `query`; the guides do not state the M7 endpoint envelopes, so verify after merging M6/M7.
- **Project §3.1:** The configured round cap defaults to 3 (the spec maximum); the config may lower, but not exceed, that maximum.
- **Guide §3 (M3):** Added `starting_step_id` and `parent_step` to Validate requests so M8 and M3 can append to one M13 run trace without colliding on step IDs.

## P1-12 Gateway and UI

- **Guide §3:** The public API table names paths and purposes but does not define payloads for answers, approvals, what-if, comparison, or idea versions. Implemented the clearly stated public routes; answer/approval resume and comparison/version lookup remain unavailable until those contracts and M2/M3 repositories are agreed.
- **Guide §3 and Project §4 (M1):** M2 auth/profile service is absent from this checkout. Gateway temporarily stores accounts and profiles in a local SQLite file (`GATEWAY_DB_PATH`) so signup/login/profile can work standalone. Move this repository into M2 when its service is merged.
- **Project §2 (U2, U6, U8, U9) and Guide §3:** M11, M2 history and detailed verdict-card response schemas are absent. UI currently displays returned workflow JSON and simple ranked proposal cards; evidence-linked six-dimension rendering, per-claim controls, and two-idea comparison require the actual M11/M2 response contracts.
- **Project §2 (U3–U5):** No specified M3 answer/resume endpoint or approval protocol exists. Gateway `/answer` and `/approve` are present but return 501 until M3 implements a matching resume contract; live SSE uses M13 trace polling and is process-local for the terminal status.
- **Project §4 (M1):** The rate limit is an adjustable process-local default of 60 requests per minute per client address. The spec requires rate limiting but sets no rate or shared-storage requirement; confirm the operational setting and add Redis coordination when M2/Redis is integrated.
- **Guide §3 (POST `/ideas/{id}/whatif`):** No request shape is defined for applying a what-if. The UI requires the student to review a proposed change, places that text in the idea summary, then requests M3 version 2 with `changed_fields: ["idea"]`. Confirm whether a suggestion should update another idea field instead.

## P1-13 Containers and smoke test

- **Guide §§4.3–4.4:** M2/Profile, M4/Scouts, M5/Tools, M6/KB, M7/Analyst, and M11/Verdict implementations were absent at containerization time. Their Compose services and multi-stage Dockerfiles are explicitly marked STUB; `/ready` returns 503. Replace these stubs with the module branches before accepting readiness or a Validate run.
- **Guide §7:** M13's config has no numeric budget limits because the spec gives none. Its `/ready` remains unavailable until the team selects positive limits; no values were invented for Compose.
- **Guide §4.4:** Docker build context is the repository root so service images can copy shared schemas and code. Root `.dockerignore` is the active ignore file for Compose builds; each service also has `.dockerignore` for direct service-context builds.
- **Guide §4.3:** Compose contains PostgreSQL and Redis plus all 14 app service names, but the Redis instance is not yet wired into the gateway's temporary local account store; move that state to M2 before multi-replica use.

## P1-4 Verdict Engine

- **Project §5.2 and Guide §3 (M11):** M11 needs estimated build hours and a same-user duplicate assessment for the hard gates, but M9 currently emits neither. The M11 request therefore accepts ADDED `gate_inputs`; missing values stay `unknown` and produce `INSUFFICIENT EVIDENCE`. Decide how M9/M6 will provide these assessments from grounded data.
- **Project §5.2–5.3 and Guide §3:** The M8 Skeptic/M12 Critic objection contracts do not include the affected verdict dimension. M11 adjusts only accepted objections that carry a dimension; decide where that dimension is assigned and add it to the shared contract before expecting challenge score reductions in Validate.
- **Project §5.3:** “Smallest change” does not define a search domain. M11 currently uses the documented-in-`docs/decisions/002-verdict-whatif.md` smallest single-dimension score increase in 0.1 steps, tied by the six-dimension order. Confirm whether this constrained score-space search is acceptable; the returned hypothetical still requires M9 rescoring and new evidence.
