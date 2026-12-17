"""Read-only audit trail endpoint (HR admin only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.approvals.policies import AUDIT_READ_ROLES
from app.db.session import get_db
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.audit import AuditListResponse, AuditLogRead

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=AuditListResponse, summary="Filtered audit trail")
def list_audit_log(
    action: str | None = Query(default=None, max_length=100),
    entity_type: str | None = Query(default=None, max_length=64),
    entity_id: int | None = Query(default=None, ge=1),
    workflow_run_id: int | None = Query(default=None, ge=1),
    actor_user_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(*AUDIT_READ_ROLES)),
) -> AuditListResponse:
    filters = []
    if action:
        filters.append(AuditLog.action == action)
    if entity_type:
        filters.append(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        filters.append(AuditLog.entity_id == entity_id)
    if workflow_run_id is not None:
        filters.append(AuditLog.workflow_run_id == workflow_run_id)
    if actor_user_id is not None:
        filters.append(AuditLog.actor_user_id == actor_user_id)

    total = db.scalar(select(func.count()).select_from(AuditLog).where(*filters)) or 0
    rows = db.scalars(
        select(AuditLog)
        .where(*filters)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AuditListResponse(
        items=[AuditLogRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
