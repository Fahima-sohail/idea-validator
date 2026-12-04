# Idea Validator

CS4032 semester project. The course sources are preserved in [Project.md](docs/spec/Project.md) and [Guide.md](docs/spec/Guide.md). Module work and current limitations are summarized in [HANDOFF.md](docs/HANDOFF.md).

## Start the development stack from a fresh clone

Requirements: Docker Desktop with the Linux container engine, Docker Compose v2, Git, and Bash for the smoke script. The compose configuration builds one image for each of the 14 application services and starts PostgreSQL and Redis.

```sh
git clone https://github.com/Fahima-sohail/idea-validator.git
cd idea-validator
cp .env.example .env
```

Edit `.env` and set `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` to local development values. To run hosted scoring/ideation, also set `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL`. The template contains variable names only.

```sh
export IMAGE_TAG="$(git rev-parse HEAD)"
docker compose config --quiet
docker compose up --build -d
docker compose ps
```

In PowerShell, set the required image tag with `$env:IMAGE_TAG = (git rev-parse HEAD).Trim()` before running Compose.

Open the UI at `http://localhost:8080`; the UI reads the API origin at runtime from `PUBLIC_API_BASE_URL` (defaults in Compose to `http://localhost:8000`). The gateway API is at `http://localhost:8000`. These are runtime Compose settings and are not embedded in the images.

Run the service smoke checks from Bash:

```sh
IMAGE_TAG="$(git rev-parse HEAD)" bash scripts/smoke_test.sh
```

Inspect built image sizes and stop the stack:

```sh
docker images --format "table {{.Repository}}\t{{.Tag}}\t{{.Size}}"
docker compose down
```

## Current implementation boundary

This repository contains implementations for M1, M2 Profile and Cache, M3, M4 Scouts, M5 controlled tools, M6 Knowledge Base code, M7 Analyst code, M8, M9, hosted M10 interface, M11 deterministic verdict rules, M12, and M13 core. M11, M5, M4, M2, M6 and M7 changes are on feature branches and still need review/merge. M6/M7 fixture tests exist, but real retrieval and niche reports depend on the unavailable BGE model weights and real cards. M2's PostgreSQL/Redis service is integrated with M1 signup/login/profile, but M3/M6 have not yet been wired as cache clients. M4 sends every upstream call through M5. M11 still needs estimated-hours and duplicate gate assessments that current M9 does not provide, and M13's budget caps remain unconfigured. Compose therefore represents the whole service topology but is not a runnable end-to-end product yet. `scripts/smoke_test.sh` reports readiness failures and does not claim the synthetic Validate request is a real project result.

P1-13's Dockerfile and Compose files follow Guide §§4.3–4.4. Kubernetes manifests remain Person 2's task.
