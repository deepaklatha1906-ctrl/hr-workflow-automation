"""Canonical cross-agent event names and the small payload they carry.

Agents publish one of these events after a domain action. The handoff table
(`handoff_rules`) decides what happens next; an LLM never picks a target agent.
Keeping the names here avoids typos between publishers, the seed table and the
action registry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Recruitment -> HR Operations / Recruitment
OFFER_SEND_REQUESTED = "offer.send.requested"
OFFER_ACCEPTED = "offer.accepted"
OFFER_DECLINED = "offer.declined"
OFFER_REJECTED = "offer.rejected"

# Attendance & Leave
LEAVE_DECISION = "leave.decision"
LEAVE_APPROVED = "leave.approved"
LEAVE_REJECTED = "leave.rejected"

# Employee Relations
GRIEVANCE_ESCALATE = "grievance.escalate"
GRIEVANCE_LOW = "grievance.low"

# HR Operations
ONBOARDING_COMPLETED = "onboarding.completed"
DOCUMENT_CHANGE = "document.change"
EMPLOYEE_RECORD_CHANGE = "employee.record.change"

ALL_EVENTS = frozenset(
    {
        OFFER_SEND_REQUESTED,
        OFFER_ACCEPTED,
        OFFER_DECLINED,
        OFFER_REJECTED,
        LEAVE_DECISION,
        LEAVE_APPROVED,
        LEAVE_REJECTED,
        GRIEVANCE_ESCALATE,
        GRIEVANCE_LOW,
        ONBOARDING_COMPLETED,
        DOCUMENT_CHANGE,
        EMPLOYEE_RECORD_CHANGE,
    }
)


@dataclass(frozen=True)
class DomainEvent:
    """A domain event ready to be routed through the handoff table."""

    name: str
    context: dict[str, Any] = field(default_factory=dict)
    actor_user_id: int | None = None
    workflow_run_id: int | None = None
    entity_type: str | None = None
    entity_id: int | None = None

    def __post_init__(self) -> None:
        if self.name not in ALL_EVENTS:
            raise ValueError(f"Unknown handoff event: {self.name}")


def offer_response_event(response: str) -> str:
    """Map a candidate response to the corresponding offer event name."""
    if response == "accepted":
        return OFFER_ACCEPTED
    if response == "declined":
        return OFFER_DECLINED
    raise ValueError("response must be 'accepted' or 'declined'")


def leave_decision_event(decision: str) -> str:
    """Map a leave decision to the corresponding leave event name."""
    if decision == "approved":
        return LEAVE_APPROVED
    if decision == "rejected":
        return LEAVE_REJECTED
    raise ValueError("decision must be 'approved' or 'rejected'")
