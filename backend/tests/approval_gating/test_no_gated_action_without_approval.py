"""End-to-end gating test: no side effect may run before approval."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.engine import (
    ApprovalRequired,
    approve_approval,
    execute_gated_action,
)
from app.core.constants import (
    ACTION_DOCUMENT_CHANGE,
    ApprovalStatus,
    WorkflowStatus,
)
from app.models.approval import Approval
from app.models.audit_log import AuditLog
from app.models.user import User
from app.orchestrator.service import resume_approval_workflow, start_approval_workflow
from tests.conftest import ADMIN_EMAIL


def _admin(db: Session) -> User:
    user = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert user is not None
    return user


def test_no_gated_action_runs_before_approval(seeded_db: Session) -> None:
    admin = _admin(seeded_db)
    calls: list[dict] = []

    def handler(_db: Session, _approval: Approval, payload: dict) -> dict:
        calls.append(payload)
        return {"updated": True}

    handlers = {ACTION_DOCUMENT_CHANGE: handler}
    run, approval = start_approval_workflow(
        seeded_db,
        workflow_type="document_change",
        action_type=ACTION_DOCUMENT_CHANGE,
        payload={"title": "New policy", "email": "person@example.com"},
        requested_by_agent="hr_operations",
        entity_type="document",
        entity_id=99,
        requested_by_user_id=admin.id,
        handlers=handlers,
    )

    assert run.status == WorkflowStatus.WAITING_APPROVAL
    assert run.current_node == "await_approval"
    assert approval.status == ApprovalStatus.PENDING
    assert calls == []

    # Direct execution is blocked while the approval is pending.
    with pytest.raises(ApprovalRequired) as excinfo:
        execute_gated_action(
            seeded_db,
            approval_id=approval.id,
            action_type=ACTION_DOCUMENT_CHANGE,
            handler=handler,
        )
    assert excinfo.value.status_code == 409
    assert calls == []

    # The approval request itself is audited with the payload masked.
    requested = seeded_db.scalar(
        select(AuditLog).where(
            AuditLog.action == "approval.requested",
            AuditLog.workflow_run_id == run.id,
        )
    )
    assert requested is not None
    assert requested.details_json is not None
    assert requested.details_json["payload"]["email"] != "person@example.com"

    approve_approval(seeded_db, approval, user=admin, comment="Approved")
    seeded_db.commit()

    resumed = resume_approval_workflow(
        seeded_db,
        thread_id=run.thread_id,
        resume_value={"approval_id": approval.id, "decision": "approved"},
        handlers=handlers,
    )

    assert resumed.status == WorkflowStatus.COMPLETED
    assert calls == [{"title": "New policy", "email": "person@example.com"}]

    actions = {
        row.action
        for row in seeded_db.scalars(
            select(AuditLog).where(AuditLog.workflow_run_id == run.id)
        ).all()
    }
    assert {
        "approval.requested",
        "workflow.waiting_approval",
        "approval.approved",
        "workflow.resumed",
        "approval.applied",
        "workflow.completed",
    }.issubset(actions)


def test_rejected_workflow_applies_no_side_effect(seeded_db: Session) -> None:
    from app.approvals.engine import reject_approval

    admin = _admin(seeded_db)
    calls: list[dict] = []

    def handler(_db: Session, _approval: Approval, payload: dict) -> dict:
        calls.append(payload)
        return {"updated": True}

    handlers = {ACTION_DOCUMENT_CHANGE: handler}
    run, approval = start_approval_workflow(
        seeded_db,
        workflow_type="document_change",
        action_type=ACTION_DOCUMENT_CHANGE,
        payload={"title": "Rejected change"},
        requested_by_agent="hr_operations",
        requested_by_user_id=admin.id,
        handlers=handlers,
    )

    reject_approval(seeded_db, approval, user=admin, comment="Not approved")
    seeded_db.commit()

    resumed = resume_approval_workflow(
        seeded_db,
        thread_id=run.thread_id,
        resume_value={"approval_id": approval.id, "decision": "rejected"},
        handlers=handlers,
    )

    assert resumed.status == WorkflowStatus.COMPLETED
    assert calls == []
    actions = {
        row.action
        for row in seeded_db.scalars(
            select(AuditLog).where(AuditLog.workflow_run_id == run.id)
        ).all()
    }
    assert "workflow.side_effect_skipped" in actions
    assert "approval.applied" not in actions
