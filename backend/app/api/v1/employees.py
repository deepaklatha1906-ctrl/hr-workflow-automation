"""Employee directory endpoints and the gated employee-record change.

Reading the directory is open to both HR roles. Editing a record always opens an
``employee.record.change`` approval; the endpoint never writes the record
directly.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, require_roles
from app.agents.hr_ops import HROpsAgent
from app.approvals.policies import APPROVER_ROLES
from app.core.constants import EmploymentStatus
from app.db.session import get_db
from app.models.employee import Employee
from app.models.user import User
from app.schemas.approval import ApprovalRead
from app.schemas.employee import (
    EmployeeChangeGateResponse,
    EmployeeChangeRequest,
    EmployeeListResponse,
    EmployeeRead,
)
from app.schemas.workflow import WorkflowRunRead

router = APIRouter(prefix="/employees", tags=["employees"])


@router.get("", response_model=EmployeeListResponse, summary="List employees")
def list_employees(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=100),
    department_id: int | None = Query(default=None, ge=1),
    status_filter: EmploymentStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> EmployeeListResponse:
    filters = []
    if search:
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Employee.first_name.ilike(term),
                Employee.last_name.ilike(term),
                Employee.email.ilike(term),
                Employee.employee_code.ilike(term),
            )
        )
    if department_id is not None:
        filters.append(Employee.department_id == department_id)
    if status_filter is not None:
        filters.append(Employee.status == status_filter)

    total = db.scalar(select(func.count()).select_from(Employee).where(*filters)) or 0
    statement = (
        select(Employee)
        .options(joinedload(Employee.department))
        .where(*filters)
        .order_by(Employee.employee_code)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    employees = db.scalars(statement).unique().all()
    return EmployeeListResponse(
        items=[EmployeeRead.model_validate(employee) for employee in employees],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{employee_id}", response_model=EmployeeRead, summary="Get one employee")
def get_employee(
    employee_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> EmployeeRead:
    employee = db.scalar(
        select(Employee)
        .options(joinedload(Employee.department))
        .where(Employee.id == employee_id)
    )
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )
    return EmployeeRead.model_validate(employee)


@router.post(
    "/{employee_id}/change",
    response_model=EmployeeChangeGateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Propose an employee-record change and open the approval gate",
    description=HROpsAgent.gate_policy("employee.record.change"),
)
def change_employee(
    employee_id: int,
    body: EmployeeChangeRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> EmployeeChangeGateResponse:
    changes = body.model_dump(exclude_unset=True)
    gate = HROpsAgent(db).propose_employee_change(
        employee_id=employee_id,
        changes=changes,
        requested_by_user_id=current_user.id,
    )
    employee = db.scalar(
        select(Employee)
        .options(joinedload(Employee.department))
        .where(Employee.id == gate.employee.id)
    )
    if employee is None:  # pragma: no cover - the gate already proved it exists
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Employee not found",
        )
    return EmployeeChangeGateResponse(
        employee=EmployeeRead.model_validate(employee),
        approval=ApprovalRead.model_validate(gate.approval),
        workflow=WorkflowRunRead.model_validate(gate.workflow),
    )
