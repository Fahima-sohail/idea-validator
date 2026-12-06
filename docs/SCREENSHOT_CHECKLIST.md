# Screenshot checklist

Screenshots are evidence for the submission requirements in Project §6(3). Capture the real run in your own browser/terminal and add a one-line caption. Do not use generated or sample output as evidence. Items marked pending need the corresponding feature/data/cluster first.

- [ ] Protected `main` settings and a pull request with required checks.
- [ ] Merge-conflict pull request.
- [ ] Green and failing GitHub Actions runs.
- [ ] Green and failing Jenkins runs.
- [ ] All Kubernetes pods running.
- [ ] A rollout followed by a rollback.
- [ ] NetworkPolicy test showing non-M5 blocked and M5 allowed.
- [ ] UI profile and Discover results.
- [ ] Verdict card, challenge, what-if version 2, and `INSUFFICIENT EVIDENCE`.
- [ ] Real trace, M13 dashboard, and drift report.
- [ ] Real retrieval result and fine-tuning comparison.

On 2026-12-06 the local Kind cluster was checked live: all 15 deployments (14 application services plus Redis) were 1/1 ready, Postgres accepted connections, the NetworkPolicy script passed, and rollout/undo evidence was saved as text. Capture screenshots manually from the actual terminal/Jenkins/GitHub browser for the items above; none are attached by this Codex run. Hosted CI/Jenkins settings and data-dependent UI/verdict evidence still need their own real runs.
