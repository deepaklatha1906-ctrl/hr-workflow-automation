"""Employee Relations agent: deterministic grievance classification, RAG answers,
and HIGH-severity escalation gate.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.agents.prompts import load_prompt
from app.audit.service import record_audit
from app.core.constants import (
    ACTION_GRIEVANCE_ESCALATE,
    AgentName,
    TicketCategory,
    TicketSeverity,
    TicketStatus,
)
from app.core.errors import ResourceNotFound, ValidationAppError
from app.llm.client import LLMClient
from app.llm.structured import try_generate_structured
from app.models.approval import Approval
from app.models.employee import Employee
from app.models.ticket import Ticket
from app.models.user import User
from app.models.workflow_run import WorkflowRun
from app.orchestrator import events
from app.orchestrator.service import start_approval_workflow
from app.rag.retriever import answer_policy_question, format_citations_for_display
from app.schemas.agent_io import GrievanceClassification, PolicyAnswer


@dataclass(frozen=True)
class TriageResult:
    """Result of the ER agent's triage step."""
    ticket: Ticket
    classification: GrievanceClassification
    policy_answer: PolicyAnswer | None = None
    approval: Approval | None = None
    workflow_run: WorkflowRun | None = None


class EmployeeRelationsAgent(BaseAgent):
    """Employee Relations specialist agent.

    Responsibilities:
    - Classify incoming tickets (category, severity, routing)
    - Answer LOW-severity grievances using policy RAG with citations
    - Open the HIGH-severity escalation approval gate (never escalates directly)
    - Record all decisions in the audit log
    """

    name = AgentName.EMPLOYEE_RELATIONS

    def __init__(self, db: Session) -> None:
        super().__init__(db)
        self.llm = LLMClient()

    # ---------------------------------------------------------------------
    # Public API
    # ---------------------------------------------------------------------

    def triage_ticket(self, ticket_id: int, requested_by_user_id: int | None = None) -> TriageResult:
        """Classify a ticket and take the appropriate action.

        - LOW severity grievances → auto-answer with policy RAG
        - HIGH severity grievances → open escalation approval gate
        - MEDIUM/HELPDESK/REQUEST → assign to HR for review (status IN_PROGRESS)
        """
        ticket = self._get_ticket(ticket_id)
        if ticket.category != TicketCategory.GRIEVANCE:
            return self._handle_non_grievance(ticket, requested_by_user_id)

        classification = self.classify_grievance(ticket)

        # Update ticket with classification
        ticket.severity = classification.severity
        ticket.status = TicketStatus.IN_PROGRESS
        self.db.flush()

        record_audit(
            self.db,
            action="ticket.classified",
            actor_user_id=requested_by_user_id,
            entity_type="ticket",
            entity_id=ticket.id,
            details={
                "ticket_id": ticket.id,
                "category": classification.category,
                "severity": classification.severity,
                "reasoning": classification.reasoning,
                "confidence": classification.confidence,
            },
        )

        if classification.severity == TicketSeverity.LOW:
            return self._auto_answer_low_severity(ticket, classification, requested_by_user_id)
        elif classification.severity == TicketSeverity.HIGH:
            return self._open_escalation_gate(ticket, classification, requested_by_user_id)
        else:
            # MEDIUM: assign to HR, no auto-action
            record_audit(
                self.db,
                action="ticket.assigned_for_review",
                actor_user_id=requested_by_user_id,
                entity_type="ticket",
                entity_id=ticket.id,
                details={"ticket_id": ticket.id, "severity": "medium"},
            )
            return TriageResult(ticket=ticket, classification=classification)

    def classify_grievance(self, ticket: Ticket) -> GrievanceClassification:
        """Deterministic rule-based classification with optional LLM rationale."""
        text = f"{ticket.subject}\n{ticket.description}".lower()

        # Rule-based severity detection
        severity, confidence, reasoning = self._rule_based_severity(text)

        # Rule-based category refinement (grievance sub-type)
        category = self._rule_based_category(text)

        # Optional LLM rationale for the classification
        llm_rationale = None
        if self.llm.configured:
            llm_result = try_generate_structured(
                self.llm,
                GrievanceClassification,
                system=load_prompt("employee_relations"),
                user=(
                    f"Subject: {ticket.subject}\n"
                    f"Description: {ticket.description}\n"
                    f"Rule-based severity: {severity.value}\n"
                    f"Rule-based category: {category.value}"
                ),
                max_tokens=400,
            )
            if llm_result:
                severity = llm_result.severity
                category = llm_result.category
                confidence = llm_result.confidence
                reasoning = llm_result.reasoning
                llm_rationale = "llm"

        return GrievanceClassification(
            category=category,
            severity=severity,
            confidence=confidence,
            reasoning=reasoning,
            rationale_source=llm_rationale or "rules",
        )

    def answer_policy_question(self, query: str) -> PolicyAnswer:
        """Answer a policy question using RAG with citations."""
        result = answer_policy_question(query)
        citations = format_citations_for_display(result.citations)

        return PolicyAnswer(
            answer=result.answer,
            citations=citations,
            grounded=len(citations) > 0,
        )

    # ---------------------------------------------------------------------
    # Private helpers
    # ---------------------------------------------------------------------

    def _rule_based_severity(self, text: str) -> tuple[TicketSeverity, float, str]:
        """Deterministic severity classification from text."""
        high_keywords = [
            "harassment", "sexual harassment", "discrimination", "threat",
            "violence", "assault", "retaliation", "safety risk", "unsafe",
            "senior leader", "director", "vp", "executive", "manager abuse",
            "hostile", "abuse", "bullying", "coercion", "quid pro quo",
        ]
        medium_keywords = [
            "conflict", "disagreement", "unfair", "bias", "favoritism",
            "process", "procedure", "policy violation", "workload",
            "schedule", "manager", "supervisor", "colleague",
        ]
        low_keywords = [
            "question", "information", "policy", "how to", "where", "when",
            "clarification", "help", "guidance", "procedure",
        ]

        text_lower = text.lower()

        for kw in high_keywords:
            if kw in text_lower:
                return TicketSeverity.HIGH, 0.9, f"High-severity keyword detected: '{kw}'"

        for kw in medium_keywords:
            if kw in text_lower:
                return TicketSeverity.MEDIUM, 0.7, f"Medium-severity keyword detected: '{kw}'"

        for kw in low_keywords:
            if kw in text_lower:
                return TicketSeverity.LOW, 0.6, f"Low-severity keyword detected: '{kw}'"

        # Default to medium for unclassified grievances
        return TicketSeverity.MEDIUM, 0.5, "No specific severity keywords found; defaulting to medium"

    def _rule_based_category(self, text: str) -> TicketCategory:
        """Refine category within grievance domain."""
        # Already known to be a grievance, but could be helpdesk or request
        if any(kw in text for kw in ["question", "how to", "where", "when", "policy", "clarification"]):
            return TicketCategory.HELPDESK
        if any(kw in text for kw in ["request", "need", "want", "ask for", "approval"]):
            return TicketCategory.REQUEST
        return TicketCategory.GRIEVANCE

    def _get_ticket(self, ticket_id: int) -> Ticket:
        ticket = self.db.get(Ticket, ticket_id)
        if ticket is None:
            raise ResourceNotFound(f"Ticket {ticket_id} not found")
        return ticket

    def _handle_non_grievance(self, ticket: Ticket, user_id: int | None) -> TriageResult:
        """Handle helpdesk and request tickets (no auto-action)."""
        ticket.status = TicketStatus.IN_PROGRESS
        self.db.flush()

        classification = GrievanceClassification(
            category=ticket.category,
            severity=ticket.severity,
            confidence=1.0,
            reasoning=f"Non-grievance category: {ticket.category.value}",
            rationale_source="rules",
        )

        record_audit(
            self.db,
            action="ticket.assigned_for_review",
            actor_user_id=user_id,
            entity_type="ticket",
            entity_id=ticket.id,
            details={"ticket_id": ticket.id, "category": ticket.category.value},
        )

        return TriageResult(ticket=ticket, classification=classification)

    def _auto_answer_low_severity(
        self,
        ticket: Ticket,
        classification: GrievanceClassification,
        user_id: int | None,
    ) -> TriageResult:
        """Answer a LOW-severity grievance using policy RAG."""
        query = f"{ticket.subject}\n{ticket.description}"
        policy_answer = self.answer_policy_question(query)

        # Update ticket with answer and resolve
        ticket.resolution = policy_answer.answer
        ticket.status = TicketStatus.RESOLVED
        self.db.flush()

        record_audit(
            self.db,
            action="ticket.auto_answered",
            actor_user_id=user_id,
            entity_type="ticket",
            entity_id=ticket.id,
            details={
                "ticket_id": ticket.id,
                "query": query[:500],
                "answer_length": len(policy_answer.answer),
                "citation_count": len(policy_answer.citations),
                "grounded": policy_answer.grounded,
            },
        )

        from app.orchestrator.handoff import dispatch_event

        dispatch_event(
            self.db,
            trigger_event=events.GRIEVANCE_LOW,
            context={
                "severity": classification.severity,
                "ticket_id": ticket.id,
                "status": ticket.status.value,
                "answer_grounded": policy_answer.grounded,
            },
            actor_user_id=user_id,
            entity_type="ticket",
            entity_id=ticket.id,
        )

        return TriageResult(
            ticket=ticket,
            classification=classification,
            policy_answer=policy_answer,
        )

    def _open_escalation_gate(
        self,
        ticket: Ticket,
        classification: GrievanceClassification,
        user_id: int | None,
    ) -> TriageResult:
        """Open the grievance.escalate approval gate for HIGH-severity tickets.

        This creates an approval workflow but NEVER escalates directly.
        Escalation only happens after HR approves.
        """
        payload = {
            "ticket_id": ticket.id,
            "employee_id": ticket.employee_id,
            "subject": ticket.subject,
            "description": ticket.description,
            "severity": classification.severity,
            "classification_reasoning": classification.reasoning,
            "classification_confidence": classification.confidence,
            "requested_action": "escalate_to_hr_operations",
        }

        run, approval = start_approval_workflow(
            self.db,
            workflow_type="grievance_escalation",
            action_type=ACTION_GRIEVANCE_ESCALATE,
            payload=payload,
            requested_by_agent=self.agent_name,
            entity_type="ticket",
            entity_id=ticket.id,
            requested_by_user_id=user_id,
        )

        ticket.approval_id = approval.id
        ticket.status = TicketStatus.WAITING_APPROVAL
        self.db.flush()

        record_audit(
            self.db,
            action="grievance.escalation_gate_opened",
            actor_user_id=user_id,
            entity_type="ticket",
            entity_id=ticket.id,
            workflow_run_id=run.id,
            details={
                "ticket_id": ticket.id,
                "approval_id": approval.id,
                "severity": classification.severity,
                "thread_id": run.thread_id,
            },
        )

        return TriageResult(
            ticket=ticket,
            classification=classification,
            approval=approval,
            workflow_run=run,
        )


# ---------------------------------------------------------------------
# Handler functions for the approval engine
# ---------------------------------------------------------------------

def apply_grievance_escalation(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Apply an approved grievance escalation: hand off to HR Operations.

    This is the gated side effect that runs ONLY after HR approves.
    """
    ticket_id = payload.get("ticket_id")
    if not ticket_id:
        raise ValidationAppError("Payload missing ticket_id")

    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise ResourceNotFound(f"Ticket {ticket_id} not found")

    # Update ticket status and assign to HR Operations
    ticket.status = TicketStatus.ESCALATED
    # In P6, a handoff rule will assign to hr_operations agent
    ticket.assigned_to_user_id = approval.decided_by

    db.flush()

    record_audit(
        db,
        action="grievance.escalated",
        actor_user_id=approval.decided_by,
        actor_role="hr_admin" if approval.decided_by else None,
        entity_type="ticket",
        entity_id=ticket.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "ticket_id": ticket.id,
            "approval_id": approval.id,
            "escalated_by": approval.decided_by,
            "target_agent": "hr_operations",
        },
    )

    # Declarative routing: grievance.escalate decides the HR Operations handoff.
    from app.orchestrator.handoff import dispatch_event

    dispatch_event(
        db,
        trigger_event=events.GRIEVANCE_ESCALATE,
        context={
            "status": ticket.status.value,
            "severity": ticket.severity.value,
            "ticket_id": ticket.id,
            "approval_id": approval.id,
            "approval_status": approval.status.value,
        },
        actor_user_id=approval.decided_by,
        workflow_run_id=approval.workflow_run_id,
        entity_type="ticket",
        entity_id=ticket.id,
    )

    return {
        "status": "escalated",
        "ticket_id": ticket.id,
        "new_status": ticket.status.value,
        "assigned_to": ticket.assigned_to_user_id,
    }


def apply_grievance_escalation_rejection(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Rejection callback: mark ticket as resolved (not escalated) without side effects."""
    ticket_id = payload.get("ticket_id")
    if not ticket_id:
        return {"status": "rejected", "reason": "no_ticket_id"}

    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        return {"status": "rejected", "reason": "ticket_not_found"}

    ticket.status = TicketStatus.RESOLVED
    ticket.resolution = "Escalation rejected by HR; case closed."
    db.flush()

    record_audit(
        db,
        action="grievance.escalation_rejected",
        actor_user_id=approval.decided_by,
        entity_type="ticket",
        entity_id=ticket.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "ticket_id": ticket.id,
            "approval_id": approval.id,
            "rejected_by": approval.decided_by,
        },
    )

    return {"status": "rejected", "ticket_id": ticket.id, "resolution": ticket.resolution}