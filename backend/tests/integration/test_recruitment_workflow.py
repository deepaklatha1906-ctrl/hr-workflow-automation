"""P5 Recruitment integration tests: screening, interviews, offers and the send gate."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.engine import ApprovalRequired, execute_gated_action
from app.core.constants import (
    ACTION_OFFER_SEND,
    ApplicationStatus,
    OfferStatus,
    WorkflowStatus,
)
from app.models.approval import Approval
from app.models.audit_log import AuditLog
from app.models.recruitment import Application, Candidate, Interview, Job, Offer
from app.models.workflow_run import WorkflowRun
from tests.conftest import (
    ADMIN_EMAIL,
    ADMIN_PASSWORD,
    EMPLOYEE_EMAIL,
    EMPLOYEE_PASSWORD,
    HR_EMAIL,
    HR_PASSWORD,
)

STRONG_RESUME = """Priya Sharma
Senior Backend Engineer

Backend engineer with 6 years of experience building Python and FastAPI
services. Led a team of four and delivered a payments platform.

Skills: Python, FastAPI, SQL, PostgreSQL, Docker, AWS, Git, REST APIs.
Communication with stakeholders and written documentation.

Education
B.Tech in Computer Science
"""

WEAK_RESUME = """Sam Lee
Aspiring artist.

Interests: painting, travel and photography.
Diploma in Fine Arts.
"""

JOB_DESCRIPTION = "Build and operate the HR platform's backend services."
JOB_REQUIREMENTS = "4+ years of experience with Python, FastAPI, SQL and Docker."
JOINING_DATE = date(2027, 1, 11)


def _headers(client, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(autouse=True)
def isolated_resume_dir(tmp_path, monkeypatch) -> str:
    """Keep uploaded resume text out of the real backend data directory."""
    from app.core.config import get_settings

    target = tmp_path / "resumes"
    target.mkdir()
    monkeypatch.setattr(get_settings(), "resume_dir", str(target))
    return str(target)


def _create_job(client, headers: dict[str, str], seeded_db: Session) -> dict:
    department_id = seeded_db.scalar(select(Job.department_id)) or 1
    response = client.post(
        "/api/v1/recruitment/jobs",
        headers=headers,
        json={
            "title": "Backend Engineer",
            "department_id": department_id,
            "description": JOB_DESCRIPTION,
            "requirements": JOB_REQUIREMENTS,
            "openings": 2,
            "status": "open",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _create_candidate(
    client,
    headers: dict[str, str],
    *,
    job_id: int,
    email: str,
    resume: str = STRONG_RESUME,
    name: str = "Priya Sharma",
) -> dict:
    response = client.post(
        "/api/v1/recruitment/candidates",
        headers=headers,
        data={
            "full_name": name,
            "email": email,
            "job_id": str(job_id),
            "source": "referral",
            "resume_text": resume,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _screen(client, headers: dict[str, str], candidate_id: int, job_id: int) -> dict:
    response = client.post(
        f"/api/v1/recruitment/candidates/{candidate_id}/screen",
        headers=headers,
        json={"job_id": job_id},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _draft_offer(
    client,
    headers: dict[str, str],
    application_id: int,
    *,
    ctc: float = 1_800_000.0,
) -> dict:
    response = client.post(
        f"/api/v1/recruitment/offers/{application_id}/draft",
        headers=headers,
        json={"ctc": ctc, "joining_date": JOINING_DATE.isoformat()},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _send_offer(client, headers: dict[str, str], offer_id: int) -> dict:
    response = client.post(
        f"/api/v1/recruitment/offers/{offer_id}/send",
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


class TestJobsAndCandidates:
    """Job, candidate and resume-upload endpoints."""

    def test_create_and_list_jobs(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)

        assert job["title"] == "Backend Engineer"
        assert job["status"] == "open"
        assert job["openings"] == 2

        listing = client.get("/api/v1/recruitment/jobs", headers=headers)
        assert listing.status_code == 200, listing.text
        payload = listing.json()
        assert payload["total"] >= 1
        assert any(item["id"] == job["id"] for item in payload["items"])

    def test_create_candidate_with_resume_text(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="priya@example.com"
        )

        assert created["candidate"]["full_name"] == "Priya Sharma"
        assert created["candidate"]["resume_path"]
        assert created["application"]["job_id"] == job["id"]
        assert created["application"]["status"] == "applied"

        listing = client.get("/api/v1/recruitment/candidates", headers=headers)
        assert listing.status_code == 200
        assert any(
            item["id"] == created["candidate"]["id"] for item in listing.json()["items"]
        )

    def test_create_candidate_with_pdf_upload(self, client, seeded_db: Session) -> None:
        from io import BytesIO

        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas

        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)

        buffer = BytesIO()
        pdf = canvas.Canvas(buffer, pagesize=A4)
        y = 800
        for line in STRONG_RESUME.splitlines():
            pdf.drawString(40, y, line)
            y -= 16
        pdf.showPage()
        pdf.save()

        response = client.post(
            "/api/v1/recruitment/candidates",
            headers=headers,
            data={
                "full_name": "Priya Sharma",
                "email": "priya.pdf@example.com",
                "job_id": str(job["id"]),
            },
            files={
                "resume_file": (
                    "priya.pdf",
                    buffer.getvalue(),
                    "application/pdf",
                )
            },
        )
        assert response.status_code == 201, response.text
        assert response.json()["candidate"]["resume_path"]

    def test_duplicate_candidate_email_conflicts(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        _create_candidate(client, headers, job_id=job["id"], email="dup@example.com")

        response = client.post(
            "/api/v1/recruitment/candidates",
            headers=headers,
            data={
                "full_name": "Someone Else",
                "email": "dup@example.com",
                "job_id": str(job["id"]),
                "resume_text": STRONG_RESUME,
            },
        )
        assert response.status_code == 409

    def test_candidate_requires_resume(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)

        response = client.post(
            "/api/v1/recruitment/candidates",
            headers=headers,
            data={
                "full_name": "No Resume",
                "email": "noresume@example.com",
                "job_id": str(job["id"]),
            },
        )
        assert response.status_code == 422


class TestScreening:
    """Deterministic rubric screening through the API."""

    def test_screen_returns_validated_structured_result(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="screen@example.com"
        )

        data = _screen(client, headers, created["candidate"]["id"], job["id"])
        screening = data["screening"]

        assert screening["application_id"] == created["application"]["id"]
        assert screening["candidate_id"] == created["candidate"]["id"]
        assert screening["job_id"] == job["id"]
        assert 0 <= screening["score"] <= 100
        assert screening["recommendation"] in {"shortlist", "review", "reject"}
        assert screening["recommendation"] == "shortlist"
        assert screening["rationale_source"] == "rules"
        assert screening["matched_skills"]
        assert set(screening["breakdown"]) == {
            "skills_match",
            "experience",
            "education",
            "communication",
        }
        assert data["application"]["status"] == "shortlisted"
        assert data["application"]["ai_score"] == screening["score"]

    def test_screen_weak_resume_rejects(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client,
            headers,
            job_id=job["id"],
            email="weak@example.com",
            resume=WEAK_RESUME,
            name="Sam Lee",
        )

        data = _screen(client, headers, created["candidate"]["id"], job["id"])
        assert data["screening"]["recommendation"] == "reject"
        assert data["application"]["status"] == "rejected"

    def test_screen_unknown_job_returns_404(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="wrongjob@example.com"
        )

        response = client.post(
            f"/api/v1/recruitment/candidates/{created['candidate']['id']}/screen",
            headers=headers,
            json={"job_id": job["id"] + 999},
        )
        assert response.status_code == 404


class TestInterviews:
    """Interview scheduling for a candidate application."""

    def test_schedule_interview(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="interview@example.com"
        )
        _screen(client, headers, created["candidate"]["id"], job["id"])

        scheduled_at = datetime.now(timezone.utc) + timedelta(days=3)
        response = client.post(
            f"/api/v1/recruitment/candidates/{created['candidate']['id']}/interviews",
            headers=headers,
            json={
                "job_id": job["id"],
                "scheduled_at": scheduled_at.isoformat(),
                "mode": "video",
                "interviewer_name": "Aarav Mehta",
            },
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["application_id"] == created["application"]["id"]
        assert data["candidate_id"] == created["candidate"]["id"]
        assert data["job_id"] == job["id"]
        assert data["status"] == "scheduled"
        assert data["mode"] == "video"

        seeded_db.expire_all()
        application = seeded_db.get(Application, created["application"]["id"])
        assert application.status == ApplicationStatus.INTERVIEW
        assert seeded_db.scalar(
            select(Interview.id).where(Interview.application_id == application.id)
        )

    def test_invalid_interview_mode_returns_422(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="badmode@example.com"
        )

        response = client.post(
            f"/api/v1/recruitment/candidates/{created['candidate']['id']}/interviews",
            headers=headers,
            json={
                "job_id": job["id"],
                "scheduled_at": datetime.now(timezone.utc).isoformat(),
                "mode": "telepathy",
                "interviewer_name": "Aarav Mehta",
            },
        )
        assert response.status_code == 422


class TestOfferDraft:
    """Draft offers are automatic and editable until they are sent."""

    def test_draft_creates_then_updates_offer(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="offer@example.com"
        )
        application_id = created["application"]["id"]

        first = _draft_offer(client, headers, application_id, ctc=1_800_000.0)
        assert first["status"] == "draft"
        assert first["application_id"] == application_id
        assert first["candidate_name"] == "Priya Sharma"
        assert "Priya Sharma" in first["draft_text"]
        assert "18.00 LPA" in first["draft_text"]

        second = _draft_offer(client, headers, application_id, ctc=2_100_000.0)
        assert second["id"] == first["id"]
        assert second["ctc"] == 2_100_000.0
        assert "21.00 LPA" in second["draft_text"]

        seeded_db.expire_all()
        assert seeded_db.scalar(
            select(Offer.id).where(Offer.application_id == application_id)
        ) == first["id"]

        listing = client.get("/api/v1/recruitment/offers", headers=headers)
        assert listing.status_code == 200, listing.text
        payload = listing.json()
        assert payload["total"] >= 1
        assert any(
            item["id"] == first["id"] and item["application_id"] == application_id
            for item in payload["items"]
        )

    def test_draft_unknown_application_returns_404(self, client) -> None:
        headers = _headers(client)
        response = client.post(
            "/api/v1/recruitment/offers/999999/draft",
            headers=headers,
            json={"ctc": 1_000_000, "joining_date": JOINING_DATE.isoformat()},
        )
        assert response.status_code == 404


class TestOfferSendGate:
    """The send-offer gate: no offer leaves the system without HR approval."""

    def test_send_opens_gate_without_sending(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="gate@example.com"
        )
        offer = _draft_offer(client, headers, created["application"]["id"])

        gate = _send_offer(client, headers, offer["id"])
        assert gate["offer"]["status"] == "pending_approval"
        assert gate["approval"]["status"] == "pending"
        assert gate["approval"]["action_type"] == ACTION_OFFER_SEND
        assert gate["workflow"]["status"] == "waiting_approval"

        seeded_db.expire_all()
        stored = seeded_db.get(Offer, offer["id"])
        assert stored.status == OfferStatus.PENDING_APPROVAL
        assert stored.approval_id == gate["approval"]["id"]
        assert seeded_db.scalar(
            select(AuditLog.id).where(AuditLog.action == "offer.sent")
        ) is None

    def test_pending_approval_cannot_be_applied(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="pending@example.com"
        )
        offer = _draft_offer(client, headers, created["application"]["id"])
        gate = _send_offer(client, headers, offer["id"])

        with pytest.raises(ApprovalRequired):
            execute_gated_action(
                seeded_db,
                approval_id=gate["approval"]["id"],
                action_type=ACTION_OFFER_SEND,
            )

        seeded_db.expire_all()
        assert seeded_db.get(Offer, offer["id"]).status == OfferStatus.PENDING_APPROVAL

    def test_send_reuses_the_pending_approval(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="reuse@example.com"
        )
        offer = _draft_offer(client, headers, created["application"]["id"])

        first = _send_offer(client, headers, offer["id"])
        second = _send_offer(client, headers, offer["id"])
        assert first["approval"]["id"] == second["approval"]["id"]
        assert first["workflow"]["thread_id"] == second["workflow"]["thread_id"]

    def test_approve_sends_offer(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="approve@example.com"
        )
        offer = _draft_offer(client, headers, created["application"]["id"])
        gate = _send_offer(client, headers, offer["id"])
        approval_id = gate["approval"]["id"]

        seeded_db.expire_all()
        approval = seeded_db.get(Approval, approval_id)
        thread_id = seeded_db.get(WorkflowRun, approval.workflow_run_id).thread_id

        response = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            headers=_headers(client, HR_EMAIL, HR_PASSWORD),
            json={"comment": "Compensation approved"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "approved"

        seeded_db.expire_all()
        stored = seeded_db.get(Offer, offer["id"])
        assert stored.status == OfferStatus.SENT
        assert stored.approval_id == approval_id
        application = seeded_db.get(Application, created["application"]["id"])
        assert application.status == ApplicationStatus.OFFER

        assert seeded_db.scalar(
            select(AuditLog.id).where(
                AuditLog.action == "offer.sent",
                AuditLog.entity_id == offer["id"],
            )
        )
        assert seeded_db.scalar(
            select(AuditLog.id).where(
                AuditLog.action == "approval.applied",
                AuditLog.workflow_run_id == approval.workflow_run_id,
            )
        )

        timeline = client.get(f"/api/v1/workflows/{thread_id}", headers=headers)
        assert timeline.status_code == 200
        assert timeline.json()["run"]["status"] == WorkflowStatus.COMPLETED.value

    def test_reject_closes_offer_without_sending(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="reject@example.com"
        )
        offer = _draft_offer(client, headers, created["application"]["id"])
        gate = _send_offer(client, headers, offer["id"])
        approval_id = gate["approval"]["id"]

        seeded_db.expire_all()
        approval = seeded_db.get(Approval, approval_id)
        thread_id = seeded_db.get(WorkflowRun, approval.workflow_run_id).thread_id

        response = client.post(
            f"/api/v1/approvals/{approval_id}/reject",
            headers=headers,
            json={"comment": "Band too high"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "rejected"

        seeded_db.expire_all()
        stored = seeded_db.get(Offer, offer["id"])
        assert stored.status == OfferStatus.REJECTED
        application = seeded_db.get(Application, created["application"]["id"])
        assert application.status == ApplicationStatus.REJECTED

        assert seeded_db.scalar(
            select(AuditLog.id).where(
                AuditLog.action == "offer.sent",
                AuditLog.entity_id == offer["id"],
            )
        ) is None
        assert seeded_db.scalar(
            select(AuditLog.id).where(AuditLog.action == "offer.send_rejected")
        )

        timeline = client.get(f"/api/v1/workflows/{thread_id}", headers=headers)
        assert timeline.status_code == 200
        assert timeline.json()["run"]["status"] == WorkflowStatus.COMPLETED.value

    def test_sent_offer_cannot_be_sent_again(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        created = _create_candidate(
            client, headers, job_id=job["id"], email="sent@example.com"
        )
        offer = _draft_offer(client, headers, created["application"]["id"])
        gate = _send_offer(client, headers, offer["id"])

        client.post(
            f"/api/v1/approvals/{gate['approval']['id']}/approve",
            headers=headers,
            json={},
        )

        response = client.post(
            f"/api/v1/recruitment/offers/{offer['id']}/send",
            headers=headers,
        )
        assert response.status_code == 409


class TestRecruitmentAuth:
    """Recruitment endpoints require authentication."""

    def test_list_jobs_requires_token(self, client) -> None:
        response = client.get("/api/v1/recruitment/jobs")
        assert response.status_code == 401


class TestJobStatusUpdate:
    """HR can open or close a manpower request; the change is audited."""

    def test_hr_closes_and_reopens_a_job(self, client, seeded_db: Session) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)
        assert job["status"] == "open"

        closed = client.patch(
            f"/api/v1/recruitment/jobs/{job['id']}",
            headers=headers,
            json={"status": "closed"},
        )
        assert closed.status_code == 200, closed.text
        assert closed.json()["status"] == "closed"

        entry = seeded_db.scalar(
            select(AuditLog)
            .where(AuditLog.action == "job.status.changed")
            .order_by(AuditLog.id.desc())
        )
        assert entry is not None
        assert entry.details_json is not None
        assert entry.details_json["job_id"] == job["id"]
        assert entry.details_json["from"] == "open"
        assert entry.details_json["to"] == "closed"

        reopened = client.patch(
            f"/api/v1/recruitment/jobs/{job['id']}",
            headers=headers,
            json={"status": "open"},
        )
        assert reopened.status_code == 200, reopened.text
        assert reopened.json()["status"] == "open"

        # A no-op update returns the job without another audit row.
        count_before = (
            seeded_db.query(AuditLog)
            .filter(AuditLog.action == "job.status.changed")
            .count()
        )
        noop = client.patch(
            f"/api/v1/recruitment/jobs/{job['id']}",
            headers=headers,
            json={"status": "open"},
        )
        assert noop.status_code == 200
        count_after = (
            seeded_db.query(AuditLog)
            .filter(AuditLog.action == "job.status.changed")
            .count()
        )
        assert count_after == count_before

    def test_employee_and_invalid_status_are_rejected(
        self, client, seeded_db: Session
    ) -> None:
        headers = _headers(client)
        job = _create_job(client, headers, seeded_db)

        employee_headers = _headers(client, EMPLOYEE_EMAIL, EMPLOYEE_PASSWORD)
        denied = client.patch(
            f"/api/v1/recruitment/jobs/{job['id']}",
            headers=employee_headers,
            json={"status": "closed"},
        )
        assert denied.status_code == 403

        invalid = client.patch(
            f"/api/v1/recruitment/jobs/{job['id']}",
            headers=headers,
            json={"status": "archived"},
        )
        assert invalid.status_code == 422

        missing = client.patch(
            "/api/v1/recruitment/jobs/9999",
            headers=headers,
            json={"status": "closed"},
        )
        assert missing.status_code == 404
