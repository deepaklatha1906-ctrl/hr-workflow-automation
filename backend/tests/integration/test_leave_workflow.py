"""End-to-end leave workflow: submission, gate, decision and side effects."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.engine import ApprovalRequired, execute_gated_action
from app.core.constants import (
    ACTION_LEAVE_DECISION,
    ApprovalStatus,
    AttendanceStatus,
    LeaveRequestStatus,
    WorkflowStatus,
)
from app.models.attendance import AttendanceRecord
from app.models.audit_log import AuditLog
from app.models.employee import Employee
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, HR_EMAIL, HR_PASSWORD

START = date(2026, 6, 1)  # Monday
END = date(2026, 6, 3)  # Wednesday
BALANCE_YEAR = 2026
DATES = [date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)]


@pytest.fixture()
def leave_data(seeded_db: Session) -> dict[str, int]:
    employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
    assert employee is not None
    leave_type = LeaveType(
        name="Casual Leave",
        code="CL",
        annual_quota=12,
        paid=True,
    )
    seeded_db.add(leave_type)
    seeded_db.flush()
    balance = LeaveBalance(
        employee_id=employee.id,
        leave_type_id=leave_type.id,
        year=BALANCE_YEAR,
        entitled=Decimal(12),
        used=Decimal(2),
        remaining=Decimal(10),
    )
    seeded_db.add(balance)
    seeded_db.commit()
    return {
        "employee_id": employee.id,
        "leave_type_id": leave_type.id,
        "remaining": 10,
    }


def _headers(client, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _submit(client, headers, data, *, start=START, end=END):
    return client.post(
        "/api/v1/leave/requests",
        headers=headers,
        json={
            "employee_id": data["employee_id"],
            "leave_type_id": data["leave_type_id"],
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "reason": "Family function",
        },
    )


def _balance(db: Session, data) -> LeaveBalance:
    balance = db.scalar(
        select(LeaveBalance).where(
            LeaveBalance.employee_id == data["employee_id"],
            LeaveBalance.leave_type_id == data["leave_type_id"],
            LeaveBalance.year == BALANCE_YEAR,
        )
    )
    assert balance is not None
    return balance


def _leave_attendance(db: Session, employee_id: int) -> list[AttendanceRecord]:
    return list(
        db.scalars(
            select(AttendanceRecord).where(
                AttendanceRecord.employee_id == employee_id,
                AttendanceRecord.date.in_(DATES),
                AttendanceRecord.status == AttendanceStatus.ON_LEAVE,
            )
        ).all()
    )


def _actions(db: Session, run_id: int) -> set[str]:
    return {
        row.action
        for row in db.scalars(
            select(AuditLog).where(AuditLog.workflow_run_id == run_id)
        ).all()
    }


def test_submit_creates_pending_gate_without_side_effects(client, seeded_db, leave_data):
    headers = _headers(client)
    response = _submit(client, headers, leave_data)
    assert response.status_code == 201, response.text
    body = response.json()

    assert body["request"]["status"] == "pending"
    assert body["request"]["employee_name"] == "Aarav Mehta"
    assert body["recommendation"]["recommended_status"] == "approved"
    assert body["approval"]["status"] == "pending"
    assert body["workflow"]["status"] == "waiting_approval"
    assert "leave.decision" == body["approval"]["action_type"]

    seeded_db.expire_all()
    assert _balance(seeded_db, leave_data).remaining == Decimal(10)
    assert _leave_attendance(seeded_db, leave_data["employee_id"]) == []
    request = seeded_db.get(LeaveRequest, body["request"]["id"])
    assert request is not None
    assert request.status == LeaveRequestStatus.PENDING

    actions = _actions(seeded_db, body["workflow"]["id"])
    assert {
        "approval.requested",
        "workflow.waiting_approval",
        "agent.recommendation",
        "leave.decision.opened",
        "leave.request.submitted",
    }.issubset(actions)


def test_approve_updates_balance_and_attendance(client, seeded_db, leave_data):
    headers = _headers(client)
    submitted = _submit(client, headers, leave_data).json()
    approval_id = submitted["approval"]["id"]
    thread_id = submitted["workflow"]["thread_id"]

    decision = client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=headers,
        json={"comment": "Approved by HR"},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == "approved"

    seeded_db.expire_all()
    request = seeded_db.get(LeaveRequest, submitted["request"]["id"])
    assert request is not None
    assert request.status == LeaveRequestStatus.APPROVED
    assert request.approver_id is not None
    assert _balance(seeded_db, leave_data).remaining == Decimal(7)
    attendance = _leave_attendance(seeded_db, leave_data["employee_id"])
    assert {row.date for row in attendance} == set(DATES)
    assert all(row.source == "leave_approval" for row in attendance)

    timeline = client.get(f"/api/v1/workflows/{thread_id}", headers=headers)
    assert timeline.status_code == 200
    assert timeline.json()["run"]["status"] == WorkflowStatus.COMPLETED.value
    actions = _actions(seeded_db, submitted["workflow"]["id"])
    assert {"approval.applied", "leave.status.changed", "attendance.updated"} <= actions
    assert "workflow.completed" in actions


def test_reject_changes_no_balance_or_attendance(client, seeded_db, leave_data):
    headers = _headers(client)
    submitted = _submit(client, headers, leave_data).json()

    decision = client.post(
        f"/api/v1/approvals/{submitted['approval']['id']}/reject",
        headers=headers,
        json={"comment": "Insufficient notice"},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == "rejected"

    seeded_db.expire_all()
    request = seeded_db.get(LeaveRequest, submitted["request"]["id"])
    assert request is not None
    assert request.status == LeaveRequestStatus.REJECTED
    assert _balance(seeded_db, leave_data).remaining == Decimal(10)
    assert _leave_attendance(seeded_db, leave_data["employee_id"]) == []

    actions = _actions(seeded_db, submitted["workflow"]["id"])
    assert "workflow.side_effect_skipped" in actions
    assert "attendance.updated" not in actions
    assert "approval.applied" not in actions


def test_edit_then_approve_uses_edited_days(client, seeded_db, leave_data):
    headers = _headers(client)
    submitted = _submit(client, headers, leave_data).json()
    approval_id = submitted["approval"]["id"]
    request_id = submitted["request"]["id"]

    edited = client.post(
        f"/api/v1/approvals/{approval_id}/edit-approve",
        headers=headers,
        json={
            "payload": {
                "leave_request_id": request_id,
                "status": "approved",
                "days": 2,
            },
            "comment": "Only two days are available",
        },
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["status"] == "edited"
    assert edited.json()["effective_payload"]["days"] == 2

    seeded_db.expire_all()
    request = seeded_db.get(LeaveRequest, request_id)
    assert request is not None
    assert float(request.days) == 2.0
    assert request.status == LeaveRequestStatus.APPROVED
    assert _balance(seeded_db, leave_data).remaining == Decimal(8)
    attendance = _leave_attendance(seeded_db, leave_data["employee_id"])
    assert {row.date for row in attendance} == {date(2026, 6, 1), date(2026, 6, 2)}


def test_decide_opens_gate_and_is_idempotent(client, seeded_db, leave_data):
    pending = LeaveRequest(
        employee_id=leave_data["employee_id"],
        leave_type_id=leave_data["leave_type_id"],
        start_date=date(2026, 6, 8),
        end_date=date(2026, 6, 9),
        days=Decimal(2),
        reason="Seeded pending request",
        status=LeaveRequestStatus.PENDING,
    )
    seeded_db.add(pending)
    seeded_db.commit()
    seeded_db.refresh(pending)

    headers = _headers(client)
    first = client.post(
        f"/api/v1/leave/requests/{pending.id}/decide",
        headers=headers,
        json={"comment": "Open the gate"},
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["approval"]["status"] == "pending"
    assert body["workflow"]["status"] == "waiting_approval"

    seeded_db.expire_all()
    still_pending = seeded_db.get(LeaveRequest, pending.id)
    assert still_pending is not None
    assert still_pending.status == LeaveRequestStatus.PENDING
    assert _balance(seeded_db, leave_data).remaining == Decimal(10)

    second = client.post(
        f"/api/v1/leave/requests/{pending.id}/decide",
        headers=headers,
        json={},
    )
    assert second.status_code == 200, second.text
    assert second.json()["approval"]["id"] == body["approval"]["id"]


def test_pending_approval_blocks_direct_application(client, seeded_db, leave_data):
    headers = _headers(client)
    submitted = _submit(client, headers, leave_data).json()

    with pytest.raises(ApprovalRequired) as excinfo:
        execute_gated_action(
            seeded_db,
            approval_id=submitted["approval"]["id"],
            action_type=ACTION_LEAVE_DECISION,
        )
    assert excinfo.value.status_code == 409

    seeded_db.rollback()
    assert _balance(seeded_db, leave_data).remaining == Decimal(10)
    assert _leave_attendance(seeded_db, leave_data["employee_id"]) == []


def test_submission_validation_and_auth(client, seeded_db, leave_data):
    assert client.get("/api/v1/leave/requests").status_code == 401

    # HR executives may submit on behalf of employees.
    hr_headers = _headers(client, HR_EMAIL, HR_PASSWORD)
    response = _submit(client, hr_headers, leave_data)
    assert response.status_code == 201, response.text

    overlap = _submit(client, hr_headers, leave_data)
    assert overlap.status_code == 409

    bad_dates = _submit(
        client,
        hr_headers,
        leave_data,
        start=date(2026, 6, 12),
        end=date(2026, 6, 10),
    )
    assert bad_dates.status_code == 422

    unknown = client.post(
        "/api/v1/leave/requests",
        headers=hr_headers,
        json={
            "employee_id": 9999,
            "leave_type_id": leave_data["leave_type_id"],
            "start_date": "2026-07-01",
            "end_date": "2026-07-02",
            "reason": "Unknown employee",
        },
    )
    assert unknown.status_code == 404

    balances = client.get(
        f"/api/v1/leave/balances/{leave_data['employee_id']}", headers=hr_headers
    )
    assert balances.status_code == 200
    assert balances.json()[0]["leave_type"]["code"] == "CL"
