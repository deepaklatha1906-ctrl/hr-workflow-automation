"""P1 authentication and RBAC integration tests."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.user import User
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EMPLOYEE_EMAIL,
    HR_EMAIL,
    HR_PASSWORD,
)


def _login(client, email: str, password: str):
    return client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )


def _headers(client, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD) -> dict[str, str]:
    response = _login(client, email, password)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_health_is_public(client) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"


def test_login_returns_token_and_user(client, seeded_db: Session) -> None:
    response = _login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert body["user"]["email"] == ADMIN_EMAIL
    assert body["user"]["role"] == "hr_admin"
    assert body["access_token"]

    user = seeded_db.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert user is not None
    assert user.last_login_at is not None


def test_login_success_is_audited_with_masked_email(client, seeded_db: Session) -> None:
    response = _login(client, ADMIN_EMAIL, ADMIN_PASSWORD)
    assert response.status_code == 200

    entry = seeded_db.scalar(
        select(AuditLog).where(AuditLog.action == "auth.login").order_by(AuditLog.id.desc())
    )
    assert entry is not None
    assert entry.actor_user_id is not None
    assert entry.actor_role == "hr_admin"
    assert entry.details_json is not None
    assert "admin.tests@hrdemo.com" not in entry.details_json["email"]


def test_login_rejects_wrong_password(client, seeded_db: Session) -> None:
    response = _login(client, ADMIN_EMAIL, "WrongPassword@123")
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password"

    entry = seeded_db.scalar(
        select(AuditLog)
        .where(AuditLog.action == "auth.login.failed")
        .order_by(AuditLog.id.desc())
    )
    assert entry is not None
    assert entry.details_json is not None
    assert entry.details_json["reason"] == "invalid_credentials"
    assert "admin.tests@hrdemo.com" not in entry.details_json["email"]


def test_login_rejects_unknown_email(client) -> None:
    response = _login(client, "nobody@hrdemo.com", "WrongPassword@123")
    assert response.status_code == 401


def test_login_rejects_inactive_account(client, seeded_db: Session) -> None:
    user = seeded_db.scalar(select(User).where(User.email == HR_EMAIL))
    assert user is not None
    user.is_active = False
    seeded_db.commit()

    response = _login(client, HR_EMAIL, HR_PASSWORD)
    assert response.status_code == 403
    assert response.json()["detail"] == "This account is inactive"


def test_me_requires_bearer_token(client) -> None:
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"


def test_me_rejects_invalid_token(client) -> None:
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer not-a-real-token"},
    )
    assert response.status_code == 401


def test_me_returns_current_user(client) -> None:
    response = client.get("/api/v1/auth/me", headers=_headers(client, HR_EMAIL, HR_PASSWORD))
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == HR_EMAIL
    assert body["role"] == "hr_executive"


def test_employee_routes_require_authentication(client) -> None:
    assert client.get("/api/v1/employees").status_code == 401
    assert client.get("/api/v1/departments").status_code == 401
    assert client.get("/api/v1/dashboard/summary").status_code == 401


def test_employee_list_returns_seeded_rows(client) -> None:
    response = client.get("/api/v1/employees", headers=_headers(client))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert body["page"] == 1
    assert {item["employee_code"] for item in body["items"]} == {
        "EMP-0001",
        "EMP-0002",
        "EMP-0003",
    }


def test_dashboard_summary_is_authenticated(client) -> None:
    response = client.get("/api/v1/dashboard/summary", headers=_headers(client))
    assert response.status_code == 200
    body = response.json()
    assert body["employees"] == 3
    assert body["departments"] == 1
    assert body["pending_approvals"] == 0


def test_hr_executive_cannot_list_application_users(client) -> None:
    response = client.get("/api/v1/admin/users", headers=_headers(client, HR_EMAIL, HR_PASSWORD))
    assert response.status_code == 403
    assert response.json()["detail"] == "You do not have permission to perform this action"


def test_hr_admin_can_list_application_users(client) -> None:
    response = client.get("/api/v1/admin/users", headers=_headers(client))
    assert response.status_code == 200
    emails = {user["email"] for user in response.json()}
    assert emails == {ADMIN_EMAIL, HR_EMAIL, EMPLOYEE_EMAIL}
