# P1-13 Docker build and smoke record

Recorded 2026-12-03 from Docker Desktop. The images were built with `docker compose build` and their sizes were read using `docker images --format "{{.Repository}}:{{.Tag}} {{.Size}}"`. Sizes are Docker's displayed virtual image sizes, not registry transfer sizes.

| Image | Size |
| --- | ---: |
| `idea-validator/agentops` | 266MB |
| `idea-validator/gateway` | 203MB |
| `idea-validator/ideation` | 207MB |
| `idea-validator/orchestrator` | 207MB |
| `idea-validator/critic` | 207MB |
| `idea-validator/validators` | 207MB |
| `idea-validator/scorer` | 207MB |
| `idea-validator/analyst` | 201MB |
| `idea-validator/kb` | 201MB |
| `idea-validator/profile` | 201MB |
| `idea-validator/scouts` | 201MB |
| `idea-validator/tools` | 201MB |
| `idea-validator/ui` | 201MB |
| `idea-validator/verdict` | 201MB |

The smoke script checked `/health` and `/ready` on all 14 app services. Its real output for the final run was:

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
Validate HTTP 200 run_id=run_9cc76f44780f437faf16d722d8f142b1 status=failed verdict=None
smoke_test failures=7
```

The Validate request was synthetic and did **not** produce a verdict. Six module implementations are explicit STUB containers whose `/ready` returns 503 (M2, M4, M5, M6, M7, M11). M13 `/ready` also returns 503 because `config/agentops.yaml` has no positive budget values; the spec names the caps but supplies no numbers. The run's M13 trace write was verified separately (`POST /trace` returned HTTP 200), and its budget preflight returned HTTP 503 with `configure positive per-run caps in /app/config/agentops.yaml`. Thus this is not the requested successful real end-to-end Validate demonstration.

The image sizes above were observed from `idea-validator/*:smoke-fix` after correcting writable-volume ownership and psycopg's binary dependency. After the documentation commit is made, the same image payloads will be aliased to the final commit-SHA tags required by Guide §4.4.
