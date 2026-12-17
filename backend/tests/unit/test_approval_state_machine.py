"""Approval state-machine unit tests."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.engine import (
    ApprovalConflict,
    ApprovalRequired,
    approve_approval,
    edit_and_approve,
    execute_gated_action,
    is_action_approved,
    reject_approval,
    require_approved_action,
)
from app.core.constants import ACTION_DOCUMENT_CHANGE, ApprovalStatus, WorkflowStatus
from app.models.approval import Approval
from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.workflow_run import WorkflowRun
from tests.conftest import ADMIN_EMAIL


def _admin(db: Session) -> User:
    user = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert user is not None
    return user


def _make_approval(
    db: Session,
    *,
    payload: dict | None = None,
    status: ApprovalStatus = ApprovalStatus.PENDING,
) -> tuple[WorkflowRun, Approval]:
    admin = _admin(db)
    run = WorkflowRun(
        thread_id=f"unit-{uuid4().hex}",
        workflow_type="document_change",
        status=WorkflowStatus.WAITING_APPROVAL,
        current_node="await_approval",
        created_by_user_id=admin.id,
    )
    db.add(run)
    db.flush()
    approval = Approval(
        workflow_run_id=run.id,
        action_type=ACTION_DOCUMENT_CHANGE,
        entity_type="document",
        entity_id=7,
        payload_json=payload or {"title": "Original title"},
        status=status,
        requested_by_agent="hr_operations",
        requested_by_user_id=admin.id,
        decided_by=admin.id if status != ApprovalStatus.PENDING else None,
        decided_at=datetime.now(timezone.utc) if status != ApprovalStatus.PENDING else None,
    )
    db.add(approval)
    db.commit()
    db.refresh(run)
    db.refresh(approval)
    return run, approval


def test_pending_approval_cannot_authorise_action(seeded_db: Session) -> None:
    _run, approval = _make_approval(seeded_db)
    assert not is_action_approved(approval)

    with pytest.raises(ApprovalRequired) as excinfo:
        require_approved_action(seeded_db, approval.id, ACTION_DOCUMENT_CHANGE)
    assert excinfo.value.status_code == 409


def test_approve_transitions_and_audits(seeded_db: Session) -> None:
    _run, approval = _make_approval(seeded_db)
    admin = _admin(seeded_db)

    approve_approval(seeded_db, approval, user=admin, comment="Looks good")
    seeded_db.commit()

    assert approval.status == ApprovalStatus.APPROVED
    assert approval.decided_by == admin.id
    assert is_action_approved(approval)
    assert require_approved_action(seeded_db, approval.id).id == approval.id

    audit = seeded_db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "approval.approved")
        .order_by(AuditLog.id.desc())
    )
    assert audit is not None
    assert audit.actor_user_id == admin.id
    assert audit.details_json is not None
    assert audit.details_json["approval_id"] == approval.id


def test_reject_transitions_and_blocks_action(seeded_db: Session) -> None:
    _run, approval = _make_approval(seeded_db)
    admin = _admin(seeded_db)

    reject_approval(seeded_db, approval, user=admin, comment="Not appropriate")
    seeded_db.commit()

    assert approval.status == ApprovalStatus.REJECTED
    assert not is_action_approved(approval)
    with pytest.raises(ApprovalRequired):
        require_approved_action(seeded_db, approval.id)


def test_edit_then_approve_uses_edited_payload(seeded_db: Session) -> None:
    _run, approval = _make_approval(seeded_db, payload={"title": "Original title"})
    admin = _admin(seeded_db)

    edit_and_approve(
        seeded_db,
        approval,
        payload={"title": "Edited title", "email": "person@example.com"},
        user=admin,
        comment="Corrected by HR",
    )
    seeded_db.commit()

    assert approval.status == ApprovalStatus.EDITED
    assert is_action_approved(approval)
    assert approval.effective_payload["title"] == "Edited title"

    audit = seeded_db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "approval.edited")
        .order_by(AuditLog.id.desc())
    )
    assert audit is not None
    assert audit.details_json is not None
    assert audit.details_json["changed_keys"] == ["email", "title"]
    # Audit details are PII-masked even when the edit contains an email.
    assert audit.details_json["edited_payload"]["email"] != "person@example.com"


def test_approval_cannot_be_decided_twice(seeded_db: Session) -> None:
    _run, approval = _make_approval(seeded_db)
    admin = _admin(seeded_db)

    approve_approval(seeded_db, approval, user=admin)
    seeded_db.commit()

    with pytest.raises(ApprovalConflict):
        reject_approval(seeded_db, approval, user=admin)
    seeded_db.rollback()


def test_gated_action_is_blocked_until_approved_and_runs_once(seeded_db: Session) -> None:
    _run, approval = _make_approval(seeded_db)
    admin = _admin(seeded_db)
    calls: list[dict] = []

    def handler(_db: Session, _approval: Approval, payload: dict) -> dict:
        calls.append(payload)
        return {"ok": True}

    with pytest.raises(ApprovalRequired):
        execute_gated_action(
            seeded_db,
            approval_id=approval.id,
            action_type=ACTION_DOCUMENT_CHANGE,
            handler=handler,
        )
    assert calls == []

    approve_approval(seeded_db, approval, user=admin)
    seeded_db.commit()

    result = execute_gated_action(
        seeded_db,
        approval_id=approval.id,
        action_type=ACTION_DOCUMENT_CHANGE,
        handler=handler,
    )
    assert result == {"ok": True}
    assert calls == [{"title": "Original title"}]

    with pytest.raises(ApprovalConflict):
        execute_gated_action(
            seeded_db,
            approval_id=approval.id,
            action_type=ACTION_DOCUMENT_CHANGE,
            handler=handler,
        )
    assert len(calls) == 1
