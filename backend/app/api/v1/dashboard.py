"""Dashboard count cards."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.constants import ApprovalStatus, TicketStatus, WorkflowStatus
from app.db.session import get_db
from app.models.approval import Approval
from app.models.employee import Department, Employee
from app.models.ticket import Ticket
from app.models.user import User
from app.models.workflow_run import WorkflowRun
from app.schemas.dashboard import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummary, summary="Dashboard counts")
def dashboard_summary(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> DashboardSummary:
    employees = db.scalar(select(func.count()).select_from(Employee)) or 0
    departments = db.scalar(select(func.count()).select_from(Department)) or 0
    pending_approvals = (
        db.scalar(
            select(func.count())
            .select_from(Approval)
            .where(Approval.status == ApprovalStatus.PENDING)
        )
        or 0
    )
    open_tickets = (
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.status.notin_([TicketStatus.RESOLVED, TicketStatus.CLOSED]))
        )
        or 0
    )
    active_workflows = (
        db.scalar(
            select(func.count())
            .select_from(WorkflowRun)
            .where(
                WorkflowRun.status.in_(
                    [WorkflowStatus.RUNNING, WorkflowStatus.WAITING_APPROVAL]
                )
            )
        )
        or 0
    )
    return DashboardSummary(
        employees=employees,
        departments=departments,
        pending_approvals=pending_approvals,
        open_tickets=open_tickets,
        active_workflows=active_workflows,
    )
