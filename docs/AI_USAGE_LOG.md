# AI Usage Log

| Date | Tool | What was requested | What changed | Why |
| --- | --- | --- | --- | --- |
| 2026-11-30 | Codex | Set up the SCD project repository context, keep the supplied course instructions distinct from the student's Person 1/Person 2 split, and prepare for follow-up implementation prompts. | Added the repository instructions, original course PDFs and page-by-page text extractions, a README, and this scope note. | Preserve the course sources and make ownership and laptop/platform constraints clear before implementation. |
| 2026-12-02 | Codex | Implement P1-8 scorers/rubrics and P1-9 Critic/Guardrails. | Added shared Pydantic contracts, M10 hosted scoring with retry/abstention and file replay, M9 parallel dimension orchestration and computed feature proxies, rubric anchor files, M12 evidence quote checks, injection flagging, input rail and budget approval API; recorded missing integrations and added contracts in OPEN_QUESTIONS. | Build the Person 1 application layer from Project §§4–5 and Guide §§2–7/10 while keeping missing M6 data and Person 2 model serving explicit. |
