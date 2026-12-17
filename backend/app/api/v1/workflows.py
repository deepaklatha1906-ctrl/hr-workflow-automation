"""Workflow timeline endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.approval import Approval
from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.workflow_run import WorkflowRun
from app.schemas.approval import ApprovalRead
from app.schemas.workflow import (
    WorkflowEventRead,
    WorkflowRunRead,
    WorkflowTimelineResponse,
)

router = APIRouter(prefix="/workflows", tags=["workflows"])


@router.get(
    "/{thread_id}",
    response_model=WorkflowTimelineResponse,
    summary="Workflow state, approvals and audit timeline",
)
def get_workflow_timeline(
    thread_id: str = Path(min_length=1, max_length=64),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> WorkflowTimelineResponse:
    run = db.scalar(select(WorkflowRun).where(WorkflowRun.thread_id == thread_id))
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workflow not found",
        )

    approvals = db.scalars(
        select(Approval)
        .where(Approval.workflow_run_id == run.id)
        .order_by(Approval.created_at, Approval.id)
    ).all()
    events = db.scalars(
        select(AuditLog)
        .where(AuditLog.workflow_run_id == run.id)
        .order_by(AuditLog.created_at, AuditLog.id)
    ).all()

    return WorkflowTimelineResponse(
        run=WorkflowRunRead.model_validate(run),
        approvals=[ApprovalRead.model_validate(item) for item in approvals],
        events=[WorkflowEventRead.model_validate(item) for item in events],
    )
