"""Edit-then-approve test: the edited payload is what executes."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.engine import edit_and_approve
from app.core.constants import (
    ACTION_LEAVE_DECISION,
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


def test_edit_then_approve_executes_edited_payload(seeded_db: Session) -> None:
    admin = _admin(seeded_db)
    calls: list[dict] = []

    def handler(_db: Session, _approval: Approval, payload: dict) -> dict:
        calls.append(payload)
        return {"applied_days": payload["days"]}

    handlers = {ACTION_LEAVE_DECISION: handler}
    run, approval = start_approval_workflow(
        seeded_db,
        workflow_type="leave_request",
        action_type=ACTION_LEAVE_DECISION,
        payload={"leave_request_id": 12, "employee_id": 4, "status": "approved", "days": 3},
        requested_by_agent="attendance_leave",
        entity_type="leave_request",
        entity_id=12,
        requested_by_user_id=admin.id,
        handlers=handlers,
    )

    edit_and_approve(
        seeded_db,
        approval,
        payload={
            "leave_request_id": 12,
            "employee_id": 4,
            "status": "approved",
            "days": 2,
        },
        user=admin,
        comment="Only two days are available",
    )
    seeded_db.commit()
    assert approval.status == ApprovalStatus.EDITED
    assert approval.effective_payload["days"] == 2

    resumed = resume_approval_workflow(
        seeded_db,
        thread_id=run.thread_id,
        resume_value={"approval_id": approval.id, "decision": "edited"},
        handlers=handlers,
    )

    assert resumed.status == WorkflowStatus.COMPLETED
    assert calls == [
        {"leave_request_id": 12, "employee_id": 4, "status": "approved", "days": 2}
    ]

    edited_audit = seeded_db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "approval.edited")
        .order_by(AuditLog.id.desc())
    )
    assert edited_audit is not None
    assert edited_audit.details_json is not None
    assert edited_audit.details_json["changed_keys"] == ["days"]

    applied_audit = seeded_db.scalar(
        select(AuditLog)
        .where(
            AuditLog.action == "approval.applied",
            AuditLog.workflow_run_id == run.id,
        )
    )
    assert applied_audit is not None
    assert applied_audit.details_json is not None
    assert applied_audit.details_json["payload"]["days"] == 2
