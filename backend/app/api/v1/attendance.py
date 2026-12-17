"""Attendance listing and manual marking endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, require_roles
from app.approvals.policies import APPROVER_ROLES
from app.audit.service import record_audit
from app.core.constants import AttendanceStatus
from app.core.errors import ResourceNotFound, ValidationAppError
from app.db.session import get_db
from app.models.attendance import AttendanceRecord
from app.models.employee import Employee
from app.models.user import User
from app.schemas.attendance import (
    AttendanceListResponse,
    AttendanceMarkRequest,
    AttendanceRecordRead,
)

router = APIRouter(prefix="/attendance", tags=["attendance"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _attendance_read(row: AttendanceRecord) -> AttendanceRecordRead:
    data = AttendanceRecordRead.model_validate(row)
    data.employee_name = row.employee.full_name if row.employee is not None else None
    return data


@router.get("", response_model=AttendanceListResponse, summary="List attendance records")
def list_attendance(
    employee_id: int | None = Query(default=None, ge=1),
    status_filter: AttendanceStatus | None = Query(default=None, alias="status"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> AttendanceListResponse:
    filters = []
    if employee_id is not None:
        filters.append(AttendanceRecord.employee_id == employee_id)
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
        .order_by(AttendanceRecord.date.desc(), AttendanceRecord.employee_id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return AttendanceListResponse(
        items=[_attendance_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/mark",
    response_model=AttendanceRecordRead,
    summary="Create or update one attendance record",
)
def mark_attendance(
    body: AttendanceMarkRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> AttendanceRecordRead:
    if db.get(Employee, body.employee_id) is None:
        raise ResourceNotFound(f"Employee {body.employee_id} not found")
    if (
        body.check_in is not None
        and body.check_out is not None
        and body.check_out <= body.check_in
    ):
        raise ValidationAppError("check_out must be after check_in")

    record = db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.employee_id == body.employee_id,
            AttendanceRecord.date == body.date,
        )
    )
    created = record is None
    if record is None:
        record = AttendanceRecord(
            employee_id=body.employee_id,
            date=body.date,
            status=body.status,
            check_in=body.check_in,
            check_out=body.check_out,
            source="manual",
            notes=body.notes,
        )
        db.add(record)
    else:
        record.status = body.status
        record.check_in = body.check_in
        record.check_out = body.check_out
        record.source = "manual"
        record.notes = body.notes

    db.flush()
    record_audit(
        db,
        action="attendance.marked",
        actor_user_id=current_user.id,
        actor_role=current_user.role.value,
        entity_type="attendance_record",
        entity_id=record.id,
        details={
            "employee_id": body.employee_id,
            "date": body.date.isoformat(),
            "status": body.status.value,
            "created": created,
        },
        ip_address=_client_ip(request),
    )
    db.commit()
    db.refresh(record)
    if record.employee is not None:
        return _attendance_read(record)
    # Load the relationship for the response name.
    record.employee = db.get(Employee, record.employee_id)
    return _attendance_read(record)
