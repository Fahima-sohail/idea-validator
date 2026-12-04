# M4 Scouts

M4 collects public items from Hacker News, public GitHub repositories, and Product Hunt. All upstream requests are sent as `POST {M5_BASE_URL}/fetch`; the package contains no direct internet client. M5 enforces its exact API-host allow-list, robots checks, cache, page budget, and sanitizer. Raw files contain only `source`, `url`, `fetched_at`, and public `text` fields, one JSON object per line.

## Official API choices

| Source | Official endpoint used | Published limits | Credential |
| --- | --- | --- | --- |
| Hacker News | `GET https://hacker-news.firebaseio.com/v0/topstories.json` and one `GET .../v0/item/{id}.json` per story | Official docs: top/new story ID endpoints return up to 500 IDs and currently state there is no rate limit. M5 budget defaults to 25 page fetches/run; with one top-story request, this CLI limits HN to 24 item requests per run. | No key |
| GitHub | `GET https://api.github.com/search/repositories?q=stars%3A%3E0&sort=updated&order=desc&per_page=N` | Search endpoint: up to 10 requests/minute unauthenticated. GitHub says most endpoints cap `per_page` at 100; one call returns at most 100 repositories. | No key for public search. `GITHUB_TOKEN` is not sent by M5. |
| Product Hunt | `POST https://api.producthunt.com/v2/api/graphql`, query `posts(first: N)` for public `Post` fields | GraphQL quota: 6,250 complexity points per application per 15 minutes; cost depends on requested fields. The official reference documents `first` but does not state a maximum `first` value. M4/M5's 50 requests per 15 minutes is an operational request cap, not a complexity estimate. | Yes, access token required; exact variable is `PRODUCTHUNT_TOKEN`, held by M5. |

Official docs checked 2026-12-04: [HN API](https://github.com/HackerNews/API), [GitHub Search API limits](https://docs.github.com/en/rest/search/search), [GitHub pagination](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api), [Product Hunt API](https://api.producthunt.com/v2/docs), [Product Hunt Posts reference](https://api-v2-docs.producthunt.com/query/posts/), [Product Hunt Post fields](https://api-v2-docs.producthunt.com/object/post/), [Product Hunt rate limits](https://api.producthunt.com/v2/docs/rate_limits/headers).

## Run on demand

With Compose Postgres/Redis variables configured in `.env` and M5 running:

```powershell
$env:IMAGE_TAG = (git rev-parse HEAD).Trim()
docker compose build scouts tools
docker compose up -d tools
docker compose run --rm scouts python -m scouts --source hn --limit 10
docker compose run --rm scouts python -m scouts --source github --limit 25
docker compose run --rm scouts python -m scouts --source producthunt --limit 25
```

The Compose command runs the exact CLI inside the service network, where `M5_BASE_URL=http://tools:8000` resolves. `--source` is required (`hn`, `github`, or `producthunt`); `--limit` defaults to 10. HN rejects a limit above 24 because M5's default 25-page run budget includes the ID-list request. GitHub paginates in 100-item pages, up to 24 pages/2,400 rows per run under that same M5 budget. Product Hunt's `first` has no documented maximum; choose a modest value to keep complexity bounded. Each CLI invocation creates a fresh run ID. Results append to `data/raw/<source>/<UTC-date>.jsonl`.

The Compose service also answers `/health` and `/ready` on port 8000. Kubernetes CronJob wiring remains with Person 2; the CLI is suitable as the CronJob command.

## Failure behavior

M4 retries M5 transport errors, HTTP 408/425/429 and 5xx responses up to three retries with exponential backoff, honoring numeric `Retry-After` when returned. A source-level failure exits nonzero and logs source and failure type. A malformed or unavailable individual HN item and malformed item in GitHub/Product Hunt are skipped and logged; no synthetic rows are written. Empty feeds create an empty date file. API errors are not reported as successful empty collections.

Tests use checked-in fixture JSON responses and `httpx.MockTransport`; they never connect to public source hosts. No real collection count is asserted in tests.

## Live collection attempt (2026-12-04)

Commands were run with `docker compose run --rm scouts ...`; M4 called the running Compose M5 service:

| Source | Result | Evidence |
| --- | --- | --- |
| HN | 0 rows | M5 returned HTTP 403: `robots.txt disallows path /v0/topstories.json`. Collection stopped without bypassing robots. |
| GitHub | 10 rows | `data/raw/github/2026-12-04.jsonl`; PowerShell `Get-Content ... | Measure-Object -Line` returned 10 lines. |
| Product Hunt | 0 rows | M5 returned upstream HTTP 401. Provide a valid `PRODUCTHUNT_TOKEN` in `.env`; its value was not read or printed. |

Attempted the requested `wc -l` via Git Bash and WSL, but both shells were denied by the sandbox. The PowerShell line count above is the observed file count. This run produced 10 raw rows from one source, not the three-source collection needed for downstream KB coverage.

For additional public records while HN remains blocked, use the verified official GitHub REST and Product Hunt GraphQL APIs. No alternate HN endpoint or mirror was verified as both official and allowed by its robots rules, so M4 does not switch to one.
