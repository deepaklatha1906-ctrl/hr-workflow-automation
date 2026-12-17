"""P4 Employee Relations integration tests: RAG, classification, tickets, escalation gate."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.employee_relations import EmployeeRelationsAgent
from app.core.constants import (
    ACTION_GRIEVANCE_ESCALATE,
    TicketCategory,
    TicketSeverity,
    TicketStatus,
)
from app.models.approval import Approval
from app.models.employee import Employee
from app.models.ticket import Ticket
from app.models.workflow_run import WorkflowRun
from app.rag.ingest import ingest_policy_pdfs
from app.rag.retriever import answer_policy_question
from tests.conftest import ADMIN_EMAIL, ADMIN_PASSWORD


def _headers(client, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD) -> dict[str, str]:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def _isolated_policy_store(tmp_path_factory: pytest.TempPathFactory):
    """Point the RAG pipeline at a throwaway Chroma directory for the session."""
    from app.core.config import get_settings

    settings = get_settings()
    original_dir = settings.chroma_dir
    original_collection = settings.rag_collection
    settings.chroma_dir = str(tmp_path_factory.mktemp("chroma"))
    settings.rag_collection = "hr_policies"
    try:
        yield settings
    finally:
        settings.chroma_dir = original_dir
        settings.rag_collection = original_collection


@pytest.fixture(scope="session")
def _policy_index(_isolated_policy_store) -> None:
    """Ingest the generated policy PDFs once for the whole test session."""
    result = ingest_policy_pdfs(reset=True)
    assert result.documents_processed >= 5, f"Expected 5 policy PDFs: {result.errors}"
    assert result.chunks_created > 0
    assert not result.errors, f"Ingestion errors: {result.errors}"


@pytest.fixture()
def seeded_policies(_policy_index: None) -> None:
    """Ensure the session policy index exists for a test."""
    return None


class TestPolicyRAG:
    """Tests for policy RAG ingestion and Q&A."""

    def test_ingestion_creates_chunks(self, seeded_db: Session, seeded_policies: None) -> None:
        from app.rag.chroma_client import collection_info

        info = collection_info()
        assert info["count"] > 0
        assert info["name"] == "hr_policies"

    def test_policy_question_casual_leave(self, seeded_db: Session, seeded_policies: None) -> None:
        result = answer_policy_question("How many casual leave days per year?")
        assert result.grounded is True
        assert len(result.citations) > 0
        assert "12" in result.answer or "twelve" in result.answer.lower()

    def test_policy_question_earned_leave_notice(self, seeded_db: Session, seeded_policies: None) -> None:
        result = answer_policy_question("What is the notice period for earned leave?")
        assert result.grounded is True
        assert len(result.citations) > 0
        assert "7" in result.answer or "14" in result.answer

    def test_policy_question_sick_leave_certificate(self, seeded_db: Session, seeded_policies: None) -> None:
        result = answer_policy_question("When is a medical certificate required for sick leave?")
        assert result.grounded is True
        assert len(result.citations) > 0
        assert "2" in result.answer or "two" in result.answer.lower()

    def test_policy_question_grievance_severity(self, seeded_db: Session, seeded_policies: None) -> None:
        result = answer_policy_question("What is a high severity grievance?")
        assert result.grounded is True
        assert len(result.citations) > 0
        assert any("harassment" in c.text.lower() or "discrimination" in c.text.lower() for c in result.citations)

    def test_policy_question_unknown(self, seeded_db: Session, seeded_policies: None) -> None:
        result = answer_policy_question("What is the weather on Mars?")
        assert result.grounded is False
        assert "could not find" in result.answer.lower() or "no relevant" in result.answer.lower()


class TestEmployeeRelationsAgent:
    """Tests for the Employee Relations agent classification and triage."""

    def test_classify_low_severity_policy_question(self, seeded_db: Session, seeded_policies: None) -> None:
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
        ticket = Ticket(
            employee_id=employee.id,
            category=TicketCategory.GRIEVANCE,
            subject="Question about casual leave policy",
            description="How many casual leave days do I get per year?",
            severity=TicketSeverity.LOW,
            status=TicketStatus.OPEN,
        )
        seeded_db.add(ticket)
        seeded_db.commit()

        agent = EmployeeRelationsAgent(seeded_db)
        classification = agent.classify_grievance(ticket)

        assert classification.severity == TicketSeverity.LOW
        assert classification.category == TicketCategory.HELPDESK
        assert classification.confidence > 0

    def test_classify_high_severity_harassment(self, seeded_db: Session, seeded_policies: None) -> None:
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
        ticket = Ticket(
            employee_id=employee.id,
            category=TicketCategory.GRIEVANCE,
            subject="Sexual harassment by manager",
            description="My manager made unwanted advances and threatened my job.",
            severity=TicketSeverity.LOW,  # Will be reclassified
            status=TicketStatus.OPEN,
        )
        seeded_db.add(ticket)
        seeded_db.commit()

        agent = EmployeeRelationsAgent(seeded_db)
        classification = agent.classify_grievance(ticket)

        assert classification.severity == TicketSeverity.HIGH
        assert classification.confidence >= 0.8

    def test_classify_medium_severity_conflict(self, seeded_db: Session, seeded_policies: None) -> None:
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
        ticket = Ticket(
            employee_id=employee.id,
            category=TicketCategory.GRIEVANCE,
            subject="Conflict with colleague",
            description="Repeated disagreement with a teammate about project approach.",
            severity=TicketSeverity.LOW,
            status=TicketStatus.OPEN,
        )
        seeded_db.add(ticket)
        seeded_db.commit()

        agent = EmployeeRelationsAgent(seeded_db)
        classification = agent.classify_grievance(ticket)

        assert classification.severity == TicketSeverity.MEDIUM

    def test_triage_low_severity_auto_answers(self, seeded_db: Session, seeded_policies: None) -> None:
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
        ticket = Ticket(
            employee_id=employee.id,
            category=TicketCategory.GRIEVANCE,
            subject="Casual leave balance question",
            description="What is my casual leave entitlement?",
            severity=TicketSeverity.LOW,
            status=TicketStatus.OPEN,
        )
        seeded_db.add(ticket)
        seeded_db.commit()

        agent = EmployeeRelationsAgent(seeded_db)
        result = agent.triage_ticket(ticket.id, requested_by_user_id=employee.id)

        assert result.ticket.status == TicketStatus.RESOLVED
        assert result.ticket.resolution is not None
        assert result.policy_answer is not None
        assert result.policy_answer.grounded is True

    def test_triage_high_severity_opens_gate(self, seeded_db: Session, seeded_policies: None) -> None:
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
        ticket = Ticket(
            employee_id=employee.id,
            category=TicketCategory.GRIEVANCE,
            subject="Harassment complaint",
            description="I am being harassed by my supervisor with threats.",
            severity=TicketSeverity.HIGH,
            status=TicketStatus.OPEN,
        )
        seeded_db.add(ticket)
        seeded_db.commit()

        agent = EmployeeRelationsAgent(seeded_db)
        result = agent.triage_ticket(ticket.id, requested_by_user_id=employee.id)

        assert result.ticket.status == TicketStatus.WAITING_APPROVAL
        assert result.ticket.approval_id is not None
        assert result.approval is not None
        assert result.approval.action_type == ACTION_GRIEVANCE_ESCALATE
        assert result.workflow_run is not None
        assert result.workflow_run.status.value == "waiting_approval"

    def test_triage_medium_severity_assigns_for_review(self, seeded_db: Session, seeded_policies: None) -> None:
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
        ticket = Ticket(
            employee_id=employee.id,
            category=TicketCategory.GRIEVANCE,
            subject="Workload concern",
            description="I have too much work and need help prioritizing.",
            severity=TicketSeverity.MEDIUM,
            status=TicketStatus.OPEN,
        )
        seeded_db.add(ticket)
        seeded_db.commit()

        agent = EmployeeRelationsAgent(seeded_db)
        result = agent.triage_ticket(ticket.id, requested_by_user_id=employee.id)

        assert result.ticket.status == TicketStatus.IN_PROGRESS
        assert result.ticket.approval_id is None


class TestTicketAPI:
    """API tests for ticket endpoints."""

    def test_create_ticket(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))

        response = client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "employee_id": employee.id,
                "category": "grievance",
                "subject": "Test grievance",
                "description": "This is a test grievance description.",
                "severity": "low",
            },
        )
        assert response.status_code == 201, response.text
        data = response.json()
        assert data["subject"] == "Test grievance"
        assert data["status"] == "open"
        assert data["category"] == "grievance"

    def test_list_tickets(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        response = client.get("/api/v1/tickets", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data

    def test_classify_low_severity_ticket(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))

        # Create a LOW severity grievance
        create_resp = client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "employee_id": employee.id,
                "category": "grievance",
                "subject": "Question about sick leave policy",
                "description": "When do I need a medical certificate?",
                "severity": "low",
            },
        )
        assert create_resp.status_code == 201
        ticket_id = create_resp.json()["id"]

        # Classify it
        classify_resp = client.post(f"/api/v1/tickets/{ticket_id}/classify", headers=headers, json={})
        assert classify_resp.status_code == 200, classify_resp.text
        data = classify_resp.json()
        assert data["ticket"]["status"] == "resolved"
        assert data["ticket"]["resolution"] is not None
        assert data["classification"]["severity"] == "low"

    def test_classify_high_severity_opens_gate(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))

        # Create a HIGH severity grievance
        create_resp = client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "employee_id": employee.id,
                "category": "grievance",
                "subject": "Discrimination complaint",
                "description": "I am being discriminated against based on gender.",
                "severity": "high",
            },
        )
        assert create_resp.status_code == 201
        ticket_id = create_resp.json()["id"]

        # Classify it - should open escalation gate
        classify_resp = client.post(f"/api/v1/tickets/{ticket_id}/classify", headers=headers, json={})
        assert classify_resp.status_code == 200, classify_resp.text
        data = classify_resp.json()
        assert data["ticket"]["status"] == "waiting_approval"
        assert data["ticket"]["approval_id"] is not None

    def test_escalate_endpoint_reopens_gate(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))

        # Create and classify as HIGH
        create_resp = client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "employee_id": employee.id,
                "category": "grievance",
                "subject": "Harassment escalation",
                "description": "Manager is threatening me.",
                "severity": "high",
            },
        )
        ticket_id = create_resp.json()["id"]

        classify_resp = client.post(f"/api/v1/tickets/{ticket_id}/classify", headers=headers, json={})
        assert classify_resp.status_code == 200
        approval_id_1 = classify_resp.json()["ticket"]["approval_id"]

        # Reject the approval
        client.post(f"/api/v1/approvals/{approval_id_1}/reject", headers=headers, json={"comment": "Not warranted"})

        # Ticket should be resolved, not waiting_approval
        seeded_db.expire_all()
        ticket = seeded_db.get(Ticket, ticket_id)
        assert ticket.status == TicketStatus.RESOLVED

        # Now call escalate endpoint explicitly
        escalate_resp = client.post(f"/api/v1/tickets/{ticket_id}/escalate", headers=headers, json={})
        assert escalate_resp.status_code == 200, escalate_resp.text
        data = escalate_resp.json()
        assert data["ticket"]["status"] == "waiting_approval"
        assert data["ticket"]["approval_id"] != approval_id_1  # New approval


class TestPolicyAskAPI:
    """API tests for the policy Q&A endpoint."""

    def test_ask_policy_endpoint(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        response = client.post(
            "/api/v1/policies/ask",
            headers=headers,
            json={"question": "How many casual leave days per year?"},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert "answer" in data
        assert "citations" in data
        assert data["grounded"] is True
        assert len(data["citations"]) > 0

    def test_ask_policy_unknown_question(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        response = client.post(
            "/api/v1/policies/ask",
            headers=headers,
            json={"question": "What is the meaning of life?"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["grounded"] is False


class TestGrievanceEscalationGate:
    """Tests for the grievance.escalate approval gate."""

    def test_approve_escalation_changes_status(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))

        # Create HIGH severity ticket
        create_resp = client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "employee_id": employee.id,
                "category": "grievance",
                "subject": "Serious harassment",
                "description": "Manager threatened me physically.",
                "severity": "high",
            },
        )
        ticket_id = create_resp.json()["id"]

        # Classify to open gate
        classify_resp = client.post(f"/api/v1/tickets/{ticket_id}/classify", headers=headers, json={})
        approval_id = classify_resp.json()["ticket"]["approval_id"]
        seeded_db.expire_all()
        approval = seeded_db.get(Approval, approval_id)
        thread_id = seeded_db.get(WorkflowRun, approval.workflow_run_id).thread_id

        # Approve the escalation
        approve_resp = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            headers=headers,
            json={"comment": "Escalation warranted"},
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["status"] == "approved"

        # Check ticket status
        seeded_db.expire_all()
        ticket = seeded_db.get(Ticket, ticket_id)
        assert ticket.status == TicketStatus.ESCALATED
        assert ticket.assigned_to_user_id is not None

        # Check workflow completed
        timeline_resp = client.get(f"/api/v1/workflows/{thread_id}", headers=headers)
        assert timeline_resp.status_code == 200
        assert timeline_resp.json()["run"]["status"] == "completed"

    def test_reject_escalation_resolves_ticket(self, client, seeded_db: Session, seeded_policies: None) -> None:
        headers = _headers(client)
        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))

        create_resp = client.post(
            "/api/v1/tickets",
            headers=headers,
            json={
                "employee_id": employee.id,
                "category": "grievance",
                "subject": "False harassment claim",
                "description": "Employee made unfounded accusations.",
                "severity": "high",
            },
        )
        ticket_id = create_resp.json()["id"]

        classify_resp = client.post(f"/api/v1/tickets/{ticket_id}/classify", headers=headers, json={})
        approval_id = classify_resp.json()["ticket"]["approval_id"]
        seeded_db.expire_all()
        approval = seeded_db.get(Approval, approval_id)
        thread_id = seeded_db.get(WorkflowRun, approval.workflow_run_id).thread_id

        # Reject the escalation
        reject_resp = client.post(
            f"/api/v1/approvals/{approval_id}/reject",
            headers=headers,
            json={"comment": "Insufficient evidence"},
        )
        assert reject_resp.status_code == 200
        assert reject_resp.json()["status"] == "rejected"

        # Ticket should be resolved, not escalated
        seeded_db.expire_all()
        ticket = seeded_db.get(Ticket, ticket_id)
        assert ticket.status == TicketStatus.RESOLVED
        assert "rejected" in (ticket.resolution or "").lower()

        # Workflow should complete
        timeline_resp = client.get(f"/api/v1/workflows/{thread_id}", headers=headers)
        assert timeline_resp.status_code == 200
        assert timeline_resp.json()["run"]["status"] == "completed"

    def test_no_escalation_without_approval(self, client, seeded_db: Session, seeded_policies: None) -> None:
        """Verify escalation never happens without approval (gating test)."""
        from app.approvals.engine import execute_gated_action
        from app.agents.employee_relations import apply_grievance_escalation
        from app.core.errors import ApprovalError

        employee = seeded_db.scalar(select(Employee).where(Employee.email == ADMIN_EMAIL))
        ticket = Ticket(
            employee_id=employee.id,
            category=TicketCategory.GRIEVANCE,
            subject="Test escalation",
            description="Test",
            severity=TicketSeverity.HIGH,
            status=TicketStatus.OPEN,
        )
        seeded_db.add(ticket)
        seeded_db.commit()

        # Try to execute gated action without approval
        with pytest.raises(ApprovalError):
            execute_gated_action(
                seeded_db,
                approval_id=99999,  # Non-existent
                action_type=ACTION_GRIEVANCE_ESCALATE,
                handler=apply_grievance_escalation,
            )

        # Verify ticket status unchanged
        seeded_db.expire_all()
        ticket = seeded_db.get(Ticket, ticket.id)
        assert ticket.status == TicketStatus.OPEN