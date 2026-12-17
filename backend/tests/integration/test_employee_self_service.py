"""Employee self-service: scoped dashboard, leave application and HR decision."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import AttendanceStatus, LeaveRequestStatus
from app.models.attendance import AttendanceRecord
from app.models.audit_log import AuditLog
from app.models.employee import Employee
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EMPLOYEE_EMAIL,
    EMPLOYEE_PASSWORD,
    HR_EMAIL,
    HR_PASSWORD,
)

START = date(2026, 6, 1)  # Monday
END = date(2026, 6, 3)  # Wednesday
BALANCE_YEAR = 2026
DATES = [date(2026, 6, 1), date(2026, 6, 2), date(2026, 6, 3)]


def _headers(
    client, email: str = EMPLOYEE_EMAIL, password: str = EMPLOYEE_PASSWORD
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def leave_data(seeded_db: Session) -> dict[str, int]:
    """A leave type and balance for the employee login (EMP-0003)."""
    employee = seeded_db.scalar(select(Employee).where(Employee.email == EMPLOYEE_EMAIL))
    assert employee is not None
    leave_type = LeaveType(
        name="Casual Leave",
        code="CL",
        annual_quota=12,
        paid=True,
    )
    seeded_db.add(leave_type)
    seeded_db.flush()
    seeded_db.add(
        LeaveBalance(
            employee_id=employee.id,
            leave_type_id=leave_type.id,
            year=BALANCE_YEAR,
            entitled=Decimal(12),
            used=Decimal(2),
            remaining=Decimal(10),
        )
    )
    seeded_db.commit()
    return {"employee_id": employee.id, "leave_type_id": leave_type.id}


def _apply(client, headers, data, *, start=START, end=END):
    return client.post(
        "/api/v1/me/leave/requests",
        headers=headers,
        json={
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


def test_dashboard_is_scoped_to_the_signed_in_employee(client, seeded_db, leave_data):
    headers = _headers(client)
    response = client.get("/api/v1/me/dashboard", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["profile"]["email"] == EMPLOYEE_EMAIL
    assert body["profile"]["employee_code"] == "EMP-0003"
    assert body["profile"]["employee_id"] == leave_data["employee_id"]
    assert body["profile"]["department"] == "Human Resources"
    assert body["pending_leave_requests"] == 0
    assert body["leave_requests"] == []
    # Other employees' records are never returned.
    assert all(
        item["employee_id"] == leave_data["employee_id"] for item in body["balances"]
    )
    assert body["attendance_summary"]["total"] == 0


def test_employee_applies_and_hr_approval_is_reflected(
    client, seeded_db: Session, leave_data
):
    employee_headers = _headers(client)
    applied = _apply(client, employee_headers, leave_data)
    assert applied.status_code == 201, applied.text
    submission = applied.json()
    assert submission["request"]["employee_id"] == leave_data["employee_id"]
    assert submission["request"]["status"] == "pending"
    assert submission["approval"]["status"] == "pending"
    assert submission["approval"]["action_type"] == "leave.decision"

    # The employee sees the pending request immediately.
    mine = client.get("/api/v1/me/leave/requests", headers=employee_headers)
    assert mine.status_code == 200
    assert [item["id"] for item in mine.json()["items"]] == [submission["request"]["id"]]

    # HR decides in the approval inbox.
    admin_headers = _headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    decision = client.post(
        f"/api/v1/approvals/{submission['approval']['id']}/approve",
        headers=admin_headers,
        json={"comment": "Approved by HR"},
    )
    assert decision.status_code == 200, decision.text

    # The decision is reflected back in the employee login.
    seeded_db.expire_all()
    refreshed = client.get("/api/v1/me/leave/requests", headers=employee_headers)
    assert refreshed.json()["items"][0]["status"] == "approved"
    dashboard = client.get("/api/v1/me/dashboard", headers=employee_headers).json()
    assert dashboard["leave_requests"][0]["status"] == "approved"
    assert dashboard["pending_leave_requests"] == 0
    assert _balance(seeded_db, leave_data).remaining == Decimal(7)

    attendance = client.get("/api/v1/me/attendance", headers=employee_headers)
    assert attendance.status_code == 200
    items = attendance.json()["items"]
    assert {item["date"] for item in items} == {
        day.isoformat() for day in DATES
    }
    assert all(item["status"] == AttendanceStatus.ON_LEAVE.value for item in items)


def test_employee_rejection_is_reflected(client, seeded_db: Session, leave_data):
    employee_headers = _headers(client)
    submission = _apply(client, employee_headers, leave_data).json()

    admin_headers = _headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    decision = client.post(
        f"/api/v1/approvals/{submission['approval']['id']}/reject",
        headers=admin_headers,
        json={"comment": "Insufficient notice"},
    )
    assert decision.status_code == 200, decision.text

    seeded_db.expire_all()
    mine = client.get("/api/v1/me/leave/requests", headers=employee_headers).json()
    assert mine["items"][0]["status"] == "rejected"
    request = seeded_db.get(LeaveRequest, submission["request"]["id"])
    assert request is not None
    assert request.status == LeaveRequestStatus.REJECTED
    assert _balance(seeded_db, leave_data).remaining == Decimal(10)
    assert seeded_db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.employee_id == leave_data["employee_id"]
        )
    ) is None


def test_employee_cannot_approve_own_request(client, leave_data):
    employee_headers = _headers(client)
    submission = _apply(client, employee_headers, leave_data).json()

    response = client.post(
        f"/api/v1/approvals/{submission['approval']['id']}/approve",
        headers=employee_headers,
        json={"comment": "Self approval"},
    )
    assert response.status_code == 403


def test_employee_cannot_use_hr_endpoints(client, leave_data):
    headers = _headers(client)

    assert client.get("/api/v1/approvals", headers=headers).status_code == 403
    assert client.get("/api/v1/audit", headers=headers).status_code == 403
    assert (
        client.post(
            "/api/v1/leave/requests",
            headers=headers,
            json={
                "employee_id": leave_data["employee_id"],
                "leave_type_id": leave_data["leave_type_id"],
                "start_date": START.isoformat(),
                "end_date": END.isoformat(),
                "reason": "Bypass the self-service route",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/attendance/mark",
            headers=headers,
            json={
                "employee_id": leave_data["employee_id"],
                "date": START.isoformat(),
                "status": "present",
            },
        ).status_code
        == 403
    )


def test_hr_cannot_use_employee_self_service(client):
    response = client.get(
        "/api/v1/me/dashboard", headers=_headers(client, HR_EMAIL, HR_PASSWORD)
    )
    assert response.status_code == 403


def test_employee_raises_complaint_and_dashboard_counts(client, seeded_db):
    headers = _headers(client)
    created = client.post(
        "/api/v1/me/tickets",
        headers=headers,
        json={
            "category": "grievance",
            "subject": "Unfair shift allocation",
            "description": "I have been assigned night shifts three weeks in a row.",
        },
    )
    assert created.status_code == 201, created.text
    ticket = created.json()
    me = seeded_db.scalar(select(Employee).where(Employee.email == EMPLOYEE_EMAIL))
    assert me is not None
    assert ticket["employee_id"] == me.id
    assert ticket["status"] == "open"
    assert ticket["category"] == "grievance"
    assert ticket["severity"] == "medium"

    entry = seeded_db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "ticket.created")
        .order_by(AuditLog.id.desc())
    )
    assert entry is not None
    assert entry.details_json is not None
    assert entry.details_json["ticket_id"] == ticket["id"]

    listing = client.get("/api/v1/me/tickets", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    dashboard = client.get("/api/v1/me/dashboard", headers=headers).json()
    assert dashboard["tickets_total"] == 1
    assert dashboard["tickets_open"] == 1


def test_employee_only_sees_own_tickets(client, seeded_db):
    admin_headers = _headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    admin_employee = seeded_db.scalar(
        select(Employee).where(Employee.email == ADMIN_EMAIL)
    )
    assert admin_employee is not None
    other = client.post(
        "/api/v1/tickets",
        headers=admin_headers,
        json={
            "employee_id": admin_employee.id,
            "category": "helpdesk",
            "subject": "Laptop issue",
            "description": "The office laptop does not boot any more.",
            "severity": "low",
        },
    )
    assert other.status_code == 201, other.text

    employee_headers = _headers(client)
    own = client.post(
        "/api/v1/me/tickets",
        headers=employee_headers,
        json={
            "category": "request",
            "subject": "Need a monitor",
            "description": "My second monitor stopped working yesterday.",
        },
    )
    assert own.status_code == 201, own.text

    mine = client.get("/api/v1/me/tickets", headers=employee_headers).json()
    assert [item["id"] for item in mine["items"]] == [own.json()["id"]]

    # The HR ticket list is scoped for the employee role as well.
    legacy = client.get("/api/v1/tickets", headers=employee_headers).json()
    assert legacy["items"]
    assert all(
        item["employee_id"] == own.json()["employee_id"] for item in legacy["items"]
    )

    # Another employee's ticket cannot be read.
    denied = client.get(
        f"/api/v1/tickets/{other.json()['id']}", headers=employee_headers
    )
    assert denied.status_code == 403

    # HR still sees every ticket.
    everything = client.get("/api/v1/tickets", headers=admin_headers).json()
    assert everything["total"] == 2

    dashboard = client.get("/api/v1/me/dashboard", headers=employee_headers).json()
    assert dashboard["tickets_total"] == 1
    assert dashboard["tickets_open"] == 1


def test_hr_status_change_is_reflected_and_clears_feedback(client, seeded_db):
    employee_headers = _headers(client)
    created = client.post(
        "/api/v1/me/tickets",
        headers=employee_headers,
        json={
            "category": "helpdesk",
            "subject": "Access card not working",
            "description": "My access card stopped opening the office door.",
        },
    ).json()

    feedback = client.post(
        f"/api/v1/me/tickets/{created['id']}/feedback",
        headers=employee_headers,
        json={"decision": "approved"},
    )
    assert feedback.status_code == 200, feedback.text
    assert feedback.json()["employee_feedback_decision"] == "approved"

    admin_headers = _headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    changed = client.patch(
        f"/api/v1/tickets/{created['id']}/status",
        headers=admin_headers,
        json={"status": "in_progress"},
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["status"] == "in_progress"
    # Feedback referred to the old status, so HR's change clears it.
    assert changed.json()["employee_feedback_decision"] is None
    assert changed.json()["employee_feedback"] is None

    entry = seeded_db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "ticket.status.changed")
        .order_by(AuditLog.id.desc())
    )
    assert entry is not None
    assert entry.details_json is not None
    assert entry.details_json["from"] == "open"
    assert entry.details_json["to"] == "in_progress"
    assert entry.details_json["employee_feedback_cleared"] is True

    # The employee login shows the corrected status.
    mine = client.get("/api/v1/me/tickets", headers=employee_headers).json()
    assert mine["items"][0]["status"] == "in_progress"


def test_complaint_feedback_rules(client, seeded_db):
    employee_headers = _headers(client)
    created = client.post(
        "/api/v1/me/tickets",
        headers=employee_headers,
        json={
            "category": "grievance",
            "subject": "Wrong status on my complaint",
            "description": "The ticket says resolved but nobody contacted me.",
        },
    ).json()

    # A dispute must explain what is wrong.
    missing_text = client.post(
        f"/api/v1/me/tickets/{created['id']}/feedback",
        headers=employee_headers,
        json={"decision": "disputed"},
    )
    assert missing_text.status_code == 422

    disputed = client.post(
        f"/api/v1/me/tickets/{created['id']}/feedback",
        headers=employee_headers,
        json={
            "decision": "disputed",
            "comment": "The status update was not correct; nobody contacted me.",
        },
    )
    assert disputed.status_code == 200, disputed.text
    assert disputed.json()["employee_feedback_decision"] == "disputed"
    assert "not correct" in disputed.json()["employee_feedback"]

    entry = seeded_db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "ticket.feedback.recorded")
        .order_by(AuditLog.id.desc())
    )
    assert entry is not None
    assert entry.details_json is not None
    assert entry.details_json["decision"] == "disputed"

    # The employee cannot change statuses...
    denied = client.patch(
        f"/api/v1/tickets/{created['id']}/status",
        headers=employee_headers,
        json={"status": "closed"},
    )
    assert denied.status_code == 403

    # ...or comment on another employee's ticket.
    admin_headers = _headers(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    admin_employee = seeded_db.scalar(
        select(Employee).where(Employee.email == ADMIN_EMAIL)
    )
    other = client.post(
        "/api/v1/tickets",
        headers=admin_headers,
        json={
            "employee_id": admin_employee.id,
            "category": "helpdesk",
            "subject": "Someone else's ticket",
            "description": "This belongs to the HR admin employee.",
            "severity": "low",
        },
    ).json()
    hidden = client.post(
        f"/api/v1/me/tickets/{other['id']}/feedback",
        headers=employee_headers,
        json={"decision": "approved"},
    )
    assert hidden.status_code == 404


def test_complaint_validation(client):
    headers = _headers(client)
    too_short = client.post(
        "/api/v1/me/tickets",
        headers=headers,
        json={"category": "grievance", "subject": "Hi", "description": "Short"},
    )
    assert too_short.status_code == 422


def test_apply_validation(client, leave_data):
    headers = _headers(client)
    reversed_dates = _apply(
        client, headers, leave_data, start=date(2026, 6, 12), end=date(2026, 6, 10)
    )
    assert reversed_dates.status_code == 422

    assert _apply(client, headers, leave_data).status_code == 201
    overlap = _apply(client, headers, leave_data)
    assert overlap.status_code == 409

    unknown_type = client.post(
        "/api/v1/me/leave/requests",
        headers=headers,
        json={
            "leave_type_id": 9999,
            "start_date": "2026-07-01",
            "end_date": "2026-07-02",
            "reason": "Unknown leave type",
        },
    )
    assert unknown_type.status_code == 404
