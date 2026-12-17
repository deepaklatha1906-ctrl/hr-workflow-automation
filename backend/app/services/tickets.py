"""Ticket service layer for Employee Relations (P4).

Encapsulates ticket CRUD, classification/triage, and escalation gate logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.agents.employee_relations import EmployeeRelationsAgent
from app.core.constants import TicketCategory, TicketSeverity, TicketStatus
from app.core.errors import ResourceNotFound, ValidationAppError
from app.models.employee import Employee
from app.models.ticket import Ticket
from app.models.user import User
from app.models.workflow_run import WorkflowRun
from app.schemas.agent_io import GrievanceClassification


@dataclass
class TriageResult:
    ticket: Ticket
    classification: GrievanceClassification
    policy_answer: Any | None = None
    approval: Any | None = None
    workflow_run: WorkflowRun | None = None


def _get_employee(db: Session, employee_id: int) -> Employee:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise ResourceNotFound(f"Employee {employee_id} not found")
    return employee


def create_ticket(
    db: Session,
    *,
    employee_id: int,
    category: TicketCategory,
    subject: str,
    description: str,
    severity: TicketSeverity,
    requested_by_user_id: int | None,
) -> Ticket:
    """Create a new ticket and record the audit event."""
    _get_employee(db, employee_id)

    ticket = Ticket(
        employee_id=employee_id,
        category=category,
        subject=subject.strip(),
        description=description.strip(),
        severity=severity,
        status=TicketStatus.OPEN,
    )
    db.add(ticket)
    db.flush()

    from app.audit.service import record_audit
    record_audit(
        db,
        action="ticket.created",
        actor_user_id=requested_by_user_id,
        entity_type="ticket",
        entity_id=ticket.id,
        details={
            "ticket_id": ticket.id,
            "employee_id": employee_id,
            "category": category.value,
            "severity": severity.value,
            "subject": subject[:200],
        },
    )
    db.commit()
    db.refresh(ticket)
    return ticket


def get_ticket(db: Session, ticket_id: int) -> Ticket:
    ticket = db.get(Ticket, ticket_id, options=[selectinload(Ticket.employee), selectinload(Ticket.assigned_to)])
    if ticket is None:
        raise ResourceNotFound(f"Ticket {ticket_id} not found")
    return ticket


def list_tickets(
    db: Session,
    *,
    employee_id: int | None = None,
    category: TicketCategory | None = None,
    severity: TicketSeverity | None = None,
    status: TicketStatus | None = None,
    assigned_to_user_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
) -> "TicketListResponse":
    from app.schemas.ticket import TicketListResponse, TicketRead

    filters = []
    if employee_id is not None:
        filters.append(Ticket.employee_id == employee_id)
    if category is not None:
        filters.append(Ticket.category == category)
    if severity is not None:
        filters.append(Ticket.severity == severity)
    if status is not None:
        filters.append(Ticket.status == status)
    if assigned_to_user_id is not None:
        filters.append(Ticket.assigned_to_user_id == assigned_to_user_id)

    total = db.scalar(select(func.count()).select_from(Ticket).where(*filters)) or 0
    rows = db.scalars(
        select(Ticket)
        .where(*filters)
        .options(selectinload(Ticket.employee), selectinload(Ticket.assigned_to))
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    def _read(row: Ticket) -> TicketRead:
        data = TicketRead.model_validate(row)
        data.employee_name = row.employee.full_name if row.employee is not None else None
        if row.assigned_to is not None:
            data.assigned_to_name = row.assigned_to.full_name
        return data

    return TicketListResponse(
        items=[_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def triage_ticket(
    db: Session,
    ticket_id: int,
    *,
    requested_by_user_id: int | None,
    override: dict[str, Any] | None = None,
) -> TriageResult:
    """Run the Employee Relations agent's triage on a ticket.

    If override is provided, the agent will use those values instead of
    its own classification (allows HR to correct).
    """
    agent = EmployeeRelationsAgent(db)
    ticket = get_ticket(db, ticket_id)

    if override:
        # Apply manual override
        if "category" in override:
            ticket.category = override["category"]
        if "severity" in override:
            ticket.severity = override["severity"]
        db.flush()

        classification = GrievanceClassification(
            category=ticket.category,
            severity=ticket.severity,
            confidence=1.0,
            reasoning="Manual override by HR",
            rationale_source="manual",
        )

        from app.audit.service import record_audit
        record_audit(
            db,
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
                "override": True,
            },
        )

        if classification.severity == TicketSeverity.LOW:
            return agent._auto_answer_low_severity(ticket, classification, requested_by_user_id)
        elif classification.severity == TicketSeverity.HIGH:
            return agent._open_escalation_gate(ticket, classification, requested_by_user_id)
        else:
            ticket.status = TicketStatus.IN_PROGRESS
            db.flush()
            return TriageResult(ticket=ticket, classification=classification)

    return agent.triage_ticket(ticket_id, requested_by_user_id)


def escalate_ticket(
    db: Session,
    ticket_id: int,
    *,
    requested_by_user_id: int | None,
) -> TriageResult:
    """Explicitly open the escalation gate for a HIGH-severity ticket.

    This is used when HR wants to force escalation or re-open the gate.
    The ticket must already be classified as HIGH severity.
    """
    agent = EmployeeRelationsAgent(db)
    ticket = get_ticket(db, ticket_id)

    if ticket.severity != TicketSeverity.HIGH:
        raise ValidationAppError(
            f"Ticket {ticket_id} is not HIGH severity (current: {ticket.severity.value}); "
            "escalation gate only available for HIGH severity grievances"
        )

    if ticket.status == TicketStatus.WAITING_APPROVAL and ticket.approval_id:
        # Reuse existing pending approval
        from app.approvals.engine import get_approval
        from app.core.constants import ApprovalStatus

        approval = get_approval(db, ticket.approval_id)
        if approval.status == ApprovalStatus.PENDING:
            run = db.get(WorkflowRun, approval.workflow_run_id)
            classification = GrievanceClassification(
                category=ticket.category,
                severity=ticket.severity,
                confidence=1.0,
                reasoning="Reusing existing escalation gate",
                rationale_source="rules",
            )
            return TriageResult(
                ticket=ticket,
                classification=classification,
                approval=approval,
                workflow_run=run,
            )

    # Create new classification and open gate
    classification = GrievanceClassification(
        category=ticket.category,
        severity=ticket.severity,
        confidence=1.0,
        reasoning="Explicit escalation requested by HR",
        rationale_source="rules",
    )

    return agent._open_escalation_gate(ticket, classification, requested_by_user_id)


def update_ticket_status(
    db: Session,
    *,
    ticket_id: int,
    status: TicketStatus,
    actor_user_id: int | None,
) -> Ticket:
    """HR correction of a ticket status; the employee sees it immediately.

    Any employee feedback referred to the previous status, so it is cleared
    whenever the status actually changes.
    """
    ticket = get_ticket(db, ticket_id)
    previous = ticket.status
    if previous == status:
        return ticket

    feedback_cleared = ticket.employee_feedback_decision is not None
    ticket.status = status
    ticket.employee_feedback_decision = None
    ticket.employee_feedback = None
    db.flush()

    from app.audit.service import record_audit

    record_audit(
        db,
        action="ticket.status.changed",
        actor_user_id=actor_user_id,
        entity_type="ticket",
        entity_id=ticket.id,
        details={
            "ticket_id": ticket.id,
            "from": previous.value,
            "to": status.value,
            "employee_feedback_cleared": feedback_cleared,
        },
    )
    db.commit()
    db.refresh(ticket)
    return ticket


def record_ticket_feedback(
    db: Session,
    *,
    ticket_id: int,
    employee_id: int,
    decision: str,
    comment: str | None,
    actor_user_id: int | None,
) -> Ticket:
    """The employee approves or disputes the current status of their ticket."""
    ticket = get_ticket(db, ticket_id)
    if ticket.employee_id != employee_id:
        raise ResourceNotFound(f"Ticket {ticket_id} not found")

    ticket.employee_feedback_decision = decision
    ticket.employee_feedback = (comment or "").strip() or None
    db.flush()

    from app.audit.service import record_audit

    record_audit(
        db,
        action="ticket.feedback.recorded",
        actor_user_id=actor_user_id,
        entity_type="ticket",
        entity_id=ticket.id,
        details={
            "ticket_id": ticket.id,
            "employee_id": employee_id,
            "decision": decision,
            "status": ticket.status.value,
            "comment": (ticket.employee_feedback or "")[:500],
        },
    )
    db.commit()
    db.refresh(ticket)
    return ticket