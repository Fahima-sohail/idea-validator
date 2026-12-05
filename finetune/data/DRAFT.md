# DRAFT: partial fine-tuning dataset checkpoint (2026-12-05)

This checkpoint contains 264 JSONL examples from 44 distinct real KB cards, counted by parsing `finetune/data/draft.jsonl` with Python on 2026-12-05. All 264 rows have `checked: false`; the current split has 228 train rows and 36 test rows. Each row is a hosted-model draft label for one card and one of six dimensions, with its evidence, rubric version, model name, and train/test assignment.

This is an incomplete handoff sample, not a completed dataset: Guide §6.1 requires at least 300 examples and at least 60 labels checked by a person. The student's plan takes those 60 from the test split, which currently has only 36 rows. No fine-tuning or training has been run. Person 2 can use this checkpoint to prepare the training pipeline or run an exploratory smoke test, but must not report it as the completed assignment dataset.

To continue generation on the student's configured environment, use `powershell -ExecutionPolicy Bypass -File .\scripts\run_p1_14.ps1 -ResumeLabels`. The JSONL writer flushes each validated example, so accepted rows remain available after a rate-limit stop.
