"""Ticket and grievance schemas for P4 Employee Relations."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.constants import TicketCategory, TicketSeverity, TicketStatus
from app.schemas.approval import ApprovalRead
from app.schemas.workflow import WorkflowRunRead


class TicketBase(BaseModel):
    employee_id: int = Field(ge=1)
    category: TicketCategory
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    severity: TicketSeverity = TicketSeverity.MEDIUM


class TicketCreate(TicketBase):
    pass


class TicketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    employee_name: str | None = None
    category: TicketCategory
    subject: str
    description: str
    severity: TicketSeverity
    status: TicketStatus
    assigned_to_user_id: int | None = None
    assigned_to_name: str | None = None
    resolution: str | None = None
    employee_feedback_decision: str | None = None
    employee_feedback: str | None = None
    approval_id: int | None = None
    created_at: datetime
    updated_at: datetime


class TicketListResponse(BaseModel):
    items: list[TicketRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


class TicketStatusUpdate(BaseModel):
    """HR correction of a ticket's status."""

    status: TicketStatus


class TicketFeedbackCreate(BaseModel):
    """The employee's reaction to the current ticket status."""

    decision: Literal["approved", "disputed"]
    comment: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _require_comment_when_disputed(self) -> "TicketFeedbackCreate":
        if self.decision == "disputed" and not (self.comment or "").strip():
            raise ValueError("comment is required when disputing a status")
        return self


class TicketClassifyRequest(BaseModel):
    """Optional override for manual classification (HR can correct)."""
    category: TicketCategory | None = None
    severity: TicketSeverity | None = None


class TicketClassifyResponse(BaseModel):
    ticket: TicketRead
    classification: "GrievanceClassification"  # Forward ref from agent_io


class TicketEscalateRequest(BaseModel):
    """Request to open the escalation gate (for HIGH severity only)."""
    comment: str | None = Field(default=None, max_length=2000)


class TicketEscalateResponse(BaseModel):
    ticket: TicketRead
    approval: ApprovalRead
    workflow: WorkflowRunRead


class PolicyAskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2000)


class PolicyAskResponse(BaseModel):
    answer: str
    citations: list["CitationRef"]
    grounded: bool
    query: str
    top_k: int


# Import for forward references
from app.schemas.agent_io import GrievanceClassification, CitationRef

TicketClassifyResponse.model_rebuild()
PolicyAskResponse.model_rebuild()