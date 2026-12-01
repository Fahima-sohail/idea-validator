# AI Usage Log

| Date | Tool | What was requested | What changed | Why |
| --- | --- | --- | --- | --- |
| 2026-11-30 | Codex | Set up the SCD project repository context, keep the supplied course instructions distinct from the student's Person 1/Person 2 split, and prepare for follow-up implementation prompts. | Added the repository instructions, original course PDFs and page-by-page text extractions, a README, and this scope note. | Preserve the course sources and make ownership and laptop/platform constraints clear before implementation. |
| 2026-12-02 | Codex | Implement P1-8 scorers and rubrics. | Added shared Pydantic contracts, M10 hosted scoring with retry/abstention and file replay, M9 parallel dimension orchestration and computed feature proxies, and rubric anchors; recorded the missing M6 cards and API additions in OPEN_QUESTIONS. | Build the Person 1 scoring layer from Project §§4–5 and Guide §§2–7/10 while keeping the local model and real-card examples explicit stubs. |
| 2026-12-02 | Codex | Implement P1-9 Critic and Guardrails. | Added M12 quote/evidence checking, injection flagging, schema/length input rail, budget approval routes, tests and API notes; recorded added contracts and the M2/M6 integration limits. | Build the Person 1 guardrail layer from Project §4 and Guide §§3, 5 and 7 without using an LLM for claim verification. |
