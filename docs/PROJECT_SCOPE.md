# Working Scope and Ownership

This document records the student's instructions for dividing the work. It is not part of the course specification. The authoritative assignment text is in [`spec/Project.md`](spec/Project.md) and [`spec/Guide.md`](spec/Guide.md).

## Person 1: application brain

The student is Person 1 and owns this work, with Codex assisting:

- M1 Web UI and API Gateway
- M2 Profile, Session and Cache
- M3 Orchestrator
- M4 Scout agents
- M5 Tool Layer
- M6i Ingestion jobs
- M7 Niche and Trend Analyst
- M8 Idea Generator agents
- M9 Validation agents
- M11 Verdict Engine
- M12 Critic and Guardrails

Person 1 also owns the repository setup, shared schemas, rubrics, thresholds, a draft labelled set, and Dockerfiles with `/health` and `/ready` endpoints.

## Person 2: platform, model and proof

The partner owns:

- M14 Platform
- M10 and M10t fine-tuning/model work
- M13 AgenticOps dashboard, evaluation and drift work
- M6 production vector store and retrieval quality
- GitHub Actions, Jenkins, NetworkPolicy proof, rollout/rollback proof, and confusion-matrix tuning

## Development constraints

- Person 1's laptop work should run with plain Python, a small Postgres/Redis setup, a hosted LLM and a lightweight embedded vector store. Local Docker Compose should contain only Postgres and Redis.
- Work requiring a local Kubernetes cluster, many running containers, large images or model weights belongs to Person 2.
- Person 1's scouts can collect from at least three public sources among Hacker News, GitHub, Product Hunt and Reddit. Scouts reach the internet only through M5.
- The course-wide requirements still apply across this split. In particular, the ingestion target is at least 1,500 idea cards from at least three sources; M11 decides verdicts with plain deterministic code and never an LLM; and each module's deployment requirements remain in the course specification.

## Report ownership

- Person 1: summary, architecture, verdict design and knowledge base.
- Person 2: fine-tuning, AgenticOps, platform and limits.
