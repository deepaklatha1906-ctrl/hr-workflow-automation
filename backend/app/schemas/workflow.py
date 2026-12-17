"""Workflow run and timeline response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import WorkflowStatus
from app.schemas.approval import ApprovalRead


class WorkflowRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    thread_id: str
    workflow_type: str
    status: WorkflowStatus
    current_node: str | None = None
    state_json: dict[str, Any] | None = None
    completed_at: datetime | None = None
    created_by_user_id: int | None = None
    created_at: datetime
    updated_at: datetime


class WorkflowEventRead(BaseModel):
    """A masked audit event belonging to this workflow."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    action: str
    actor_user_id: int | None = None
    actor_role: str | None = None
    entity_type: str | None = None
    entity_id: int | None = None
    details_json: dict[str, Any] | None = None
    created_at: datetime


class WorkflowTimelineResponse(BaseModel):
    run: WorkflowRunRead
    approvals: list[ApprovalRead] = Field(default_factory=list)
    events: list[WorkflowEventRead] = Field(default_factory=list)
