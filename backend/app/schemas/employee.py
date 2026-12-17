"""Department and employee response schemas."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.constants import EmploymentStatus
from app.schemas.approval import ApprovalRead
from app.schemas.workflow import WorkflowRunRead


class DepartmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    description: str | None = None


class EmployeeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_code: str
    first_name: str
    last_name: str
    full_name: str
    email: EmailStr
    phone: str | None = None
    department_id: int
    department: DepartmentRead
    designation: str
    manager_id: int | None = None
    date_of_joining: date
    status: EmploymentStatus
    address: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    created_at: datetime
    updated_at: datetime


class EmployeeListResponse(BaseModel):
    items: list[EmployeeRead]
    total: int
    page: int
    page_size: int


class EmployeeChangeRequest(BaseModel):
    """Proposed employee-record fields; applied only after HR approval."""

    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    department_id: int | None = Field(default=None, ge=1)
    designation: str | None = Field(default=None, min_length=2, max_length=120)
    manager_id: int | None = Field(default=None, ge=1)
    date_of_joining: date | None = None
    status: EmploymentStatus | None = None
    address: str | None = None
    emergency_contact_name: str | None = Field(default=None, max_length=150)
    emergency_contact_phone: str | None = Field(default=None, max_length=30)


class EmployeeChangeGateResponse(BaseModel):
    employee: EmployeeRead
    approval: ApprovalRead
    workflow: WorkflowRunRead
