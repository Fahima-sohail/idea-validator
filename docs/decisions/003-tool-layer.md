# Decision 003: controlled M5 fetch behavior

Date: 2026-12-04

## Decision

- Allow only the three documented API hosts from Guide §5: `hacker-news.firebaseio.com`, `api.github.com`, `api.producthunt.com`. HTTPS is mandatory outside loopback mock tests. Redirects are refused so an allow-listed URL cannot redirect the tool outside the allow-list.
- Read/cache robots.txt before a target URL. A 404/410 robots response means no published rules; other non-200 robots results fail closed.
- Use `requests / window_seconds` config per allowed domain. Limits are kept below official quotas where those are requests-based. Product Hunt quotas query complexity, so its local request cap is only an additional conservative request ceiling; honor upstream 429 responses.
- Charge each accepted target fetch against its `run_id` page cap, including page-cache hits, to prevent repeated cache requests from bypassing the run limit. Cache pages on disk by method, URL and request body; robots rules use an in-memory TTL cache.
- Default config chooses 25 requested pages per run and a 3,600-second response/robots cache TTL because the course spec gives no numeric page cap or TTL. Both are editable in `config/tools.yaml`.
- Keep GitHub requests unauthenticated in M5 even when `GITHUB_TOKEN` exists in the environment; the project permits public data only, and an arbitrary PAT could expose private repositories. Product Hunt's public API token is attached only inside the M5 process.
- Sanitize API JSON strings recursively; parse HTML pages into visible text and remove comments, hidden/script/style/template text, zero-width characters and model-directed instruction sentences. Counters report removals and only instruction-pattern hits increment the blocked-injection metric.

## Limits

The page and cache values are operational defaults pending team confirmation. M5's budgets and rate counters are in-memory; they are not shared between replicas. Product Hunt rate-limit complexity is not predicted locally. Kubernetes NetworkPolicy that makes M5 the only egressing service is Person 2's M14 task.

## Evidence

Local mock HTTP server coverage in `tests/test_tools.py`; official host/limit sources and per-source detail in `docs/api/m5.md`.
