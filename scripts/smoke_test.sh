#!/usr/bin/env bash
set -u

services=(gateway ui profile orchestrator scouts tools kb analyst ideation validators scorer verdict critic agentops)
failures=0

for service in "${services[@]}"; do
  for path in /health /ready; do
    if output=$(docker compose exec -T "$service" python -c 'import sys,urllib.request; r=urllib.request.urlopen("http://127.0.0.1:8000"+sys.argv[1],timeout=3); print("HTTP",r.status)' "$path" 2>&1); then
      printf '%-14s %-7s %s\n' "$service" "$path" "$output"
    else
      printf '%-14s %-7s FAIL %s\n' "$service" "$path" "$(echo "$output" | tail -n 1)"
      failures=$((failures+1))
    fi
  done
done

echo "--- Validate smoke request (synthetic smoke-only idea) ---"
if ! python - <<'PY'
import json, os, sys, urllib.error, urllib.request

base = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8000").rstrip("/")
def post(path, payload, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(base + path, data=json.dumps(payload).encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode(errors="replace")

status, auth = post("/auth/register", {"email":f"smoke-{os.getpid()}@example.invalid", "password":"smoke-only-password-123"})
if status != 201:
    print(f"signup HTTP {status}: {auth}")
    sys.exit(1)
token = auth["access_token"]
headers = {"Content-Type":"application/json", "Authorization":"Bearer "+token}
profile = {"user_id":"smoke", "skills":["python"], "hours_per_week":8, "weeks_available":8, "team_size":1, "compute":"laptop", "goal":"course_project", "interests":[]}
request = urllib.request.Request(base+"/profile", data=json.dumps(profile).encode(), headers=headers, method="PUT")
try:
    with urllib.request.urlopen(request, timeout=10):
        pass
except urllib.error.HTTPError as error:
    print(f"profile HTTP {error.code}: {error.read().decode(errors='replace')}")
    sys.exit(1)
idea = {"id":"smoke-idea", "name":"Smoke test idea", "summary":"Synthetic request used only for service health validation.", "problem":"Validate API wiring.", "customer":"test user", "niche_tags":[], "stage":"unknown", "text":"Smoke test; not a project evidence card."}
request = urllib.request.Request(base+"/validate", data=json.dumps({"idea":idea,"profile":profile}).encode(), headers=headers, method="POST")
try:
    with urllib.request.urlopen(request, timeout=40) as response:
        result=json.loads(response.read())
        print(f"Validate HTTP {response.status} run_id={result.get('run_id')} status={result.get('status')} verdict={((result.get('verdict_card') or {}).get('verdict'))}")
except urllib.error.HTTPError as error:
    print(f"Validate HTTP {error.code}: {error.read().decode(errors='replace')}")
    sys.exit(1)
PY
then
  failures=$((failures+1))
fi

echo "smoke_test failures=$failures"
test "$failures" -eq 0
