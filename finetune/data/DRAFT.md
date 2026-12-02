# DRAFT — fine-tuning data blocked

`draft.jsonl` intentionally has no example rows. The current `services/kb` is a STUB and this checkout has no `data/` directory or real card export. Guide §6.1 requires real KB cards; do not fill this file with invented cards, labels, or card ids.

When real card data is available, add one Guide §6.1 chat example per JSONL line. Every example must include `idea_id`, `dimension`, `rubric_version`, `model`, and `checked: false` alongside its `messages`. Keep score and evidence citations in the assistant JSON. Generate the idea-level split in `split.json`; never put a labelled evaluation idea in this file.

The current record count is 0 because `draft.jsonl` is empty. No model labels or dimension/score counts are reported.
