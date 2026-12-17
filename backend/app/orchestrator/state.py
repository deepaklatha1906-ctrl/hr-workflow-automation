"""Typed state shared by the approval-gated LangGraph workflow.

The graph is intentionally generic in P2. Specialist agents (P3-P6) supply the
action type and payload and register a side-effect handler; the orchestrator
always creates the approval, interrupts, and only then applies the handler.
"""

from __future__ import annotations

from typing import Any, TypedDict


class ApprovalWorkflowState(TypedDict, total=False):
    # Identity
    workflow_run_id: int
    thread_id: str
    workflow_type: str

    # Proposed action
    action_type: str
    entity_type: str | None
    entity_id: int | None
    payload: dict[str, Any]
    requested_by_agent: str
    requested_by_user_id: int | None

    # Human decision
    approval_id: int | None
    decision: str | None
    decided_by_user_id: int | None
    decision_comment: str | None

    # Result
    applied: bool
    result: dict[str, Any] | None
    current_node: str
    error: str | None
