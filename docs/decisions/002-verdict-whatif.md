# Decision 002: deterministic M11 rules and what-if search

Date: 2026-12-04

## Context

Project §§5.2–5.4 require deterministic gates, weighted thresholds, confidence, challenges, 14 sensitivity runs and the smallest change that yields a stable GO. The spec does not define a numeric search grid, nor does it provide the gate fields needed by the six-score request shape.

## Decision

- Keep the verdict engine in plain Python with no model or network calls. Load the thresholds and goal weights from `config/verdict.yaml`, with `VERDICT_CONFIG_PATH` selecting the file.
- Require the four hard-gate inputs. Evidence passes at 3 distinct cards and at least 2 platforms; feasibility compares estimated build hours against `hours_per_week × weeks_available`; risk requires an explicit legal/safety blocker assessment; duplicate requires an explicit duplicate assessment and is waived at differentiation >= 3. Missing gate data produces `INSUFFICIENT EVIDENCE` instead of an assumed pass.
- For what-would-make-GO, test a one-dimension-at-a-time score increase on a 0.1-point grid, from the smallest increase upward, following the fixed dimension order on ties. Select the first candidate whose complete engine result is GO and STABLE. This is the smallest single-dimension score change under that grid, not proof that the idea itself changed; the proposal explicitly requires fresh scoring with supporting evidence.
- Sensitivity preserves the weight total: change one dimension's weight by ±20% of its current weight and distribute the opposite delta to the other five in proportion to their current weights. Then change the least-confident dimension score by ±1. A verdict change in any of the 14 runs marks the result BORDERLINE.
- If several dimensions share the least confidence, use the first one in the fixed dimension order for both score perturbation runs.

## Consequences and limits

The request carries `gate_inputs`, an ADDED field, because Guide §3 names only six scores, profile and config while Project §5.2 needs independent source/platform counts, estimated effort, risk blockers and duplicate matches. M9 currently does not produce estimated build hours or duplicate assessment; those gates remain unknown until a grounded estimator/search result supplies them. Challenge records also need a dimension to alter a matching score; records without a dimension are ignored pending a contract decision.

The worked-example figures were computed without changing the formula: 70.5 GO; reducing the Feasibility weight to 20 while redistributing the five points proportionally gives 69.87 PIVOT/BORDERLINE; raising Competition from 2.0 to 3.0 gives 73.5 GO and 73.07 under the same Feasibility-weight change. With equal per-dimension confidence as the fixture assumption, the 14-run sensitivity check marks the latter BORDERLINE because the demand_pain score -1 run returns 69.87/PIVOT. Project §5.4 describes that result as stable GO after the Competition increase. Since the example does not specify per-dimension confidence, retain and report this discrepancy rather than altering the sensitivity rule.

## Evidence

Unit coverage: `tests/test_verdict.py`; endpoint function checks: `tests/test_verdict_api.py`; worked example source: Project §5.4. Run `python -m pytest tests/test_verdict.py tests/test_verdict_api.py -q`.
