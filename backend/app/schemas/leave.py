"""Leave request, balance and submission schemas."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import LeaveRequestStatus
from app.schemas.agent_io import LeaveRecommendation
from app.schemas.approval import ApprovalRead
from app.schemas.workflow import WorkflowRunRead


class LeaveTypeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    annual_quota: int
    paid: bool
    requires_approval: bool
    active: bool


class LeaveBalanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    leave_type_id: int
    leave_type: LeaveTypeRead
    year: int
    entitled: float
    used: float
    remaining: float


class LeaveRequestCreate(BaseModel):
    employee_id: int = Field(ge=1)
    leave_type_id: int = Field(ge=1)
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=2000)


class LeaveRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    employee_name: str | None = None
    leave_type_id: int
    leave_type: LeaveTypeRead
    start_date: date
    end_date: date
    days: float
    reason: str
    status: LeaveRequestStatus
    approver_id: int | None = None
    approval_id: int | None = None
    created_at: datetime
    updated_at: datetime


class LeaveRequestListResponse(BaseModel):
    items: list[LeaveRequestRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


class LeaveDecisionGateRequest(BaseModel):
    """Optional note attached when opening the approval gate."""

    comment: str | None = Field(default=None, max_length=2000)


class LeaveSubmissionResponse(BaseModel):
    """Request, agent recommendation, approval and workflow in one payload."""

    request: LeaveRequestRead
    recommendation: LeaveRecommendation
    approval: ApprovalRead
    workflow: WorkflowRunRead
