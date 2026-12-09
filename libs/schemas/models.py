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
    # ADDED: M8 requires every generated idea to retain its M6/M7 gap evidence citations.
    gap_evidence_ids: list[str] = Field(default_factory=list)


class StudentProfile(ContractModel):
    user_id: str
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(ge=0)
    weeks_available: int = Field(ge=0)
    team_size: int = Field(ge=1)
    compute: str
    goal: str
    interests: list[str] = Field(default_factory=list)


# ADDED: Guide §3 defines public APIs but does not enumerate M2's internal user/profile/cache endpoints.
class UserCreateRequest(ContractModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=256)


class UserAuthRequest(ContractModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=256)


class UserRecord(ContractModel):
    id: str
    email: str
    created_at: str


class AuthenticatedUser(ContractModel):
    id: str
    email: str


class ProfileRecord(ContractModel):
    profile: StudentProfile
    # ADDED: profile version is needed to isolate cached verdicts after profile changes.
    profile_version: int = Field(ge=1)


class CacheWriteRequest(ContractModel):
    # ADDED: Cache keys/values are not defined in Guide §3; versions are required by Project §4 M2.
    profile_version: int = Field(ge=1)
    rubric_version: str = Field(min_length=1)
    value: dict[str, Any]


class CacheReadResponse(ContractModel):
    # ADDED: Guide §3 does not define cache endpoint response fields.
    cache_hit: bool
    value: dict[str, Any] | None = None


class CacheWriteResponse(ContractModel):
    # ADDED: Guide §3 does not define cache write response fields.
    cache_hit: bool
    ttl_seconds: int = Field(ge=1)


class EvidenceItem(ContractModel):
    evidence_id: str
    card_id: str
    # ADDED: a readable card title lets Discover render retrieved sources without exposing opaque IDs as headings.
    name: str | None = None
    quote: str
    source: str | None = None
    url: str | None = None
    retrieved_at: str | None = None


# ADDED: Guide §3 names M6 POST /search and its filters but leaves the request and response envelopes implicit.
class SearchRequest(ContractModel):
    query: str = Field(min_length=1, max_length=4000)
    date_from: str | None = None
    date_to: str | None = None
    source: str | None = None
    niche: str | None = None
    limit: int = Field(default=10, ge=1, le=100)


class SearchResponse(ContractModel):
    evidence: list[EvidenceItem]
    freshness: dict[str, str | None]
    coverage: dict[str, Any]


# ADDED: Project M7 requires niche/trend/gap endpoints but Guide §3 has no M7 JSON envelopes.
class NicheRecord(ContractModel):
    name: str
    size: int = Field(ge=0)
    trend: Literal["rising", "flat", "saturated"]


class NicheTrendRecord(ContractModel):
    name: str
    trend: Literal["rising", "flat", "saturated"]
    monthly: list[dict[str, Any]]


class NicheGapRecord(ContractModel):
    name: str
    complaint_cards: int = Field(ge=0)
    product_count: int = Field(ge=0)
    evidence_card_ids: list[str]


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
    # Guide §3 requires unsupported score dimensions to abstain instead of inventing scores.
    abstained: Literal[True] = True
    dimension: str
    reason: str
    rubric_version: str


class VerdictRequest(ContractModel):
    scores: list[DimensionScore | ScoreAbstention]
    profile: StudentProfile
    config: dict[str, Any] = Field(default_factory=dict)
    # ADDED: Project §5.2 gates need counts/assessments not carried by the Guide's six scores.
    gate_inputs: dict[str, Any] = Field(default_factory=dict)
    challenges: list[dict[str, Any]] = Field(default_factory=list)
    idea_id: str = ""
    run_id: str = ""
    version: int = Field(default=1, ge=1)


class WhatIfRequest(VerdictRequest):
    pass


class VerdictResponse(ContractModel):
    idea_id: str
    version: int
    run_id: str
    verdict: Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT EVIDENCE"]
    stability: Literal["STABLE", "BORDERLINE"]
    score: float = Field(ge=0, le=100)
    confidence: float = Field(ge=0, le=1)
    gates: dict[str, Literal["pass", "fail", "unknown"]]
    gate_details: dict[str, str]
    weights: dict[str, float]
    thresholds: dict[str, float]
    scores: list[DimensionScore | ScoreAbstention]
    weakest_dimension: str | None
    what_would_make_go: list[dict[str, Any]]
    sensitivity: dict[str, Any]
    challenge_adjustments: dict[str, float]
    versions: dict[str, str]


class WhatIfResponse(ContractModel):
    idea_id: str
    run_id: str
    version: int
    current_verdict: Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT EVIDENCE"]
    what_would_make_go: list[dict[str, Any]]


class FetchRequest(ContractModel):
    # ADDED: Guide §3 identifies POST /fetch but does not enumerate its request fields.
    url: str
    run_id: str
    method: Literal["GET", "POST"] = "GET"
    # ADDED: Product Hunt's documented official API is GraphQL POST; body carries its query.
    body: dict[str, Any] | None = None
    # ADDED: model API requests need longer than the default source-fetch timeout.
    timeout_seconds: float | None = Field(default=None, ge=1, le=300)


class FetchResponse(ContractModel):
    # ADDED: Guide §3 names M5 /fetch but does not define a response envelope.
    url: str
    status_code: int
    content_type: str
    body: str
    fetched_at: str
    cache_hit: bool
    removed: dict[str, int]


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
    # ADDED: M3 retrieves evidence in its own workflow step before calling M9.
    evidence: list[EvidenceItem] | None = None
    # ADDED: lets M9 charge hosted scorer fallback calls to the parent M3 run.
    run_id: str | None = None


class ValidationResponse(ContractModel):
    # ADDED: Container is needed to return the six M9 dimension outputs.
    scores: list[DimensionScore | ScoreAbstention]
    evidence: list[EvidenceItem]
    features: dict[str, Any]
    # ADDED: disclose when local scoring fell back to a hosted provider.
    fallbacks: list[dict[str, str]] = Field(default_factory=list)
    # ADDED: propagate provider-reported token/cost usage into M13; values remain explicitly unreported if absent.
    usage: dict[str, Any] = Field(default_factory=dict)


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


class TraceRecord(ContractModel):
    run_id: str
    step_id: int = Field(ge=0)
    parent_step: int | None = Field(default=None, ge=0)
    agent: str
    kind: Literal["tool_call", "llm_call", "decision"]
    tool: str | None = None
    input: Any
    output: Any
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0, ge=0)
    latency_ms: int = Field(default=0, ge=0)
    retries: int = Field(default=0, ge=0)
    model: str | None = None
    cache_hit: bool = False
    error: str | None = None
    ts: str | None = None
    # ADDED: The Guide trace example has no page counter or explicit metric signals.
    pages: int = Field(default=0, ge=0)
    signals: list[Literal["fallback", "approval", "blocked_injection"]] = Field(default_factory=list)
    # ADDED: Guide §7 says each verdict records prompt versions but TraceRecord has no such field.
    prompt_versions: dict[str, str] = Field(default_factory=dict)


class RunBudgetCheckRequest(ContractModel):
    # ADDED: Guide §7 requires budgets but Guide §3 does not define a budget endpoint.
    run_id: str
    tokens: int = Field(default=0, ge=0)
    pages: int = Field(default=0, ge=0)
    steps: int = Field(default=1, ge=0)
    cost_usd: float = Field(default=0, ge=0)


class RunBudgetCheckResponse(ContractModel):
    # ADDED: No budget response shape is specified in Guide §7.
    allowed: bool
    exceeded: list[str] = Field(default_factory=list)
    usage: dict[str, Any]
    limits: dict[str, Any]


class ClarifyingQuestion(ContractModel):
    # ADDED: Project U5 requires material questions but doesn't define this field.
    question: str
    changes_result: bool


class ValidateRunRequest(ContractModel):
    # ADDED: M3 has no internal request schema in Guide §3.
    idea: IdeaCard
    profile: StudentProfile
    run_id: str | None = None
    questions: list[ClarifyingQuestion] = Field(default_factory=list)
    verdict_config: dict[str, Any] = Field(default_factory=dict)
    # ADDED: M8 and M3 share one run trace, requiring sequence continuation across service boundaries.
    starting_step_id: int = Field(default=1, ge=1)
    parent_step: int | None = Field(default=None, ge=0)


class ValidateRunResponse(ContractModel):
    # ADDED: M3's internal result envelope isn't defined by Guide §3.
    run_id: str
    status: Literal["complete", "awaiting_clarification", "awaiting_approval", "failed"]
    verdict_card: dict[str, Any] | None = None
    question: str | None = None
    error: str | None = None


class ValidateVersion2Request(ContractModel):
    # ADDED: Versioned rerun input is not defined in the internal Guide APIs.
    previous_run_id: str
    idea: IdeaCard
    profile: StudentProfile
    changed_fields: list[str]
    verdict_config: dict[str, Any] = Field(default_factory=dict)


class IdeaProposal(ContractModel):
    # ADDED: Project §3.1 requires M8 idea proposals and gap citations, not a JSON model.
    name: str
    summary: str
    problem: str
    customer: str
    niche_tags: list[str] = Field(default_factory=list)
    gap_evidence_ids: list[str] = Field(min_length=1)
    complaints: list[str] = Field(default_factory=list)
    missing_features: list[str] = Field(default_factory=list)


class DiscoverRequest(ContractModel):
    # ADDED: Guide §3 lists M1 /discover but no internal M8 request model.
    profile: StudentProfile
    niche_wish: str
    run_id: str | None = None


class DiscoverResponse(ContractModel):
    # ADDED: Project §3.1 does not define the M8 result envelope.
    run_id: str
    status: Literal["complete", "awaiting_approval", "failed"]
    rounds_completed: int = Field(ge=0, le=3)
    survivors: list[IdeaProposal] = Field(default_factory=list)
    defeated: list[str] = Field(default_factory=list)
    rejected_ideas: int = Field(default=0, ge=0)
    validations: list[dict[str, Any]] = Field(default_factory=list)
    # ADDED: retain the exact M6 evidence fetched for Discover so the UI can show
    # retrieved partner data even when M8 proposes no new ideas.
    retrieved_evidence: list[EvidenceItem] = Field(default_factory=list)
    question: str | None = None
    error: str | None = None
