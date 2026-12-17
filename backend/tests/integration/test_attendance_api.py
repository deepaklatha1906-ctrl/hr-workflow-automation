"""Attendance listing and manual marking API tests."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.employee import Employee
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD


def _headers(client) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _employee(db: Session) -> Employee:
    employee = db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
    assert employee is not None
    return employee


def test_mark_attendance_creates_then_updates(client, seeded_db: Session) -> None:
    headers = _headers(client)
    employee = _employee(seeded_db)

    created = client.post(
        "/api/v1/attendance/mark",
        headers=headers,
        json={
            "employee_id": employee.id,
            "date": "2026-06-01",
            "status": "present",
            "check_in": "09:05:00",
            "check_out": "18:10:00",
            "notes": "On site",
        },
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["employee_name"] == "Aarav Mehta"
    assert body["status"] == "present"
    assert body["source"] == "manual"

    updated = client.post(
        "/api/v1/attendance/mark",
        headers=headers,
        json={
            "employee_id": employee.id,
            "date": "2026-06-01",
            "status": "late",
            "check_in": "10:15:00",
            "check_out": "18:00:00",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["id"] == body["id"]
    assert updated.json()["status"] == "late"

    listing = client.get(
        "/api/v1/attendance",
        headers=headers,
        params={
            "employee_id": employee.id,
            "date_from": "2026-06-01",
            "date_to": "2026-06-01",
        },
    )
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["employee_name"] == "Aarav Mehta"


def test_mark_attendance_validation(client, seeded_db: Session) -> None:
    headers = _headers(client)
    employee = _employee(seeded_db)

    bad_times = client.post(
        "/api/v1/attendance/mark",
        headers=headers,
        json={
            "employee_id": employee.id,
            "date": "2026-06-02",
            "status": "present",
            "check_in": "18:00:00",
            "check_out": "09:00:00",
        },
    )
    assert bad_times.status_code == 422

    unknown = client.post(
        "/api/v1/attendance/mark",
        headers=headers,
        json={"employee_id": 9999, "date": "2026-06-02", "status": "present"},
    )
    assert unknown.status_code == 404

    assert client.get("/api/v1/attendance").status_code == 401
