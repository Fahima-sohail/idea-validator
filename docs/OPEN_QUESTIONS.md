# Open questions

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
