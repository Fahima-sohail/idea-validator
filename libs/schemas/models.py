from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IdeaCard(ContractModel):
    id: str
    name: str
    summary: str | None = None
    problem: str | None = None
    customer: str | None = None
    niche_tags: list[str] = Field(default_factory=list)
    stage: str = "unknown"
    funding_usd: float | None = None
    source: str | None = None
    url: str | None = None
    published_at: str | None = None
    fetched_at: str | None = None
    text: str = ""


class StudentProfile(ContractModel):
    user_id: str
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(ge=0)
    weeks_available: int = Field(ge=0)
    team_size: int = Field(ge=1)
    compute: str
    goal: str
    interests: list[str] = Field(default_factory=list)


class EvidenceItem(ContractModel):
    evidence_id: str
    card_id: str
    quote: str
    source: str | None = None
    url: str | None = None
    retrieved_at: str | None = None


class DimensionScore(ContractModel):
    dimension: Literal[
        "demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"
    ]
    score: float = Field(ge=0, le=5)
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str]
    features: dict[str, Any]
    reason: str
    rubric_version: str
    model: str


class ScoreAbstention(ContractModel):
    # ADDED: The Guide specifies abstention behavior but no JSON response shape.
    abstained: Literal[True] = True
    dimension: str
    reason: str
    rubric_version: str


class ScoreRequest(ContractModel):
    rubric: dict[str, Any]
    idea: IdeaCard
    evidence: list[EvidenceItem]
    # ADDED: M9 computed features must be supplied to M10, but Guide §3's input
    # only lists rubric, idea and evidence.
    computed_features: dict[str, Any] = Field(default_factory=dict)


class ClaimCheck(ContractModel):
    claim: str
    evidence_ids: list[str]
    # ADDED: Quote is necessary to verify that an asserted claim matches evidence;
    # Guide §3 only lists claim and evidence ids.
    quote: str


class ClaimResult(ContractModel):
    claim: str
    supported: bool
    # ADDED: Per-claim reasons and injection flag are unspecified in Guide §3.
    reason: str
    injection_detected: bool = False


class CheckRequest(ContractModel):
    claims: list[ClaimCheck]


class CheckResponse(ContractModel):
    claims: list[ClaimResult]


class ValidationRequest(ContractModel):
    # ADDED: No JSON contract for the M9 workflow is defined in Guide §3.
    idea: IdeaCard
    profile: StudentProfile


class ValidationResponse(ContractModel):
    # ADDED: Container is needed to return the six M9 dimension outputs.
    scores: list[DimensionScore | ScoreAbstention]
    evidence: list[EvidenceItem]
    features: dict[str, Any]


class CriticInputRequest(ContractModel):
    # ADDED: Project §4 requires an input rail but defines no request envelope.
    idea: dict[str, Any]


class CriticInputResponse(ContractModel):
    # ADDED: Project §4 requires input rejection but defines no response envelope.
    accepted: bool
    reasons: list[str]
    schema_errors: list[dict[str, Any]] = Field(default_factory=list)


class BudgetCheckRequest(ContractModel):
    # ADDED: Project §4 names an above-budget approval gate but defines no fields.
    action: str = Field(min_length=1, max_length=200)
    estimated: float = Field(ge=0)
    limit: float = Field(ge=0)


class BudgetCheckResponse(ContractModel):
    # ADDED: Project §4 names an approval gate but defines no response.
    allowed: bool
    approval_id: str | None = None
    decision: str


class ApprovalDecisionRequest(ContractModel):
    # ADDED: No approval-decision request schema is specified in Project §4.
    decision: Literal["approved", "declined"]


class ApprovalDecisionResponse(ContractModel):
    # ADDED: No approval-decision response schema is specified in Project §4.
    approval_id: str
    decision: str
    allowed: bool
