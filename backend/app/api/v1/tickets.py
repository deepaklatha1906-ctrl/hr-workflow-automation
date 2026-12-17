"""Ticket and grievance endpoints for Employee Relations (P4)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, require_roles
from app.approvals.policies import APPROVER_ROLES
from app.core.constants import TicketCategory, TicketSeverity, TicketStatus, UserRole
from app.core.errors import ResourceNotFound, ValidationAppError
from app.db.session import get_db
from app.models.employee import Employee
from app.models.ticket import Ticket
from app.models.user import User
from app.schemas.ticket import (
    TicketClassifyRequest,
    TicketClassifyResponse,
    TicketCreate,
    TicketEscalateRequest,
    TicketEscalateResponse,
    TicketListResponse,
    TicketRead,
    TicketStatusUpdate,
)
from app.services.tickets import (
    create_ticket,
    escalate_ticket,
    get_ticket,
    list_tickets,
    triage_ticket,
    update_ticket_status,
)

router = APIRouter(prefix="/tickets", tags=["tickets"])


def _ticket_read(row: Ticket) -> TicketRead:
    data = TicketRead.model_validate(row)
    data.employee_name = row.employee.full_name if row.employee is not None else None
    if row.assigned_to is not None:
        data.assigned_to_name = row.assigned_to.full_name
    return data


def _employee_scope(current_user: User) -> int:
    """Employees may only touch their own tickets, never another employee's."""
    if current_user.employee_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is not linked to an employee record",
        )
    return current_user.employee_id


@router.get(
    "",
    response_model=TicketListResponse,
    summary="List tickets",
)
def list_tickets_endpoint(
    employee_id: int | None = Query(default=None, ge=1),
    category: TicketCategory | None = Query(default=None),
    severity: TicketSeverity | None = Query(default=None),
    status_filter: TicketStatus | None = Query(default=None, alias="status"),
    assigned_to_user_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TicketListResponse:
    if current_user.role == UserRole.EMPLOYEE:
        employee_id = _employee_scope(current_user)
    return list_tickets(
        db,
        employee_id=employee_id,
        category=category,
        severity=severity,
        status=status_filter,
        assigned_to_user_id=assigned_to_user_id,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=TicketRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a ticket (grievance, helpdesk, or request)",
)
def create_ticket_endpoint(
    body: TicketCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TicketRead:
    employee_id = body.employee_id
    if current_user.role == UserRole.EMPLOYEE:
        employee_id = _employee_scope(current_user)
    ticket = create_ticket(
        db,
        employee_id=employee_id,
        category=body.category,
        subject=body.subject,
        description=body.description,
        severity=body.severity,
        requested_by_user_id=current_user.id,
    )
    return _ticket_read(ticket)


@router.get(
    "/{ticket_id}",
    response_model=TicketRead,
    summary="Get ticket detail",
)
def read_ticket(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TicketRead:
    ticket = get_ticket(db, ticket_id)
    if (
        current_user.role == UserRole.EMPLOYEE
        and ticket.employee_id != _employee_scope(current_user)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view your own tickets",
        )
    return _ticket_read(ticket)


@router.patch(
    "/{ticket_id}/status",
    response_model=TicketRead,
    summary="Correct a ticket's status",
)
def update_ticket_status_endpoint(
    ticket_id: int,
    body: TicketStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> TicketRead:
    ticket = update_ticket_status(
        db,
        ticket_id=ticket_id,
        status=body.status,
        actor_user_id=current_user.id,
    )
    return _ticket_read(ticket)


@router.post(
    "/{ticket_id}/classify",
    response_model=TicketClassifyResponse,
    summary="Classify a grievance ticket (category + severity) and auto-act",
)
def classify_ticket(
    ticket_id: int,
    request: Request,
    body: TicketClassifyRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> TicketClassifyResponse:
    # Allow HR to override classification if provided
    override = {}
    if body and body.category is not None:
        override["category"] = body.category
    if body and body.severity is not None:
        override["severity"] = body.severity

    result = triage_ticket(db, ticket_id, requested_by_user_id=current_user.id, override=override)
    return TicketClassifyResponse(
        ticket=_ticket_read(result.ticket),
        classification=result.classification,
    )


@router.post(
    "/{ticket_id}/escalate",
    response_model=TicketEscalateResponse,
    summary="Open the HIGH-severity escalation approval gate",
)
def escalate_ticket_endpoint(
    ticket_id: int,
    request: Request,
    body: TicketEscalateRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> TicketEscalateResponse:
    result = escalate_ticket(db, ticket_id, requested_by_user_id=current_user.id)
    return TicketEscalateResponse(
        ticket=_ticket_read(result.ticket),
        approval=result.approval,
        workflow=result.workflow_run,
    )