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

This repository contains implementation code for M1–M13, including the Profile/Cache service, Scouts, controlled Tool Layer, Knowledge Base, Analyst, deterministic Verdict Engine, agent workflows, hosted scorer interface, Critic, and AgenticOps core. It also includes the M13 trace dashboard and the M14 Kubernetes, GitHub Actions, and Jenkins foundation. See [HANDOFF.md](docs/HANDOFF.md) for current limits. M6 retrieval still depends on the BGE model cache and valid indexed evidence; M11 needs grounded estimates for the feasibility and duplicate gates; M13 budget caps and labelled evaluation/drift reports remain pending. Kubernetes and hosted CI/Jenkins have not been verified on a live deployment. Compose is not yet verified as an end-to-end product, and `scripts/smoke_test.sh` reports readiness and Validate outcomes without claiming a real successful Validate run.

## Platform foundation

See [docs/platform.md](docs/platform.md) for the Kind/Calico setup, secrets, image deployment, smoke checks, rollback, GitHub Actions and Jenkins configuration. `k8s/base` contains the deployable topology and default-deny egress policies; [docs/SCREENSHOT_CHECKLIST.md](docs/SCREENSHOT_CHECKLIST.md) tracks the real evidence screenshots required by Project §6. This foundation is not represented as a verified live cluster: M2/M4/M5/M6/M7, M13 budget caps, retrieval evaluation data, dashboard evaluation/drift, and production ingress/autoscaler settings remain pending.
