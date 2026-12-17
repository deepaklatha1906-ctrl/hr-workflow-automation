"""Audit trail read schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: int | None = None
    actor_role: str | None = None
    action: str
    entity_type: str | None = None
    entity_id: int | None = None
    workflow_run_id: int | None = None
    details_json: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: datetime


class AuditListResponse(BaseModel):
    items: list[AuditLogRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
