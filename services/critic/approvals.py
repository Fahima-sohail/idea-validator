from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4


@dataclass
class Approval:
    id: str
    action: str
    estimated: float
    limit: float
    decision: str = "pending"


class ApprovalGate:
    """STUB: In-memory pending approvals; replace with the M2 approvals repository."""

    def __init__(self) -> None:
        self.pending: dict[str, Approval] = {}

    def check(self, action: str, estimated: float, limit: float) -> Approval | None:
        if estimated <= limit:
            return None
        approval = Approval(str(uuid4()), action, estimated, limit)
        self.pending[approval.id] = approval
        return approval

    def decide(self, approval_id: str, decision: str) -> Approval | None:
        approval = self.pending.get(approval_id)
        if approval is not None:
            approval.decision = decision
        return approval
