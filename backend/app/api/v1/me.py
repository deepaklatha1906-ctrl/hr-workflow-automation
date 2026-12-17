"""Employee self-service: my dashboard, my leave and my attendance.

Every endpoint is scoped to the employee linked to the signed-in account;
an employee can never read or act on another employee's records.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_roles
from app.core.constants import (
    AttendanceStatus,
    LeaveRequestStatus,
    TicketCategory,
    TicketSeverity,
    TicketStatus,
    UserRole,
)
from app.db.session import get_db
from app.models.attendance import AttendanceRecord
from app.models.employee import Department, Employee
from app.models.leave import LeaveBalance, LeaveRequest
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.approval import ApprovalRead
from app.schemas.attendance import AttendanceListResponse, AttendanceRecordRead
from app.schemas.leave import (
    LeaveBalanceRead,
    LeaveRequestListResponse,
    LeaveRequestRead,
    LeaveSubmissionResponse,
)
from app.schemas.me import (
    AttendanceSummary,
    MeDashboard,
    MeProfile,
    MyLeaveCreate,
    MyTicketCreate,
)
from app.schemas.ticket import (
    TicketFeedbackCreate,
    TicketListResponse,
    TicketRead,
)
from app.schemas.workflow import WorkflowRunRead
from app.services.leave import submit_leave_request
from app.services.tickets import (
    create_ticket,
    list_tickets,
    record_ticket_feedback,
)

router = APIRouter(prefix="/me", tags=["me"])

EMPLOYEE_ONLY = require_roles(UserRole.EMPLOYEE)
ATTENDANCE_WINDOW_DAYS = 30
RECENT_ATTENDANCE_LIMIT = 15
RECENT_LEAVE_LIMIT = 20
# A ticket counts as open until it is resolved or closed.
OPEN_TICKET_STATUSES = (
    TicketStatus.OPEN,
    TicketStatus.IN_PROGRESS,
    TicketStatus.WAITING_APPROVAL,
    TicketStatus.ESCALATED,
)


def _employee_id_of(current_user: User) -> int:
    """The employee row behind this login (never supplied by the client)."""
    if current_user.employee_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not linked to an employee record",
        )
    return current_user.employee_id


def _profile(db: Session, current_user: User) -> MeProfile:
    employee = db.get(Employee, _employee_id_of(current_user))
    if employee is None:  # pragma: no cover - guarded by the FK
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee record not found",
        )
    department = (
        db.get(Department, employee.department_id)
        if employee.department_id is not None
        else None
    )
    return MeProfile(
        user_id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        employee_id=employee.id,
        employee_code=employee.employee_code,
        department=department.name if department is not None else None,
        designation=employee.designation,
    )


def _request_read(row: LeaveRequest) -> LeaveRequestRead:
    data = LeaveRequestRead.model_validate(row)
    data.employee_name = row.employee.full_name if row.employee is not None else None
    return data


def _attendance_read(row: AttendanceRecord) -> AttendanceRecordRead:
    data = AttendanceRecordRead.model_validate(row)
    data.employee_name = row.employee.full_name if row.employee is not None else None
    return data


def _ticket_read(row: Ticket) -> TicketRead:
    data = TicketRead.model_validate(row)
    data.employee_name = row.employee.full_name if row.employee is not None else None
    if row.assigned_to is not None:
        data.assigned_to_name = row.assigned_to.full_name
    return data


def _my_requests_query(employee_id: int):
    return (
        select(LeaveRequest)
        .where(LeaveRequest.employee_id == employee_id)
        .options(
            selectinload(LeaveRequest.leave_type),
            selectinload(LeaveRequest.employee),
        )
        .order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc())
    )


def _attendance_summary(rows: list[AttendanceRecord]) -> AttendanceSummary:
    counts = Counter(row.status for row in rows)
    return AttendanceSummary(
        present=counts.get(AttendanceStatus.PRESENT, 0),
        absent=counts.get(AttendanceStatus.ABSENT, 0),
        late=counts.get(AttendanceStatus.LATE, 0),
        half_day=counts.get(AttendanceStatus.HALF_DAY, 0),
        on_leave=counts.get(AttendanceStatus.ON_LEAVE, 0),
        holiday=counts.get(AttendanceStatus.HOLIDAY, 0),
        remote=counts.get(AttendanceStatus.REMOTE, 0),
        total=len(rows),
    )


@router.get(
    "/dashboard",
    response_model=MeDashboard,
    summary="My dashboard: profile, balances, leave and attendance",
)
def my_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(EMPLOYEE_ONLY),
) -> MeDashboard:
    employee_id = _employee_id_of(current_user)
    year = date.today().year
    window_start = date.today() - timedelta(days=ATTENDANCE_WINDOW_DAYS)

    balances = db.scalars(
        select(LeaveBalance)
        .where(LeaveBalance.employee_id == employee_id, LeaveBalance.year == year)
        .options(selectinload(LeaveBalance.leave_type))
        .order_by(LeaveBalance.leave_type_id)
    ).all()

    requests = db.scalars(
        _my_requests_query(employee_id).limit(RECENT_LEAVE_LIMIT)
    ).all()
    pending = sum(1 for row in requests if row.status == LeaveRequestStatus.PENDING)

    attendance_rows = db.scalars(
        select(AttendanceRecord)
        .where(
            AttendanceRecord.employee_id == employee_id,
            AttendanceRecord.date >= window_start,
        )
        .options(selectinload(AttendanceRecord.employee))
        .order_by(AttendanceRecord.date.desc())
    ).all()

    tickets_total = (
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.employee_id == employee_id)
        )
        or 0
    )
    tickets_open = (
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(
                Ticket.employee_id == employee_id,
                Ticket.status.in_(OPEN_TICKET_STATUSES),
            )
        )
        or 0
    )

    return MeDashboard(
        profile=_profile(db, current_user),
        balances=[LeaveBalanceRead.model_validate(row) for row in balances],
        leave_requests=[_request_read(row) for row in requests],
        pending_leave_requests=pending,
        attendance_summary=_attendance_summary(attendance_rows),
        recent_attendance=[
            _attendance_read(row) for row in attendance_rows[:RECENT_ATTENDANCE_LIMIT]
        ],
        tickets_total=tickets_total,
        tickets_open=tickets_open,
    )


@router.get(
    "/leave/requests",
    response_model=LeaveRequestListResponse,
    summary="List my leave requests",
)
def list_my_leave_requests(
    status_filter: LeaveRequestStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(EMPLOYEE_ONLY),
) -> LeaveRequestListResponse:
    employee_id = _employee_id_of(current_user)
    filters = [LeaveRequest.employee_id == employee_id]
    if status_filter is not None:
        filters.append(LeaveRequest.status == status_filter)

    total = (
        db.scalar(select(func.count()).select_from(LeaveRequest).where(*filters)) or 0
    )
    query = _my_requests_query(employee_id)
    if status_filter is not None:
        query = query.where(LeaveRequest.status == status_filter)
    rows = db.scalars(
        query.offset((page - 1) * page_size).limit(page_size)
    ).all()
    return LeaveRequestListResponse(
        items=[_request_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/leave/balances",
    response_model=list[LeaveBalanceRead],
    summary="My leave balances",
)
def list_my_leave_balances(
    year: int | None = Query(default=None, ge=2000, le=2100),
    db: Session = Depends(get_db),
    current_user: User = Depends(EMPLOYEE_ONLY),
) -> list[LeaveBalanceRead]:
    employee_id = _employee_id_of(current_user)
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


@router.post(
    "/leave/requests",
    response_model=LeaveSubmissionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply for leave (opens the HR approval gate)",
)
def apply_for_leave(
    body: MyLeaveCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(EMPLOYEE_ONLY),
) -> LeaveSubmissionResponse:
    submission = submit_leave_request(
        db,
        employee_id=_employee_id_of(current_user),
        leave_type_id=body.leave_type_id,
        start_date=body.start_date,
        end_date=body.end_date,
        reason=body.reason,
        requested_by_user_id=current_user.id,
    )
    return LeaveSubmissionResponse(
        request=_request_read(submission.request),
        recommendation=submission.recommendation,
        approval=ApprovalRead.model_validate(submission.approval),
        workflow=WorkflowRunRead.model_validate(submission.run),
    )


@router.get(
    "/attendance",
    response_model=AttendanceListResponse,
    summary="List my attendance records",
)
def list_my_attendance(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    status_filter: AttendanceStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(EMPLOYEE_ONLY),
) -> AttendanceListResponse:
    employee_id = _employee_id_of(current_user)
    filters = [AttendanceRecord.employee_id == employee_id]
    if status_filter is not None:
        filters.append(AttendanceRecord.status == status_filter)
    if date_from is not None:
        filters.append(AttendanceRecord.date >= date_from)
    if date_to is not None:
        filters.append(AttendanceRecord.date <= date_to)

    total = (
        db.scalar(select(func.count()).select_from(AttendanceRecord).where(*filters))
        or 0
    )
    rows = db.scalars(
        select(AttendanceRecord)
        .where(*filters)
        .options(selectinload(AttendanceRecord.employee))
        .order_by(AttendanceRecord.date.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AttendanceListResponse(
        items=[_attendance_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/tickets",
    response_model=TicketListResponse,
    summary="List my complaints",
)
def list_my_tickets(
    category: TicketCategory | None = Query(default=None),
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(EMPLOYEE_ONLY),
) -> TicketListResponse:
    return list_tickets(
        db,
        employee_id=_employee_id_of(current_user),
        category=category,
        status=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/tickets",
    response_model=TicketRead,
    status_code=status.HTTP_201_CREATED,
    summary="Raise a complaint",
)
def raise_my_ticket(
    body: MyTicketCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(EMPLOYEE_ONLY),
) -> TicketRead:
    ticket = create_ticket(
        db,
        employee_id=_employee_id_of(current_user),
        category=body.category,
        subject=body.subject,
        description=body.description,
        severity=TicketSeverity.MEDIUM,
        requested_by_user_id=current_user.id,
    )
    return _ticket_read(ticket)


@router.post(
    "/tickets/{ticket_id}/feedback",
    response_model=TicketRead,
    summary="Approve or dispute the status of my complaint",
)
def give_ticket_feedback(
    ticket_id: int,
    body: TicketFeedbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(EMPLOYEE_ONLY),
) -> TicketRead:
    ticket = record_ticket_feedback(
        db,
        ticket_id=ticket_id,
        employee_id=_employee_id_of(current_user),
        decision=body.decision,
        comment=body.comment,
        actor_user_id=current_user.id,
    )
    return _ticket_read(ticket)
