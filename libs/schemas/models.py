from datetime import date
from enum import StrEnum
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DimensionKey = Literal["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]
class VerdictValue(StrEnum):
    GO = "GO"
    PIVOT = "PIVOT"
    NO_GO = "NO-GO"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
class StabilityValue(StrEnum):
    STABLE = "STABLE"
    BORDERLINE = "BORDERLINE"

class SchemaModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class IdeaCard(SchemaModel):
    id: str
    name: str
    summary: str
    problem: str
    customer: str
    niche_tags: list[str]
    stage: str
    funding_usd: int | float
    source: str
    url: str
    published_at: date
    fetched_at: date
    text: str

class StudentProfile(SchemaModel):
    user_id: str
    skills: list[str]
    hours_per_week: int
    weeks_available: int
    team_size: int
    compute: str
    goal: str
    interests: list[str]

class EvidenceItem(SchemaModel):
    evidence_id: str
    card_id: str
    quote: str
    source: str
    url: str
    retrieved_at: str

class DimensionScore(SchemaModel):
    dimension: DimensionKey
    score: float = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]
    features: dict[str, Any]
    reason: str
    rubric_version: str
    model: str

class GateStatuses(SchemaModel):
    evidence: Literal["pass", "fail"]
    feasibility: Literal["pass", "fail"]
    risk: Literal["pass", "fail"]
    duplicate: Literal["pass", "fail"]
class Thresholds(SchemaModel):
    T_go: float
    T_no: float
    floor: float
class WhatWouldMakeGo(SchemaModel):
    change: str
    new_score: float = Field(ge=0, le=100)
    new_verdict: VerdictValue
class Sensitivity(SchemaModel):
    runs: int
    flipped: int
class VerdictVersions(SchemaModel):
    engine: str
    rubrics: str
    profile_weights: str
class Verdict(SchemaModel):
    idea_id: str
    version: int
    run_id: str
    verdict: VerdictValue
    stability: StabilityValue
    score: float = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    gates: GateStatuses
    weights: dict[DimensionKey, float]
    thresholds: Thresholds
    scores: list[DimensionScore]
    weakest_dimension: DimensionKey
    what_would_make_go: list[WhatWouldMakeGo]
    sensitivity: Sensitivity
    versions: VerdictVersions
    @field_validator("weights")
    @classmethod
    def weights_cover_dimensions(cls, value):
        if set(value) != set(DimensionKey.__args__) or sum(value.values()) != 100:
            raise ValueError("weights must cover all six dimensions and sum to 100")
        return value
    @model_validator(mode="after")
    def scores_cover_dimensions(self):
        if len(self.scores) != 6 or {s.dimension for s in self.scores} != set(DimensionKey.__args__):
            raise ValueError("scores must contain each dimension exactly once")
        return self

class TraceRecord(SchemaModel):
    run_id: str
    step_id: int
    parent_step: int | None
    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str
    input: str
    output: str
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: int
    retries: int
    model: str
    cache_hit: bool
    error: str | None
    ts: str
