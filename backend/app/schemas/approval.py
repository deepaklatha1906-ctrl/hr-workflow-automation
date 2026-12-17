"""Approval inbox request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import ApprovalStatus


class ApprovalRead(BaseModel):
    """One human-in-the-loop approval.

    ``payload_json`` is the original agent proposal. ``edited_payload_json`` is
    the optional HR edit. ``effective_payload`` is what an approved action
    applies (the edit when present, otherwise the original proposal).
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    workflow_run_id: int
    action_type: str
    entity_type: str | None = None
    entity_id: int | None = None
    payload_json: dict[str, Any]
    edited_payload_json: dict[str, Any] | None = None
    effective_payload: dict[str, Any]
    status: ApprovalStatus
    requested_by_agent: str
    requested_by_user_id: int | None = None
    decided_by: int | None = None
    decided_at: datetime | None = None
    comment: str | None = None
    created_at: datetime
    updated_at: datetime


class ApprovalListResponse(BaseModel):
    items: list[ApprovalRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


class ApprovalDecisionRequest(BaseModel):
    """Optional comment for approve/reject decisions."""

    comment: str | None = Field(default=None, max_length=2000)


class ApprovalEditRequest(BaseModel):
    """Replacement payload supplied by HR before approving."""

    payload: dict[str, Any] = Field(min_length=1)
    comment: str | None = Field(default=None, max_length=2000)
