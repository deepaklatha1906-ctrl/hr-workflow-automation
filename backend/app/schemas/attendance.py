"""Attendance record read and mark schemas."""

from __future__ import annotations

from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import AttendanceStatus


class AttendanceRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    employee_name: str | None = None
    date: date
    check_in: time | None = None
    check_out: time | None = None
    status: AttendanceStatus
    source: str
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class AttendanceListResponse(BaseModel):
    items: list[AttendanceRecordRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


class AttendanceMarkRequest(BaseModel):
    employee_id: int = Field(ge=1)
    date: date
    status: AttendanceStatus = AttendanceStatus.PRESENT
    check_in: time | None = None
    check_out: time | None = None
    notes: str | None = Field(default=None, max_length=500)
