"""HR Operations agent: employee records, documents and onboarding.

This agent is deliberately deterministic. Human approval is mandatory for every
employee-record or document change, so the agent's job is to validate the
proposal, open the correct approval gate and leave the actual write to the
approval handler. Onboarding task updates are non-gated operational work, but
still audited. An LLM is never consulted for these actions.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.core.constants import AgentName, OnboardingStatus
from app.models.onboarding import OnboardingChecklist, OnboardingTask
from app.services.documents import (
    DocumentGate,
    create_document,
    open_document_change,
)
from app.services.employees import EmployeeChangeGate, open_employee_change_gate
from app.services.onboarding import create_checklist, update_task

# Human-readable explanation of why each HR Operations action is gated. The API
# and UI use the same text, so the rule is not buried in a single endpoint.
GATE_POLICY = {
    "document.change": (
        "Uploading a document or a new version never activates it. HR must "
        "approve the pending version; approval archives the previous active "
        "version and activates the new one."
    ),
    "employee.record.change": (
        "Employee-record edits are stored on the approval payload and applied "
        "only after HR approves the change."
    ),
}


class HROpsAgent(BaseAgent):
    """Specialist agent for the HR Operations slice."""

    name = AgentName.HR_OPERATIONS

    def __init__(self, db: Session) -> None:
        super().__init__(db)

    # ------------------------------------------------------------------
    # Documents (always gated)
    # ------------------------------------------------------------------

    def upload_document(
        self,
        *,
        employee_id: int,
        doc_type: str,
        title: str,
        notes: str | None,
        file_bytes: bytes | None,
        filename: str | None,
        requested_by_user_id: int | None,
    ) -> DocumentGate:
        """Store a pending document version and open ``document.change``."""
        return create_document(
            self.db,
            employee_id=employee_id,
            doc_type=doc_type,
            title=title,
            notes=notes,
            file_bytes=file_bytes,
            filename=filename,
            requested_by_user_id=requested_by_user_id,
        )

    def revise_document(
        self,
        *,
        document_id: int,
        title: str | None,
        notes: str | None,
        file_bytes: bytes | None,
        filename: str | None,
        requested_by_user_id: int | None,
    ) -> DocumentGate:
        """Store a pending replacement version and open ``document.change``."""
        return open_document_change(
            self.db,
            document_id=document_id,
            title=title,
            notes=notes,
            file_bytes=file_bytes,
            filename=filename,
            requested_by_user_id=requested_by_user_id,
        )

    # ------------------------------------------------------------------
    # Employee records (always gated)
    # ------------------------------------------------------------------

    def propose_employee_change(
        self,
        *,
        employee_id: int,
        changes: dict[str, Any],
        requested_by_user_id: int | None,
    ) -> EmployeeChangeGate:
        """Validate a record edit and open ``employee.record.change``."""
        return open_employee_change_gate(
            self.db,
            employee_id=employee_id,
            changes=changes,
            requested_by_user_id=requested_by_user_id,
        )

    # ------------------------------------------------------------------
    # Onboarding (operational, audited)
    # ------------------------------------------------------------------

    def start_onboarding(
        self,
        *,
        employee_id: int,
        start_date: date,
        actor_user_id: int | None,
        tasks: list[dict[str, Any]] | None = None,
    ) -> OnboardingChecklist:
        """Create the default onboarding checklist for a new employee."""
        return create_checklist(
            self.db,
            employee_id=employee_id,
            start_date=start_date,
            actor_user_id=actor_user_id,
            tasks=tasks,
        )

    def complete_task(
        self,
        *,
        task_id: int,
        status: OnboardingStatus,
        actor_user_id: int | None,
    ) -> OnboardingTask:
        """Update a task; completion of the last task fires the handoff rule."""
        return update_task(
            self.db,
            task_id=task_id,
            status=status,
            actor_user_id=actor_user_id,
        )

    # ------------------------------------------------------------------
    # Explainability
    # ------------------------------------------------------------------

    @staticmethod
    def gate_policy(action: str) -> str | None:
        """Return the human-readable policy for a gated HR Operations action."""
        return GATE_POLICY.get(action)
