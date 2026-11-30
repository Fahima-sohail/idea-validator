from typing import Any
from pydantic import BaseModel, ConfigDict
from .models import DimensionScore, EvidenceItem, IdeaCard, StudentProfile, TraceRecord, Verdict

class EndpointModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

class FetchRequest(EndpointModel):
    # ADDED: Guide §3 does not name the fetch target field; url is needed to fetch a page.
    url: str
class FetchResponse(EndpointModel):
    # ADDED: Guide §3 does not name a fetch response field; text carries sanitized fetched content.
    text: str
class SearchRequest(EndpointModel):
    # ADDED: Guide §3 says query with filters but defines neither request field names nor filter JSON shape.
    query: str
    filters: dict[str, Any]
class SearchResponse(EndpointModel):
    # ADDED: Guide §3 says ranked evidence items but does not name the response field.
    evidence_items: list[EvidenceItem]
class ScoreRequest(EndpointModel):
    # ADDED: Guide §3 names rubric but does not define its JSON shape.
    rubric: dict[str, Any]
    idea: IdeaCard
    evidence: list[EvidenceItem]
class ScoreResponse(DimensionScore):
    pass
class VerdictRequest(EndpointModel):
    scores: list[DimensionScore]
    profile: StudentProfile
    # ADDED: Guide §3 names config but does not define its JSON shape.
    config: dict[str, Any]
class VerdictResponse(Verdict):
    pass
class WhatIfRequest(VerdictRequest):
    pass
class WhatIfResponse(Verdict):
    pass
class ClaimCheck(EndpointModel):
    # ADDED: Guide §3 does not define the claim object's text field.
    claim: str
    evidence_ids: list[str]
class CheckRequest(EndpointModel):
    claims: list[ClaimCheck]
class ClaimResult(EndpointModel):
    # ADDED: Guide §3 says the result is per claim but does not name this output key.
    claim: str
    supported: bool
class CheckResponse(EndpointModel):
    # ADDED: Guide §3 does not name the per-claim response collection field.
    claims: list[ClaimResult]
class TraceWriteRequest(TraceRecord):
    pass
class TraceWriteResponse(TraceRecord):
    pass
class TraceReadRequest(EndpointModel):
    # ADDED: Guide §3 shows /runs/{id}/trace but does not define a request model field name.
    run_id: str
class TraceReadResponse(EndpointModel):
    # ADDED: Guide §3 says read trace records but does not name the collection field.
    records: list[TraceRecord]
