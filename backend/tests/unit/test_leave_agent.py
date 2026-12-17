"""Unit tests for the Attendance & Leave agent's deterministic validation."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.attendance_leave import LeaveAgent
from app.core.constants import LeaveRequestStatus
from app.models.employee import Employee
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType
from tests.conftest import ADMIN_EMAIL


def _admin_employee(db: Session) -> Employee:
    employee = db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
    assert employee is not None
    return employee


def _leave_type(db: Session, *, code: str = "CL", quota: int = 12, paid: bool = True) -> LeaveType:
    leave_type = LeaveType(
        name=f"Test {code}",
        code=code,
        annual_quota=quota,
        paid=paid,
    )
    db.add(leave_type)
    db.flush()
    return leave_type


def _balance(
    db: Session, employee: Employee, leave_type: LeaveType, remaining: int
) -> LeaveBalance:
    balance = LeaveBalance(
        employee_id=employee.id,
        leave_type_id=leave_type.id,
        year=2026,
        entitled=Decimal(12),
        used=Decimal(12 - remaining),
        remaining=Decimal(remaining),
    )
    db.add(balance)
    db.commit()
    return balance


def _request(
    db: Session,
    employee: Employee,
    leave_type: LeaveType,
    *,
    start: date = date(2026, 6, 1),
    end: date = date(2026, 6, 3),
    status: LeaveRequestStatus = LeaveRequestStatus.PENDING,
) -> LeaveRequest:
    request = LeaveRequest(
        employee_id=employee.id,
        leave_type_id=leave_type.id,
        start_date=start,
        end_date=end,
        days=Decimal((end - start).days + 1),
        reason="Unit test request",
        status=status,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


def test_sufficient_balance_recommends_approval(seeded_db: Session) -> None:
    employee = _admin_employee(seeded_db)
    leave_type = _leave_type(seeded_db)
    _balance(seeded_db, employee, leave_type, remaining=10)
    request = _request(seeded_db, employee, leave_type)

    recommendation = LeaveAgent(seeded_db).evaluate(request)

    assert recommendation.recommended_status == "approved"
    assert recommendation.balance_before == 10
    assert recommendation.balance_after == 7
    assert recommendation.rationale_source == "rules"
    assert all(check.passed for check in recommendation.checks)
    assert recommendation.requires_approval is True


def test_insufficient_balance_recommends_rejection(seeded_db: Session) -> None:
    employee = _admin_employee(seeded_db)
    leave_type = _leave_type(seeded_db)
    _balance(seeded_db, employee, leave_type, remaining=2)
    request = _request(seeded_db, employee, leave_type)  # 3 days

    recommendation = LeaveAgent(seeded_db).evaluate(request)

    assert recommendation.recommended_status == "rejected"
    failed = {check.name for check in recommendation.checks if not check.passed}
    assert "sufficient_balance" in failed
    assert "Reject" in recommendation.rationale


def test_overlapping_request_recommends_rejection(seeded_db: Session) -> None:
    employee = _admin_employee(seeded_db)
    leave_type = _leave_type(seeded_db)
    _balance(seeded_db, employee, leave_type, remaining=10)
    _request(
        seeded_db,
        employee,
        leave_type,
        start=date(2026, 6, 2),
        end=date(2026, 6, 4),
        status=LeaveRequestStatus.APPROVED,
    )
    request = _request(seeded_db, employee, leave_type)

    recommendation = LeaveAgent(seeded_db).evaluate(request)

    assert recommendation.recommended_status == "rejected"
    failed = {check.name for check in recommendation.checks if not check.passed}
    assert "no_overlap" in failed


def test_unpaid_leave_without_balance_is_allowed(seeded_db: Session) -> None:
    employee = _admin_employee(seeded_db)
    leave_type = _leave_type(seeded_db, code="LWP", quota=0, paid=False)
    request = _request(seeded_db, employee, leave_type, start=date(2026, 6, 8), end=date(2026, 6, 8))

    recommendation = LeaveAgent(seeded_db).evaluate(request)

    assert recommendation.recommended_status == "approved"
    assert recommendation.balance_before == 0
