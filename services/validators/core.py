from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

DIMENSIONS = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")
GROUPS = {
    "demand_pain": ("demand_pain",),
    "competition_differentiation": ("competition", "differentiation"),
    "feasibility": ("feasibility",),
    "risk": ("risk",),
    "learning": ("learning",),
}
COMPLAINT_TERMS = ("slow", "broken", "hard to", "pain", "problem", "fails", "missing", "expensive")


@dataclass
class FeatureComputer:
    def compute(self, evidence: list[dict[str, Any]], idea_text: str, profile: dict[str, Any] | None) -> dict[str, Any]:
        # Count only URL-backed sources. Partner checkpoint excerpts have no source URL and
        # "partner_checkpoint" is an import label, not a publishing platform.
        sourced = [item for item in evidence if str(item.get("url") or "").strip()]
        sources = {str(item["url"]).strip() for item in sourced}
        platforms = {
            str(item.get("source", "")).casefold()
            for item in sourced
            if str(item.get("source", "")).strip().casefold() not in {"", "partner_checkpoint", "unknown"}
        }
        complaint_count = sum(
            any(term in str(item.get("quote", "")).casefold() for term in COMPLAINT_TERMS)
            for item in evidence
        )
        texts = [str(item.get("quote", "")).casefold() for item in evidence]
        joined = " ".join(texts)
        feature_set: dict[str, Any] = {
            "n_sources": len(sources),
            "n_platforms": len(platforms),
            "complaint_count": complaint_count,
            "trend_growth": None,
            "direct_competitor_count": sum(text.count(term) for text in texts for term in ("alternative", "competitor", "instead")),
            "competitor_gap_count": sum(text.count(term) for text in texts for term in ("missing", "gap", "unsupported")),
            "legal_risk_flags": sum(term in joined for term in ("legal", "license", "copyright")),
            "privacy_risk_flags": sum(term in joined for term in ("privacy", "personal data", "tracking")),
            "safety_risk_flags": sum(term in joined for term in ("safety", "harm", "unsafe")),
            "platform_dependency_flags": sum(term in joined for term in ("api key", "platform policy", "rate limit")),
            "interest_overlap": 0,
            "portfolio_artifact": 0,
        }
        if profile is not None:
            idea_terms = set(re.findall(r"[a-z0-9]+", idea_text.casefold()))
            interests = profile.get("interests", [])
            skills = profile.get("skills", [])
            feature_set.update({
                "available_hours": float(profile.get("hours_per_week", 0)) * int(profile.get("weeks_available", 0)),
                "team_size": int(profile.get("team_size", 1)),
                "compute": str(profile.get("compute", "")),
                "skill_overlap": sum(
                    1 for skill in profile.get("skills", [])
                    if re.search(r"\b" + re.escape(str(skill)) + r"\b", idea_text, re.IGNORECASE)
                ),
                "interest_overlap": sum(1 for interest in interests if set(re.findall(r"[a-z0-9]+", str(interest).casefold())) & idea_terms),
                "portfolio_artifact": int(str(profile.get("goal", "")).casefold() in {"portfolio", "course_project"}),
            })
        return feature_set


FEATURES = FeatureComputer()


async def group_scores(
    group: str,
    evidence: list[dict[str, Any]],
    features: dict[str, Any],
    scorer: Callable[..., Awaitable[dict[str, Any]]] | None,
) -> list[dict[str, Any]]:
    dimensions = GROUPS[group]
    if not evidence:
        return [empty_source_abstention(dimension) for dimension in dimensions]
    if scorer is None:
        return [abstention(dimension, "Scorer service is not configured.") for dimension in dimensions]
    async def call(dimension: str) -> dict[str, Any]:
        try:
            timeout = float(os.environ.get("VALIDATORS_SCORER_TIMEOUT_SECONDS", "210"))
            return await asyncio.wait_for(scorer(dimension, evidence, features), timeout=timeout)
        except (asyncio.TimeoutError, TimeoutError):
            return timeout_abstention(dimension)
        except Exception as exc:  # guarded boundary; details are not exposed to callers
            return abstention(dimension, f"Scorer failed ({type(exc).__name__}).")
    return list(await asyncio.gather(*(call(dimension) for dimension in dimensions)))


def abstention(dimension: str, reason: str) -> dict[str, Any]:
    return {
        "abstained": True,
        "dimension": dimension,
        "reason": reason,
        "rubric_version": f"{dimension}@v1",
    }


def timeout_abstention(dimension: str) -> dict[str, Any]:
    return abstention(dimension, "Scorer tool timeout.")


def empty_source_abstention(dimension: str) -> dict[str, Any]:
    return abstention(dimension, "No evidence returned by the knowledge base.")


async def collect_scores(evidence: list[dict[str, Any]], features: dict[str, Any], scorer: Callable[..., Awaitable[dict[str, Any]]]) -> list[dict[str, Any]]:
    groups = await asyncio.gather(*(
        group_scores(group, evidence, features, scorer) for group in GROUPS
    ))
    scores = [score for group_result in groups for score in group_result]
    return sorted(scores, key=lambda item: DIMENSIONS.index(item.get("dimension", "learning")))
