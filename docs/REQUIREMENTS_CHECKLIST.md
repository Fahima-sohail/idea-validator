# Requirements Checklist

Source wording copied from `docs/spec/Project.md`: Section 2 (U1-U10), Section 4 (module “Must have” cells), and Section 6 (submission items).

## User requirements

- [ ] U1 Sign up, log in and save a profile. The profile is stored, editable, and changes later recommendations.
- [ ] U2 Ask for ideas in a niche or in general (Discover). A ranked list of ideas is returned, each with a verdict and a short reason.
- [ ] U3 Watch the agents work live. The screen shows the running agent, its tool calls and its spend as they happen.
- [ ] U4 Approve or decline an expensive deep search. The system states the cost and waits before going over budget.
- [ ] U5 Submit their own idea (Validate) and answer clarifying questions. Only questions that change the result are asked, then a verdict card is shown.
- [ ] U6 Read a verdict card. It shows the verdict, gates, six scores with evidence links, weights, confidence and stability.
- [ ] U7 Ask "what would make this GO?" Concrete changes are proposed and one can be applied, giving version 2 computed by the engine.
- [ ] U8 Press "Challenge" on a claim. The critic re-checks it against its evidence and defends or removes it.
- [ ] U9 Compare ideas and see history. Past ideas and versions are listed and two ideas compare on all six dimensions.
- [ ] U10 See why a verdict is INSUFFICIENT EVIDENCE. The card says what was missing and does not guess.

## Module requirements: Must have

- [ ] M1: API address set at runtime, login, rate limits, input validation, component tests.
- [ ] M2: Migrations. Cache keys include profile and rubric versions. Cache hits are visible. Layered backend (routes, services, repositories) as in Assignment 1.
- [ ] M3: Parallel agents, retries and timeouts, stop at budget and ask the user, re-run only what changed, every decision traced.
- [ ] M4: Scheduled (CronJob) and on demand, per-source rate limits and failure handling, internet only through M5.
- [ ] M5: Connectors, domain allow-list, rate limits, robots.txt, cache, a sanitiser that strips instructions aimed at models, and a NetworkPolicy so only M5 reaches the internet.
- [ ] M6: Hybrid search with reranking, filters by date, source and niche, card ids for citations, freshness and coverage tracking, retrieval quality measured on at least 20 hand-written queries.
- [ ] M6i: Repeatable without duplicates. At least 1,500 cards from at least 3 sources.
- [ ] M7: Named niches, monthly time series, a list of gaps that feeds M8 and M9.
- [ ] M8: Limited debate rounds, every idea cites its gap evidence, ideas defeated with evidence are dropped.
- [ ] M9: Own rubric, tools and output schema each. Computed features plus model judgment. Every score cites evidence ids, otherwise the scorer abstains.
- [ ] M10: At least 300 training examples, at least 60 checked by hand. Fallback to a hosted model. Comparison of base, fine-tuned and hosted models.
- [ ] M10t: Data, scripts and documented commands in the repository.
- [ ] M11: Plain code with no LLM, same input gives same output, rules in a ConfigMap, unit tests for every gate, threshold edge, sensitivity check and what-if.
- [ ] M12: Claim check against evidence, injection defence (fetched text is data), input rail, approval above budget.
- [ ] M13: Tracing per run, budgets, prompt and rubric registry, evaluation harness, drift reports, dashboard.
- [ ] M14: GitHub with protected main and pull requests, GitHub Actions on every pull request, Jenkins for delivery, one Docker image per module, full Kubernetes deployment with rollout and rollback.

## Submission items

- [ ] 1. GitHub repository link. Code, Dockerfiles, workflows, Jenkinsfile, k8s/, fine-tuning data and scripts, rubrics, evaluation sets and a README that lets someone else start the system. Make sure the people marking can open it.
- [ ] 2. Report (PDF, at most 10 pages, not counting the screenshots). Sections: summary and changes from the architecture above; modules and architecture figure; verdict design (gates, weights, thresholds, rubrics, tuning results with a before and after confusion matrix, one worked example); knowledge base (sources, card counts, retrieval results); fine-tuning (data, settings, comparison table, one case where it did not help); AgenticOps results; platform (pipeline, Kubernetes design, how you measured requests and limits); known limits and next steps.
- [ ] 3. Screenshots with one-line captions: protected main and a pull request with required checks; the merge-conflict pull request; a green and a failing GitHub Actions run; a green and a failing Jenkins run; all pods running; a rollout and a rollback; the NetworkPolicy test; the interface (profile, Discover results, verdict card, challenge, what-if version 2, INSUFFICIENT EVIDENCE); a trace, the dashboard and a drift report; the retrieval result and the fine-tuning comparison.
- [ ] 4. AI-usage log and at least 3 short design decision records (templates in Guide Section 11).
- [ ] 5. Contribution table, signed by both members (template in Guide Section 11). It must match the git history.
