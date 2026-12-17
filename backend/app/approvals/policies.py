"""Declarative approval policy constants.

The policy is deliberately small in P2: every gated action requires an HR
decision, and both HR roles may decide. Separation-of-duties rules can be
added here later without touching the state machine.
"""

from __future__ import annotations

from app.core.constants import (
    ACTION_DOCUMENT_CHANGE,
    ACTION_EMPLOYEE_RECORD_CHANGE,
    ACTION_GRIEVANCE_ESCALATE,
    ACTION_LEAVE_DECISION,
    ACTION_OFFER_SEND,
    ApprovalStatus,
    UserRole,
)

# Both HR roles can read the inbox and decide approvals.
APPROVER_ROLES: tuple[UserRole, ...] = (UserRole.HR_ADMIN, UserRole.HR_EXECUTIVE)

# Only HR administrators may read the full audit trail.
AUDIT_READ_ROLES: tuple[UserRole, ...] = (UserRole.HR_ADMIN,)

# Statuses that allow the gated side effect to execute.
APPROVED_STATUSES: frozenset[ApprovalStatus] = frozenset(
    {ApprovalStatus.APPROVED, ApprovalStatus.EDITED}
)

# Every action that must pass through the approval engine.
GATED_ACTIONS: frozenset[str] = frozenset(
    {
        ACTION_OFFER_SEND,
        ACTION_LEAVE_DECISION,
        ACTION_GRIEVANCE_ESCALATE,
        ACTION_DOCUMENT_CHANGE,
        ACTION_EMPLOYEE_RECORD_CHANGE,
    }
)


def is_gated_action(action_type: str) -> bool:
    return action_type in GATED_ACTIONS
