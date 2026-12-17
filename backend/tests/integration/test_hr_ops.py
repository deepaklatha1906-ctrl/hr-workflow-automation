"""P6 HR Operations integration tests: document gate, employee change, handoffs."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import (
    ApplicationStatus,
    DocumentStatus,
    OfferStatus,
    OnboardingStatus,
)
from app.models.approval import Approval
from app.models.audit_log import AuditLog
from app.models.document import Document
from app.models.employee import Employee
from app.models.handoff_rule import HandoffRule
from app.models.leave import LeaveBalance, LeaveType
from app.models.onboarding import OnboardingChecklist
from app.models.recruitment import Application, Candidate, Job, Offer
from app.orchestrator.handoff import dispatch_event
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD, HR_EMAIL, HR_PASSWORD


def _headers(
    client,
    email: str = ADMIN_EMAIL,
    password: str = ADMIN_PASSWORD,
) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(autouse=True)
def isolated_document_dir(tmp_path, monkeypatch) -> str:
    """Keep uploaded documents out of the real backend data directory."""
    from app.core.config import get_settings

    target = tmp_path / "documents"
    target.mkdir()
    monkeypatch.setattr(get_settings(), "document_dir", str(target))
    return str(target)


def _first_employee(db: Session) -> Employee:
    employee = db.scalar(select(Employee).order_by(Employee.id))
    assert employee is not None
    return employee


def _upload_document(client, headers: dict[str, str], employee_id: int, *, title="Offer letter"):
    return client.post(
        "/api/v1/documents",
        headers=headers,
        data={
            "employee_id": str(employee_id),
            "doc_type": "offer_letter",
            "title": title,
            "notes": "Signed copy",
        },
        files={"file": ("offer.pdf", b"%PDF-1.4 test document", "application/pdf")},
    )


def _approve(client, approval_id: int, headers: dict[str, str] | None = None):
    response = client.post(
        f"/api/v1/approvals/{approval_id}/approve",
        headers=headers or _headers(client),
        json={"comment": "Approved"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _reject(client, approval_id: int, headers: dict[str, str] | None = None):
    response = client.post(
        f"/api/v1/approvals/{approval_id}/reject",
        headers=headers or _headers(client),
        json={"comment": "Not acceptable"},
    )
    assert response.status_code == 200, response.text
    return response.json()


class TestDocumentGate:
    def test_upload_opens_gate_and_approval_activates(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        employee = _first_employee(seeded_db)

        response = _upload_document(client, headers, employee.id)
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["document"]["status"] == "pending_approval"
        assert body["approval"]["status"] == "pending"
        assert body["approval"]["action_type"] == "document.change"
        assert body["workflow"]["status"] == "waiting_approval"

        seeded_db.expire_all()
        stored = seeded_db.get(Document, body["document"]["id"])
        assert stored is not None
        assert stored.status == DocumentStatus.PENDING_APPROVAL
        assert seeded_db.scalar(
            select(AuditLog.id).where(AuditLog.action == "document.activated")
        ) is None

        _approve(client, body["approval"]["id"], headers)

        seeded_db.expire_all()
        stored = seeded_db.get(Document, body["document"]["id"])
        assert stored.status == DocumentStatus.ACTIVE
        assert seeded_db.scalar(
            select(AuditLog.id).where(AuditLog.action == "document.activated")
        ) is not None

        listed = client.get("/api/v1/documents", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["total"] == 1

    def test_rejection_never_activates_the_pending_version(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        employee = _first_employee(seeded_db)
        created = _upload_document(client, headers, employee.id).json()

        _reject(client, created["approval"]["id"], headers)

        seeded_db.expire_all()
        stored = seeded_db.get(Document, created["document"]["id"])
        assert stored.status == DocumentStatus.REJECTED
        assert seeded_db.scalar(
            select(AuditLog.id).where(AuditLog.action == "document.change_rejected")
        ) is not None

    def test_new_version_archives_previous_after_approval(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        employee = _first_employee(seeded_db)
        created = _upload_document(client, headers, employee.id).json()
        _approve(client, created["approval"]["id"], headers)

        change = client.post(
            f"/api/v1/documents/{created['document']['id']}/change",
            headers=headers,
            data={"title": "Offer letter v2", "notes": "Revised"},
            files={"file": ("offer-v2.pdf", b"%PDF-1.4 version two", "application/pdf")},
        )
        assert change.status_code == 201, change.text
        change_body = change.json()
        assert change_body["document"]["version"] == 2
        assert change_body["document"]["status"] == "pending_approval"

        _approve(client, change_body["approval"]["id"], headers)

        seeded_db.expire_all()
        previous = seeded_db.get(Document, created["document"]["id"])
        current = seeded_db.get(Document, change_body["document"]["id"])
        assert previous.status == DocumentStatus.ARCHIVED
        assert current.status == DocumentStatus.ACTIVE
        assert current.version == 2
        assert seeded_db.scalar(
            select(AuditLog.id).where(AuditLog.action == "document.version_activated")
        ) is not None


class TestEmployeeChangeGate:
    def test_employee_change_applies_only_after_approval(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        employee = _first_employee(seeded_db)
        original_designation = employee.designation

        response = client.post(
            f"/api/v1/employees/{employee.id}/change",
            headers=headers,
            json={"designation": "Senior People Partner"},
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["approval"]["status"] == "pending"
        assert body["approval"]["action_type"] == "employee.record.change"

        seeded_db.expire_all()
        assert seeded_db.get(Employee, employee.id).designation == original_designation
        assert seeded_db.scalar(
            select(AuditLog.id).where(AuditLog.action == "employee.record_changed")
        ) is None

        _approve(client, body["approval"]["id"], headers)

        seeded_db.expire_all()
        assert seeded_db.get(Employee, employee.id).designation == "Senior People Partner"
        assert seeded_db.scalar(
            select(AuditLog.id).where(AuditLog.action == "employee.record_changed")
        ) is not None

    def test_employee_change_rejects_unknown_field(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        employee = _first_employee(seeded_db)
        response = client.post(
            f"/api/v1/employees/{employee.id}/change",
            headers=headers,
            json={"employee_code": "EMP-HACK"},
        )
        # Unknown keys are ignored by the schema, leaving an empty change set.
        assert response.status_code == 422, response.text


class TestHandoffRulesAPI:
    def test_list_and_toggle_rule(self, client, seeded_db: Session) -> None:
        rule = HandoffRule(
            trigger_event="document.change",
            condition_json={},
            target_agent="hr_operations",
            requires_approval=True,
            active=True,
            priority=10,
            description="Any employee document change requires approval.",
        )
        seeded_db.add(rule)
        seeded_db.commit()

        headers = _headers(client)
        listed = client.get("/api/v1/handoff-rules", headers=headers)
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["target_agent"] == "hr_operations"

        updated = client.patch(
            f"/api/v1/handoff-rules/{rule.id}", headers=headers, json={"active": False}
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["active"] is False

        hr_headers = _headers(client, HR_EMAIL, HR_PASSWORD)
        forbidden = client.patch(
            f"/api/v1/handoff-rules/{rule.id}", headers=hr_headers, json={"active": True}
        )
        assert forbidden.status_code == 403


class TestOnboardingHandoff:
    def test_completing_checklist_initialises_paid_leave(self, client, seeded_db: Session) -> None:
        leave_type = LeaveType(
            name="Casual Leave",
            code="CL",
            annual_quota=12,
            paid=True,
            requires_approval=True,
            active=True,
        )
        rule = HandoffRule(
            trigger_event="onboarding.completed",
            condition_json={"status": "completed"},
            target_agent="hr_operations",
            requires_approval=False,
            active=True,
            priority=20,
            description="Create the new employee's leave balance.",
        )
        seeded_db.add_all([leave_type, rule])
        seeded_db.commit()

        headers = _headers(client)
        employee = _first_employee(seeded_db)
        created = client.post(
            "/api/v1/onboarding/checklists",
            headers=headers,
            json={
                "employee_id": employee.id,
                "start_date": date.today().isoformat(),
                "tasks": [{"title": "Sign contract", "owner": "HR"}],
            },
        )
        assert created.status_code == 201, created.text
        checklist = created.json()
        task_id = checklist["tasks"][0]["id"]

        updated = client.patch(
            f"/api/v1/onboarding/tasks/{task_id}",
            headers=headers,
            json={"status": "completed"},
        )
        assert updated.status_code == 200, updated.text

        seeded_db.expire_all()
        stored = seeded_db.get(OnboardingChecklist, checklist["id"])
        assert stored.status == OnboardingStatus.COMPLETED

        balance = seeded_db.scalar(
            select(LeaveBalance).where(
                LeaveBalance.employee_id == employee.id,
                LeaveBalance.leave_type_id == leave_type.id,
            )
        )
        assert balance is not None
        assert balance.remaining == Decimal("12.0")

        handoff = seeded_db.scalar(
            select(AuditLog).where(AuditLog.action == "handoff.executed")
        )
        assert handoff is not None
        assert handoff.details_json["rule_id"] == rule.id
        assert handoff.details_json["target_agent"] == "hr_operations"


class TestOfferResponseHandoff:
    def _sent_offer(self, db: Session, *, email: str) -> tuple[Offer, Application, Employee]:
        employee = _first_employee(db)
        job = Job(
            title="Backend Engineer",
            department_id=employee.department_id,
            description="Build services",
            requirements="Python and SQL",
            openings=1,
            status="open",
        )
        db.add(job)
        db.flush()
        candidate = Candidate(full_name="New Hire", email=email, phone="+91-90000-12345")
        db.add(candidate)
        db.flush()
        application = Application(job_id=job.id, candidate_id=candidate.id)
        db.add(application)
        db.flush()
        offer = Offer(
            application_id=application.id,
            ctc=Decimal("1200000.00"),
            joining_date=date(2027, 2, 1),
            status=OfferStatus.SENT,
            draft_text="Welcome aboard",
        )
        db.add(offer)
        db.commit()
        return offer, application, employee

    def test_accepting_offer_creates_employee_and_onboarding(self, client, seeded_db: Session) -> None:
        rule = HandoffRule(
            trigger_event="offer.accepted",
            condition_json={"status": "accepted"},
            target_agent="hr_operations",
            requires_approval=False,
            active=True,
            priority=20,
            description="Accepted offer triggers onboarding.",
        )
        seeded_db.add(rule)
        seeded_db.commit()

        offer, application, _employee = self._sent_offer(
            seeded_db, email="new.hire@example.com"
        )
        response = client.post(
            f"/api/v1/recruitment/offers/{offer.id}/respond",
            headers=_headers(client),
            json={"response": "accepted"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "accepted"

        seeded_db.expire_all()
        assert seeded_db.get(Offer, offer.id).status == OfferStatus.ACCEPTED
        assert seeded_db.get(Application, application.id).status == ApplicationStatus.HIRED

        employee = seeded_db.scalar(
            select(Employee).where(Employee.email == "new.hire@example.com")
        )
        assert employee is not None
        checklist = seeded_db.scalar(
            select(OnboardingChecklist).where(
                OnboardingChecklist.employee_id == employee.id
            )
        )
        assert checklist is not None
        assert checklist.status == OnboardingStatus.IN_PROGRESS

        handoff = seeded_db.scalar(
            select(AuditLog).where(AuditLog.action == "handoff.executed")
        )
        assert handoff is not None
        assert handoff.details_json["target_agent"] == "hr_operations"

    def test_declining_offer_creates_no_employee(self, client, seeded_db: Session) -> None:
        rule = HandoffRule(
            trigger_event="offer.declined",
            condition_json={"status": "declined"},
            target_agent="recruitment",
            requires_approval=False,
            active=True,
            priority=30,
            description="Close the candidate; no onboarding handoff.",
        )
        seeded_db.add(rule)
        seeded_db.commit()

        offer, application, _employee = self._sent_offer(
            seeded_db, email="declined@example.com"
        )
        response = client.post(
            f"/api/v1/recruitment/offers/{offer.id}/respond",
            headers=_headers(client),
            json={"response": "declined"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "declined"

        seeded_db.expire_all()
        assert seeded_db.get(Offer, offer.id).status == OfferStatus.DECLINED
        assert seeded_db.get(Application, application.id).status == ApplicationStatus.WITHDRAWN
        assert seeded_db.scalar(
            select(Employee.id).where(Employee.email == "declined@example.com")
        ) is None


class TestUnroutedHandoff:
    def test_unknown_event_is_audited_not_guessed(self, seeded_db: Session) -> None:
        results = dispatch_event(
            seeded_db,
            trigger_event="no.such.event",
            context={"status": "anything"},
        )
        assert results == []
        row = seeded_db.scalar(
            select(AuditLog).where(AuditLog.action == "handoff.unrouted")
        )
        assert row is not None
        assert row.details_json["trigger_event"] == "no.such.event"
