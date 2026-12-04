# Screenshot checklist

Screenshots are evidence for the submission requirements in Project §6(3). Capture the real run in your own browser/terminal and add a one-line caption. Do not use generated or sample output as evidence. Items marked pending need the corresponding feature/data/cluster first.

- [ ] Protected `main` settings and a pull request with required checks.
- [ ] Merge-conflict pull request.
- [ ] Green and failing GitHub Actions runs.
- [ ] Green and failing Jenkins runs.
- [ ] All Kubernetes pods running.
- [ ] A rollout followed by a rollback.
- [ ] Resource metrics from `kubectl top` with the workload context recorded.
- [ ] NetworkPolicy test showing non-M5 blocked and M5 allowed.
- [ ] UI profile and Discover results.
- [ ] Verdict card, challenge, what-if version 2, and `INSUFFICIENT EVIDENCE`.
- [ ] Real trace, M13 dashboard, and drift report.
- [ ] Real retrieval result and fine-tuning comparison.

The local Kind/Calico cluster and Jenkins main build #12 were exercised on 2026-12-04; see the real screenshots in `evidence/`. The Jenkins screenshot shows successful smoke and NetworkPolicy checks. Full-cluster readiness is still pending: the live namespace had known STUB services reporting 0/1 and stale ReplicaSets with the literal `IMAGE_TAG`. Data-dependent evidence remains pending until the HN/KB work and fine-tuning evaluation are complete.
