"""Deterministic M11 verdict rules (Project §§5.2–5.4)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

DIMENSIONS = (
    "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning",
)
FLOOR_DIMENSIONS = DIMENSIONS[:5]


def _scores_by_dimension(scores: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for raw in scores:
        item = deepcopy(raw)
        dimension = item.get("dimension")
        if dimension not in DIMENSIONS:
            raise ValueError(f"unsupported score dimension: {dimension}")
        if dimension in result:
            raise ValueError(f"duplicate score dimension: {dimension}")
        score = item.get("score")
        confidence = item.get("confidence")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 5:
            raise ValueError(f"{dimension} score must be between 0 and 5")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
            raise ValueError(f"{dimension} confidence must be between 0 and 1")
        result[dimension] = item
    missing = set(DIMENSIONS) - result.keys()
    if missing:
        raise ValueError(f"missing dimension scores: {', '.join(sorted(missing))}")
    return result


def _weights(profile: dict[str, Any], config: dict[str, Any]) -> dict[str, float]:
    goal = str(profile.get("goal", "")).casefold().replace(" ", "_")
    profiles = config.get("weights_by_goal", {})
    if goal not in profiles:
        raise ValueError(f"no weight preset configured for profile goal: {goal}")
    weights = profiles[goal]
    if set(weights) != set(DIMENSIONS):
        raise ValueError("weight preset must define exactly the six dimensions")
    normalized = {dimension: float(weights[dimension]) for dimension in DIMENSIONS}
    if any(value <= 0 for value in normalized.values()) or abs(sum(normalized.values()) - 100) > 1e-8:
        raise ValueError("weights must be positive and sum to 100")
    return normalized


def _merged_features(scores: dict[str, dict[str, Any]], gate_inputs: dict[str, Any]) -> dict[str, Any]:
    features: dict[str, Any] = {}
    for dimension in DIMENSIONS:
        candidate = scores[dimension].get("features", {})
        if isinstance(candidate, dict):
            features.update(candidate)
    features.update(gate_inputs)
    return features


def _gate_results(scores: dict[str, dict[str, Any]], profile: dict[str, Any], features: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
    gates: dict[str, str] = {}
    details: dict[str, str] = {}

    n_sources = features.get("n_sources")
    n_platforms = features.get("n_platforms")
    if n_sources is None or n_platforms is None:
        gates["evidence"] = "unknown"
        details["evidence"] = "Independent source and platform counts are missing."
    elif n_sources >= 3 and n_platforms >= 2:
        gates["evidence"] = "pass"
        details["evidence"] = "At least 3 independent sources on at least 2 platforms."
    else:
        gates["evidence"] = "fail"
        details["evidence"] = f"Requires 3 sources and 2 platforms; found {n_sources} and {n_platforms}."

    available_hours = float(profile.get("hours_per_week", 0)) * float(profile.get("weeks_available", 0))
    estimated_hours = features.get("estimated_hours")
    if estimated_hours is None:
        gates["feasibility"] = "unknown"
        details["feasibility"] = "Estimated build hours are missing."
    elif estimated_hours <= available_hours:
        gates["feasibility"] = "pass"
        details["feasibility"] = f"Estimated {estimated_hours} hours fit the {available_hours:g} available hours."
    else:
        gates["feasibility"] = "fail"
        details["feasibility"] = f"Estimated {estimated_hours} hours exceed the {available_hours:g} available hours."

    if "legal_safety_blocker" in features:
        blocker = bool(features["legal_safety_blocker"])
    elif "legal_risk_flags" in features and "safety_risk_flags" in features:
        blocker = bool(features["legal_risk_flags"] or features["safety_risk_flags"])
    else:
        blocker = None
    if blocker is None:
        gates["risk"] = "unknown"
        details["risk"] = "Explicit legal/safety blocker assessment is missing."
    elif blocker:
        gates["risk"] = "fail"
        details["risk"] = str(features.get("risk_blocker_reason") or "A legal or safety blocker was reported.")
    else:
        gates["risk"] = "pass"
        details["risk"] = "No legal or safety blocker was reported."

    duplicate = features.get("duplicate_found")
    differentiation = float(scores["differentiation"]["score"])
    if duplicate is None:
        gates["duplicate"] = "unknown"
        details["duplicate"] = "Duplicate-product assessment is missing."
    elif duplicate and differentiation < 3:
        gates["duplicate"] = "fail"
        details["duplicate"] = str(features.get("duplicate_product") or "A same-user product with the same core features was reported.")
    else:
        gates["duplicate"] = "pass"
        details["duplicate"] = "Duplicate gate waived by differentiation >= 3." if duplicate else "No same-user duplicate was reported."
    return gates, details


def _classify(scores: dict[str, dict[str, Any]], weights: dict[str, float], config: dict[str, Any], confidence: float,
              gates: dict[str, str]) -> tuple[str, float, str | None]:
    failed = [name for name, status in gates.items() if status == "fail"]
    if "evidence" in failed:
        return "INSUFFICIENT EVIDENCE", 0.0, None
    if failed:
        return "NO-GO", 0.0, None
    if any(status == "unknown" for status in gates.values()) or confidence < 0.5 - 1e-12:
        return "INSUFFICIENT EVIDENCE", 0.0, None

    score = sum(weights[d] * float(scores[d]["score"]) for d in DIMENSIONS) / 5
    weakest = min(DIMENSIONS, key=lambda dimension: (float(scores[dimension]["score"]), DIMENSIONS.index(dimension)))
    floor_breach = any(float(scores[d]["score"]) < float(config["floor"]) for d in FLOOR_DIMENSIONS)
    if score >= float(config["T_go"]) and not floor_breach:
        return "GO", score, weakest
    if score >= float(config["T_no"]) or floor_breach:
        return "PIVOT", score, weakest
    return "NO-GO", score, weakest


def _adjust_challenges(scores: dict[str, dict[str, Any]], challenges: list[dict[str, Any]]) -> dict[str, float]:
    deductions = {dimension: 0.0 for dimension in DIMENSIONS}
    confidence_deductions = {dimension: 0.0 for dimension in DIMENSIONS}
    remaining = 1.0
    for challenge in challenges:
        if not challenge.get("accepted"):
            continue
        dimension = challenge.get("dimension")
        if dimension not in DIMENSIONS:
            continue
        reduction = min(0.5, remaining)
        deductions[dimension] += reduction
        confidence_deductions[dimension] += 0.1
        remaining -= reduction
    for dimension in DIMENSIONS:
        scores[dimension]["score"] = max(0.0, float(scores[dimension]["score"]) - deductions[dimension])
        scores[dimension]["confidence"] = max(0.0, float(scores[dimension]["confidence"]) - confidence_deductions[dimension])
    return deductions


def _sensitivity(weights: dict[str, float], scores: dict[str, dict[str, Any]], profile: dict[str, Any],
                 config: dict[str, Any], gates: dict[str, str], base_verdict: str,
                 source_count: int) -> dict[str, Any]:
    flips: list[dict[str, Any]] = []
    runs = 0
    for changed in DIMENSIONS:
        for direction in (-1, 1):
            varied = dict(weights)
            delta = weights[changed] * 0.2 * direction
            varied[changed] += delta
            remainder = 100 - weights[changed]
            for other in DIMENSIONS:
                if other != changed:
                    varied[other] -= delta * weights[other] / remainder
            result, _, _ = _classify(scores, varied, config, _confidence(scores, source_count), gates)
            runs += 1
            if result != base_verdict:
                flips.append({"change": f"{changed} weight {direction * 20:+d}%", "verdict": result})

    least_confident = min(DIMENSIONS, key=lambda dimension: (float(scores[dimension]["confidence"]), DIMENSIONS.index(dimension)))
    for direction in (-1, 1):
        varied = deepcopy(scores)
        varied[least_confident]["score"] = min(5.0, max(0.0, float(varied[least_confident]["score"]) + direction))
        result, _, _ = _classify(varied, weights, config, _confidence(varied, source_count), gates)
        runs += 1
        if result != base_verdict:
            flips.append({"change": f"{least_confident} score {direction:+d}", "verdict": result})
    return {"runs": runs, "flipped": len(flips), "flips": flips}


def _confidence(scores: dict[str, dict[str, Any]], source_count: int) -> float:
    mean = sum(float(scores[dimension]["confidence"]) for dimension in DIMENSIONS) / len(DIMENSIONS)
    return 0.7 * mean + 0.3 * min(1.0, source_count / 5)


def evaluate(scores: list[dict[str, Any]], profile: dict[str, Any], config: dict[str, Any], *,
             gate_inputs: dict[str, Any] | None = None, challenges: list[dict[str, Any]] | None = None,
             idea_id: str = "", run_id: str = "", version: int = 1) -> dict[str, Any]:
    abstentions = [item for item in scores if item.get("abstained") is True]
    if abstentions:
        weights = _weights(profile, config)
        features = gate_inputs or {}
        n_sources = features.get("n_sources")
        n_platforms = features.get("n_platforms")
        evidence_gate = "unknown" if n_sources is None or n_platforms is None else (
            "pass" if n_sources >= 3 and n_platforms >= 2 else "fail"
        )
        missing = sorted({str(item.get("dimension", "unknown")) for item in abstentions})
        ordered_scores = sorted(scores, key=lambda item: DIMENSIONS.index(item["dimension"]) if item.get("dimension") in DIMENSIONS else len(DIMENSIONS))
        rubric_versions = sorted({str(item.get("rubric_version")) for item in scores if item.get("rubric_version")})
        return {
            "idea_id": idea_id,
            "version": version,
            "run_id": run_id,
            "verdict": "INSUFFICIENT EVIDENCE",
            "stability": "BORDERLINE",
            "score": 0.0,
            "confidence": 0.0,
            "gates": {"evidence": evidence_gate, "scoring": "unknown"},
            "gate_details": {
                "evidence": "Evidence counts are unavailable." if evidence_gate == "unknown" else (
                    f"Requires 3 sources on 2 platforms; found {n_sources} source(s) on {n_platforms} platform(s)."
                    if evidence_gate == "fail" else "Evidence-count gate passed."
                ),
                "scoring": "No complete weighted score: scoring abstained for " + ", ".join(missing) + ".",
            },
            "weights": weights,
            "thresholds": {"T_go": config["T_go"], "T_no": config["T_no"], "floor": config["floor"]},
            "scores": ordered_scores,
            "weakest_dimension": None,
            "what_would_make_go": [],
            "sensitivity": {"runs": 0, "flipped": 0, "flips": [], "reason": "Not computed because one or more dimensions abstained."},
            "challenge_adjustments": {dimension: 0.0 for dimension in DIMENSIONS},
            "versions": {
                "engine": str(config.get("engine_version", "m11@v1")),
                "rubrics": ",".join(rubric_versions) or "unavailable",
                "profile_weights": str(config.get("weights_version", "weights@v1")),
            },
        }
    by_dimension = _scores_by_dimension(scores)
    weights = _weights(profile, config)
    deductions = _adjust_challenges(by_dimension, challenges or [])
    features = _merged_features(by_dimension, gate_inputs or {})
    gates, gate_details = _gate_results(by_dimension, profile, features)
    source_count = int(features.get("n_sources", 0))
    confidence = _confidence(by_dimension, source_count)
    verdict, weighted_score, weakest = _classify(by_dimension, weights, config, confidence, gates)
    if verdict == "INSUFFICIENT EVIDENCE" and any(status == "unknown" for status in gates.values()):
        gate_details["evidence_quality"] = "One or more hard-gate inputs are unavailable."
    stability = _sensitivity(weights, by_dimension, profile, config, gates, verdict, source_count)
    stability_label = "BORDERLINE" if stability["flipped"] else "STABLE"
    rubric_versions = sorted({str(by_dimension[d]["rubric_version"]) for d in DIMENSIONS})
    return {
        "idea_id": idea_id,
        "version": version,
        "run_id": run_id,
        "verdict": verdict,
        "stability": stability_label,
        "score": round(weighted_score, 2),
        "confidence": round(confidence, 2),
        "gates": gates,
        "gate_details": gate_details,
        "weights": weights,
        "thresholds": {"T_go": config["T_go"], "T_no": config["T_no"], "floor": config["floor"]},
        "scores": [by_dimension[dimension] for dimension in DIMENSIONS],
        "weakest_dimension": weakest,
        "what_would_make_go": [],
        "sensitivity": stability,
        "challenge_adjustments": deductions,
        "versions": {
            "engine": str(config.get("engine_version", "m11@v1")),
            "rubrics": ",".join(rubric_versions),
            "profile_weights": str(config.get("weights_version", "weights@v1")),
        },
    }


def sensitivity(scores: list[dict[str, Any]], profile: dict[str, Any], config: dict[str, Any], *,
                gate_inputs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Expose the same 14-run check used in evaluate for direct testing/callers."""
    return evaluate(scores, profile, config, gate_inputs=gate_inputs)["sensitivity"]


def what_would_make_go(scores: list[dict[str, Any]], profile: dict[str, Any], config: dict[str, Any],
                       gate_inputs: dict[str, Any] | None = None,
                       challenges: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """Find the smallest stable GO via 0.1 score steps on one dimension at a time.

    Candidates are ordered by total score increase, then dimension order. Applying
    a proposal must trigger fresh M9 scoring; the hypothetical score is not evidence.
    """
    original = _scores_by_dimension(scores)
    for step in range(1, 51):
        delta = step / 10
        for dimension in DIMENSIONS:
            current = float(original[dimension]["score"])
            if current + delta > 5:
                continue
            candidate = deepcopy(original)
            candidate[dimension]["score"] = round(current + delta, 1)
            result = evaluate(
                [candidate[d] for d in DIMENSIONS], profile, config,
                gate_inputs=gate_inputs, challenges=challenges,
            )
            if result["verdict"] == "GO" and result["stability"] == "STABLE":
                return {
                    "change": f"Raise {dimension} score from {current:g} to {current + delta:g}; re-run its scorer with new supporting evidence.",
                    "dimension": dimension,
                    "delta": round(delta, 1),
                    "new_score": result["score"],
                    "new_verdict": result["verdict"],
                    "new_stability": result["stability"],
                    "limitation": "Hypothetical score change only; it is not an evidence-backed result until scorers are rerun.",
                }
    return None
