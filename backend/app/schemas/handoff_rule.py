"""Declarative handoff-rule schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class HandoffRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trigger_event: str
    condition_json: dict[str, Any]
    target_agent: str
    requires_approval: bool
    active: bool
    priority: int
    description: str | None = None
    created_at: datetime
    updated_at: datetime


class HandoffRuleListResponse(BaseModel):
    items: list[HandoffRuleRead]
    total: int = Field(ge=0)


class HandoffRuleUpdate(BaseModel):
    """Only the enabled flag may be changed from the UI."""

    active: bool
