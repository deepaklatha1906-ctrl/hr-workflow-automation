"""Employee self-service schemas: my profile, dashboard and leave."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from app.core.constants import TicketCategory
from app.schemas.attendance import AttendanceRecordRead
from app.schemas.leave import LeaveBalanceRead, LeaveRequestRead


class MeProfile(BaseModel):
    """The signed-in employee's own identity."""

    user_id: int
    email: str
    full_name: str
    employee_id: int
    employee_code: str
    department: str | None = None
    designation: str | None = None


class AttendanceSummary(BaseModel):
    """Counts by status for the employee's recent attendance window."""

    present: int = 0
    absent: int = 0
    late: int = 0
    half_day: int = 0
    on_leave: int = 0
    holiday: int = 0
    remote: int = 0
    total: int = 0


class MeDashboard(BaseModel):
    """Everything the employee dashboard needs in one payload."""

    profile: MeProfile
    balances: list[LeaveBalanceRead]
    leave_requests: list[LeaveRequestRead]
    pending_leave_requests: int
    attendance_summary: AttendanceSummary
    recent_attendance: list[AttendanceRecordRead]
    tickets_total: int = 0
    tickets_open: int = 0


class MyLeaveCreate(BaseModel):
    """Apply for leave as yourself; the employee is taken from the login."""

    leave_type_id: int = Field(ge=1)
    start_date: date
    end_date: date
    reason: str = Field(min_length=3, max_length=2000)


class MyTicketCreate(BaseModel):
    """Raise a complaint as yourself; the employee is taken from the login."""

    category: TicketCategory = TicketCategory.GRIEVANCE
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
