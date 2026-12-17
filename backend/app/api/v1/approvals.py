"""Approval inbox endpoints and human decisions."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.approvals.engine import (
    approve_approval,
    edit_and_approve,
    get_approval,
    reject_approval,
)
from app.approvals.policies import APPROVER_ROLES
from app.approvals.resume import resume_after_decision
from app.core.constants import ApprovalStatus
from app.db.session import get_db
from app.models.approval import Approval
from app.models.user import User
from app.schemas.approval import (
    ApprovalDecisionRequest,
    ApprovalEditRequest,
    ApprovalListResponse,
    ApprovalRead,
)

router = APIRouter(prefix="/approvals", tags=["approvals"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=ApprovalListResponse, summary="Approval inbox")
def list_approvals(
    status_filter: ApprovalStatus | None = Query(default=None, alias="status"),
    action_type: str | None = Query(default=None, max_length=64),
    workflow_run_id: int | None = Query(default=None, ge=1),
    entity_type: str | None = Query(default=None, max_length=64),
    entity_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> ApprovalListResponse:
    filters = []
    if status_filter is not None:
        filters.append(Approval.status == status_filter)
    if action_type:
        filters.append(Approval.action_type == action_type)
    if workflow_run_id is not None:
        filters.append(Approval.workflow_run_id == workflow_run_id)
    if entity_type:
        filters.append(Approval.entity_type == entity_type)
    if entity_id is not None:
        filters.append(Approval.entity_id == entity_id)

    total = db.scalar(select(func.count()).select_from(Approval).where(*filters)) or 0
    rows = db.scalars(
        select(Approval)
        .where(*filters)
        .order_by(Approval.created_at.desc(), Approval.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ApprovalListResponse(
        items=[ApprovalRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{approval_id}", response_model=ApprovalRead, summary="Approval detail")
def read_approval(
    approval_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> ApprovalRead:
    return ApprovalRead.model_validate(get_approval(db, approval_id))


@router.post(
    "/{approval_id}/approve",
    response_model=ApprovalRead,
    summary="Approve and resume the workflow",
)
def approve(
    approval_id: int,
    request: Request,
    body: ApprovalDecisionRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> ApprovalRead:
    approval = get_approval(db, approval_id)
    approve_approval(
        db,
        approval,
        user=current_user,
        comment=body.comment if body else None,
        ip_address=_client_ip(request),
    )
    db.commit()
    resume_after_decision(db, approval)
    db.refresh(approval)
    return ApprovalRead.model_validate(approval)


@router.post(
    "/{approval_id}/reject",
    response_model=ApprovalRead,
    summary="Reject and resume the workflow with no side effect",
)
def reject(
    approval_id: int,
    request: Request,
    body: ApprovalDecisionRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> ApprovalRead:
    approval = get_approval(db, approval_id)
    reject_approval(
        db,
        approval,
        user=current_user,
        comment=body.comment if body else None,
        ip_address=_client_ip(request),
    )
    db.commit()
    resume_after_decision(db, approval)
    db.refresh(approval)
    return ApprovalRead.model_validate(approval)


@router.post(
    "/{approval_id}/edit-approve",
    response_model=ApprovalRead,
    summary="Apply an HR edit and resume the workflow",
)
def edit_approve(
    approval_id: int,
    body: ApprovalEditRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> ApprovalRead:
    approval = get_approval(db, approval_id)
    edit_and_approve(
        db,
        approval,
        payload=body.payload,
        user=current_user,
        comment=body.comment,
        ip_address=_client_ip(request),
    )
    db.commit()
    resume_after_decision(db, approval)
    db.refresh(approval)
    return ApprovalRead.model_validate(approval)
