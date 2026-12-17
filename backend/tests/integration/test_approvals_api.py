"""Approval inbox, decision, workflow timeline and audit API tests."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import (
    ACTION_DOCUMENT_CHANGE,
    ApprovalStatus,
    WorkflowStatus,
)
from app.models.approval import Approval
from app.models.user import User
from app.orchestrator.handlers import override_action_handler
from app.orchestrator.service import start_approval_workflow
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    HR_EMAIL,
    HR_PASSWORD,
)


def _headers(client, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _admin(db: Session) -> User:
    user = db.scalar(select(User).where(User.email == ADMIN_EMAIL))
    assert user is not None
    return user


def _start(db: Session, *, payload: dict | None = None):
    admin = _admin(db)
    return start_approval_workflow(
        db,
        workflow_type="document_change",
        action_type=ACTION_DOCUMENT_CHANGE,
        payload=payload or {"title": "New employee handbook"},
        requested_by_agent="hr_operations",
        entity_type="document",
        entity_id=42,
        requested_by_user_id=admin.id,
    )


def test_approval_inbox_and_approve_via_api(client, seeded_db: Session) -> None:
    calls: list[dict] = []

    def handler(_db: Session, _approval: Approval, payload: dict) -> dict:
        calls.append(payload)
        return {"updated": True}

    with override_action_handler(ACTION_DOCUMENT_CHANGE, handler):
        run, approval = _start(
            seeded_db,
            payload={
                "title": "New employee handbook",
                "owner_email": "person@example.com",
            },
        )
        headers = _headers(client)

        inbox = client.get("/api/v1/approvals?status=pending", headers=headers)
        assert inbox.status_code == 200
        body = inbox.json()
        assert body["total"] == 1
        assert body["items"][0]["id"] == approval.id
        assert body["items"][0]["effective_payload"]["title"] == "New employee handbook"

        detail = client.get(f"/api/v1/approvals/{approval.id}", headers=headers)
        assert detail.status_code == 200
        assert detail.json()["status"] == "pending"

        decision = client.post(
            f"/api/v1/approvals/{approval.id}/approve",
            headers=headers,
            json={"comment": "Approved by HR"},
        )
        assert decision.status_code == 200, decision.text
        assert decision.json()["status"] == "approved"
        assert decision.json()["decided_by"] is not None
        assert calls == [{"title": "New employee handbook", "owner_email": "person@example.com"}]

        second = client.post(
            f"/api/v1/approvals/{approval.id}/approve",
            headers=headers,
            json={"comment": "Again"},
        )
        assert second.status_code == 409

        timeline = client.get(f"/api/v1/workflows/{run.thread_id}", headers=headers)
        assert timeline.status_code == 200
        timeline_body = timeline.json()
        assert timeline_body["run"]["status"] == WorkflowStatus.COMPLETED.value
        assert timeline_body["approvals"][0]["status"] == ApprovalStatus.APPROVED.value
        event_actions = {event["action"] for event in timeline_body["events"]}
        assert "approval.approved" in event_actions
        assert "approval.applied" in event_actions
        assert "workflow.completed" in event_actions

        audit = client.get(
            "/api/v1/audit",
            headers=headers,
            params={"action": "approval.requested", "workflow_run_id": run.id},
        )
        assert audit.status_code == 200
        audit_body = audit.json()
        assert audit_body["total"] == 1
        # The audit payload is masked even though the approval row keeps the raw data.
        assert audit_body["items"][0]["details_json"]["payload"]["owner_email"] != "person@example.com"


def test_edit_then_approve_via_api(client, seeded_db: Session) -> None:
    calls: list[dict] = []

    def handler(_db: Session, _approval: Approval, payload: dict) -> dict:
        calls.append(payload)
        return {"updated": True}

    with override_action_handler(ACTION_DOCUMENT_CHANGE, handler):
        _run, approval = _start(seeded_db, payload={"title": "Original"})
        headers = _headers(client)

        response = client.post(
            f"/api/v1/approvals/{approval.id}/edit-approve",
            headers=headers,
            json={"payload": {"title": "Edited by HR"}, "comment": "Corrected"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["status"] == "edited"
        assert body["effective_payload"] == {"title": "Edited by HR"}
        assert calls == [{"title": "Edited by HR"}]


def test_reject_via_api_has_no_side_effect(client, seeded_db: Session) -> None:
    calls: list[dict] = []

    def handler(_db: Session, _approval: Approval, payload: dict) -> dict:
        calls.append(payload)
        return {"updated": True}

    with override_action_handler(ACTION_DOCUMENT_CHANGE, handler):
        run, approval = _start(seeded_db)
        headers = _headers(client, HR_EMAIL, HR_PASSWORD)

        response = client.post(
            f"/api/v1/approvals/{approval.id}/reject",
            headers=headers,
            json={"comment": "Not appropriate"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "rejected"
        assert calls == []

        timeline = client.get(f"/api/v1/workflows/{run.thread_id}", headers=headers)
        assert timeline.status_code == 200
        assert timeline.json()["run"]["status"] == WorkflowStatus.COMPLETED.value
        actions = {event["action"] for event in timeline.json()["events"]}
        assert "workflow.side_effect_skipped" in actions
        assert "approval.applied" not in actions


def test_approval_routes_require_authentication_and_audit_is_admin_only(client, seeded_db: Session) -> None:
    assert client.get("/api/v1/approvals").status_code == 401

    _run, approval = _start(seeded_db)
    hr_headers = _headers(client, HR_EMAIL, HR_PASSWORD)
    admin_headers = _headers(client)

    assert client.get("/api/v1/approvals", headers=hr_headers).status_code == 200
    assert client.get("/api/v1/audit", headers=hr_headers).status_code == 403
    assert client.get("/api/v1/audit", headers=admin_headers).status_code == 200
