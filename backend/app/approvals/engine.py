"""Approval state machine and gated side-effect enforcement.

State transitions (the only legal ones):

    pending --approve--> approved
    pending --reject---> rejected
    pending --edit-----> edited   (approved with an HR-edited payload)

``approved`` and ``edited`` both authorise the gated action; ``edited`` applies
``edited_payload_json`` instead of the original proposal. A second decision on
an already-decided approval is rejected with HTTP 409.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.policies import APPROVED_STATUSES
from app.core.constants import ApprovalStatus
from app.core.errors import ApprovalConflict, ApprovalNotFound, ApprovalRequired, ValidationAppError
from app.core.json import to_jsonable
from app.models.approval import Approval
from app.models.audit_log import AuditLog
from app.models.user import User

ActionHandler = Callable[[Session, Approval, dict[str, Any]], dict[str, Any]]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_approval(db: Session, approval_id: int) -> Approval:
    approval = db.get(Approval, approval_id)
    if approval is None:
        raise ApprovalNotFound(f"Approval {approval_id} not found")
    return approval


def _role_of(db: Session, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return user.role.value if user is not None else None


def _assert_pending(approval: Approval) -> None:
    if approval.status != ApprovalStatus.PENDING:
        raise ApprovalConflict(
            f"Approval {approval.id} is already {approval.status.value}; "
            "only pending approvals can be decided"
        )


def _audit_decision(
    db: Session,
    approval: Approval,
    *,
    action: str,
    user: User,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    from app.audit.service import record_audit

    record_audit(
        db,
        action=action,
        actor_user_id=user.id,
        actor_role=user.role.value,
        entity_type="approval",
        entity_id=approval.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "approval_id": approval.id,
            "action_type": approval.action_type,
            "entity_type": approval.entity_type,
            "entity_id": approval.entity_id,
            **(details or {}),
        },
        ip_address=ip_address,
    )


def approve_approval(
    db: Session,
    approval: Approval,
    *,
    user: User,
    comment: str | None = None,
    ip_address: str | None = None,
) -> Approval:
    """Move ``pending`` to ``approved`` and append an audit event."""
    _assert_pending(approval)
    approval.status = ApprovalStatus.APPROVED
    approval.decided_by = user.id
    approval.decided_at = utcnow()
    approval.comment = comment
    db.flush()
    _audit_decision(
        db,
        approval,
        action="approval.approved",
        user=user,
        details={"comment": comment},
        ip_address=ip_address,
    )
    db.flush()
    return approval


def reject_approval(
    db: Session,
    approval: Approval,
    *,
    user: User,
    comment: str | None = None,
    ip_address: str | None = None,
) -> Approval:
    """Move ``pending`` to ``rejected``. No gated side effect may follow."""
    _assert_pending(approval)
    approval.status = ApprovalStatus.REJECTED
    approval.decided_by = user.id
    approval.decided_at = utcnow()
    approval.comment = comment
    db.flush()
    _audit_decision(
        db,
        approval,
        action="approval.rejected",
        user=user,
        details={"comment": comment},
        ip_address=ip_address,
    )
    db.flush()
    return approval


def edit_and_approve(
    db: Session,
    approval: Approval,
    *,
    payload: dict[str, Any],
    user: User,
    comment: str | None = None,
    ip_address: str | None = None,
) -> Approval:
    """Store an HR edit, mark the approval ``edited``, and authorise the edit."""
    _assert_pending(approval)
    if not isinstance(payload, dict) or not payload:
        raise ValidationAppError("Edited payload must be a non-empty JSON object")

    edited_payload = to_jsonable(payload)
    original = approval.payload_json or {}
    changed_keys = sorted(
        key
        for key in set(original) | set(edited_payload)
        if original.get(key) != edited_payload.get(key)
    )

    approval.edited_payload_json = edited_payload
    approval.status = ApprovalStatus.EDITED
    approval.decided_by = user.id
    approval.decided_at = utcnow()
    approval.comment = comment
    db.flush()
    _audit_decision(
        db,
        approval,
        action="approval.edited",
        user=user,
        details={
            "comment": comment,
            "changed_keys": changed_keys,
            "original_payload": original,
            "edited_payload": edited_payload,
        },
        ip_address=ip_address,
    )
    db.flush()
    return approval


def is_action_approved(approval: Approval) -> bool:
    return approval.status in APPROVED_STATUSES


def require_approved_action(
    db: Session,
    approval_id: int,
    action_type: str | None = None,
) -> Approval:
    """Return an approval only when its side effect is authorised.

    Raises ``ApprovalRequired`` (HTTP 409) for pending or rejected approvals so
    a gated action can never execute early.
    """
    approval = get_approval(db, approval_id)
    if action_type is not None and approval.action_type != action_type:
        raise ApprovalConflict(
            f"Approval {approval.id} is for {approval.action_type}, not {action_type}"
        )
    if approval.status == ApprovalStatus.PENDING:
        raise ApprovalRequired(
            f"Approval {approval.id} is still pending; the action cannot execute"
        )
    if approval.status == ApprovalStatus.REJECTED:
        raise ApprovalRequired(
            f"Approval {approval.id} was rejected; the action cannot execute"
        )
    if approval.status not in APPROVED_STATUSES:
        raise ApprovalConflict(f"Approval {approval.id} has an invalid state")
    return approval


def _already_applied(db: Session, approval: Approval) -> bool:
    rows = db.execute(
        select(AuditLog.id, AuditLog.details_json).where(
            AuditLog.action == "approval.applied",
            AuditLog.workflow_run_id == approval.workflow_run_id,
        )
    ).all()
    for _row_id, details in rows:
        if isinstance(details, dict) and details.get("approval_id") == approval.id:
            return True
    return False


def execute_gated_action(
    db: Session,
    *,
    approval_id: int,
    action_type: str | None = None,
    handler: ActionHandler | None = None,
    ip_address: str | None = None,
) -> dict[str, Any]:
    """Execute an approved side effect exactly once.

    The guard runs before the handler. If the approval is pending or rejected,
    the handler is never called. A successful execution is recorded in the
    append-only audit log, which also acts as the idempotency marker.
    """
    from app.audit.service import record_audit

    approval = require_approved_action(db, approval_id, action_type)
    if _already_applied(db, approval):
        raise ApprovalConflict(
            f"Approval {approval.id} has already been applied; refusing a duplicate side effect"
        )

    if handler is None:
        from app.orchestrator.handlers import resolve_action_handler

        handler = resolve_action_handler(approval.action_type)

    payload = approval.effective_payload
    try:
        result = handler(db, approval, payload)
    except Exception as exc:  # noqa: BLE001 - audit then re-raise for the caller
        record_audit(
            db,
            action="approval.apply_failed",
            actor_user_id=approval.decided_by,
            actor_role=_role_of(db, approval.decided_by),
            entity_type="approval",
            entity_id=approval.id,
            workflow_run_id=approval.workflow_run_id,
            details={
                "approval_id": approval.id,
                "action_type": approval.action_type,
                "error_type": type(exc).__name__,
            },
            ip_address=ip_address,
        )
        db.flush()
        raise

    if not isinstance(result, dict):
        result = {"result": result}
    result = to_jsonable(result)

    record_audit(
        db,
        action="approval.applied",
        actor_user_id=approval.decided_by,
        actor_role=_role_of(db, approval.decided_by),
        entity_type="approval",
        entity_id=approval.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "approval_id": approval.id,
            "action_type": approval.action_type,
            "entity_type": approval.entity_type,
            "entity_id": approval.entity_id,
            "payload": payload,
            "result": result,
        },
        ip_address=ip_address,
    )
    db.flush()
    return result
