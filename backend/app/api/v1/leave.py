"""Leave request, balance and decision-gate endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, require_roles
from app.approvals.policies import APPROVER_ROLES
from app.core.constants import LeaveRequestStatus
from app.core.errors import ResourceNotFound
from app.db.session import get_db
from app.models.employee import Employee
from app.models.leave import LeaveBalance, LeaveRequest
from app.models.user import User
from app.schemas.approval import ApprovalRead
from app.schemas.leave import (
    LeaveBalanceRead,
    LeaveDecisionGateRequest,
    LeaveRequestCreate,
    LeaveRequestListResponse,
    LeaveRequestRead,
    LeaveSubmissionResponse,
)
from app.schemas.workflow import WorkflowRunRead
from app.services.leave import (
    LeaveSubmission,
    get_leave_request,
    open_leave_decision_gate,
    submit_leave_request,
)

router = APIRouter(prefix="/leave", tags=["leave"])


def _request_read(row: LeaveRequest) -> LeaveRequestRead:
    data = LeaveRequestRead.model_validate(row)
    data.employee_name = row.employee.full_name if row.employee is not None else None
    return data


def _submission_response(submission: LeaveSubmission) -> LeaveSubmissionResponse:
    return LeaveSubmissionResponse(
        request=_request_read(submission.request),
        recommendation=submission.recommendation,
        approval=ApprovalRead.model_validate(submission.approval),
        workflow=WorkflowRunRead.model_validate(submission.run),
    )


@router.get(
    "/requests",
    response_model=LeaveRequestListResponse,
    summary="List leave requests",
)
def list_leave_requests(
    employee_id: int | None = Query(default=None, ge=1),
    leave_type_id: int | None = Query(default=None, ge=1),
    status_filter: LeaveRequestStatus | None = Query(default=None, alias="status"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> LeaveRequestListResponse:
    filters = []
    if employee_id is not None:
        filters.append(LeaveRequest.employee_id == employee_id)
    if leave_type_id is not None:
        filters.append(LeaveRequest.leave_type_id == leave_type_id)
    if status_filter is not None:
        filters.append(LeaveRequest.status == status_filter)
    if date_from is not None:
        filters.append(LeaveRequest.end_date >= date_from)
    if date_to is not None:
        filters.append(LeaveRequest.start_date <= date_to)

    total = (
        db.scalar(select(func.count()).select_from(LeaveRequest).where(*filters)) or 0
    )
    rows = db.scalars(
        select(LeaveRequest)
        .where(*filters)
        .options(
            selectinload(LeaveRequest.employee),
            selectinload(LeaveRequest.leave_type),
        )
        .order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return LeaveRequestListResponse(
        items=[_request_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/requests/{leave_request_id}",
    response_model=LeaveRequestRead,
    summary="Leave request detail",
)
def read_leave_request(
    leave_request_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> LeaveRequestRead:
    return _request_read(get_leave_request(db, leave_request_id))


@router.post(
    "/requests",
    response_model=LeaveSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit leave and open the approval gate",
)
def submit_leave(
    body: LeaveRequestCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> LeaveSubmissionResponse:
    submission = submit_leave_request(
        db,
        employee_id=body.employee_id,
        leave_type_id=body.leave_type_id,
        start_date=body.start_date,
        end_date=body.end_date,
        reason=body.reason,
        requested_by_user_id=current_user.id,
    )
    return _submission_response(submission)


@router.post(
    "/requests/{leave_request_id}/decide",
    response_model=LeaveSubmissionResponse,
    summary="Open (or reuse) the human approval gate for a pending request",
)
def open_decision_gate(
    leave_request_id: int,
    request: Request,
    body: LeaveDecisionGateRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> LeaveSubmissionResponse:
    submission = open_leave_decision_gate(
        db,
        leave_request_id=leave_request_id,
        requested_by_user_id=current_user.id,
    )
    return _submission_response(submission)


@router.get(
    "/balances/{employee_id}",
    response_model=list[LeaveBalanceRead],
    summary="Leave balances for an employee",
)
def list_leave_balances(
    employee_id: int,
    year: int | None = Query(default=None, ge=2000, le=2100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> list[LeaveBalanceRead]:
    if db.get(Employee, employee_id) is None:
        raise ResourceNotFound(f"Employee {employee_id} not found")
    target_year = year or date.today().year
    rows = db.scalars(
        select(LeaveBalance)
        .where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.year == target_year,
        )
        .options(selectinload(LeaveBalance.leave_type))
        .order_by(LeaveBalance.leave_type_id)
    ).all()
    return [LeaveBalanceRead.model_validate(row) for row in rows]
