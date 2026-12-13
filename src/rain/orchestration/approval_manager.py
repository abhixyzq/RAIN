"""Scoped Human Approval Engine (Prohibits Paid Services; Narrowly Scopes Sensitive Ops)."""

from __future__ import annotations

from rain.orchestration.schemas import ApprovalDecision, ApprovalRequest


class ApprovalManager:
    """Manages narrowly scoped human approval decisions."""

    def __init__(self) -> None:
        self._pending: dict[str, ApprovalRequest] = {}
        self._decisions: dict[str, ApprovalDecision] = {}

    def request_approval(self, req: ApprovalRequest) -> ApprovalRequest:
        self._pending[req.approval_id] = req
        if req.operation == "PAID_SERVICE":
            self._decisions[req.approval_id] = ApprovalDecision(
                approval_id=req.approval_id, approved=False, decided_by="zero_cost_policy"
            )
        return req

    def decide(self, approval_id: str, approved: bool, *, decided_by: str = "user") -> ApprovalDecision:
        req = self._pending.get(approval_id)
        if req and req.operation == "PAID_SERVICE" and approved:
            raise PermissionError("PAID_SERVICE approvals are permanently blocked by zero-cost policy.")
        dec = ApprovalDecision(approval_id=approval_id, approved=approved, decided_by=decided_by)
        self._decisions[approval_id] = dec
        return dec

    def is_approved(self, approval_id: str) -> bool:
        dec = self._decisions.get(approval_id)
        return bool(dec and dec.approved)
