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

This repository contains implementations for M1, M3, M8, M9, M10 hosted interface, M12, and M13 core. The M2, M4, M5, M6, M7, and M11 directories are explicit `STUB:` containers with `/health` and a failing `/ready`; they do not implement their modules. Compose therefore represents the whole service topology but is not a runnable end-to-end product yet. In particular, a real Validate run cannot complete until those modules and positive M13 budget caps are supplied. `scripts/smoke_test.sh` reports these readiness failures and the failed synthetic Validate attempt instead of claiming success.

P1-13's Dockerfile and Compose files follow Guide §§4.3–4.4. Kubernetes manifests remain Person 2's task.
