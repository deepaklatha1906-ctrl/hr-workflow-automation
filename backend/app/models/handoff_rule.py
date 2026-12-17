"""Declarative cross-agent handoff rules (no LLM routing)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.models.base import TimestampMixin


class HandoffRule(TimestampMixin, Base):
    __tablename__ = "handoff_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    trigger_event: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    condition_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    target_agent: Mapped[str] = mapped_column(String(64), nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    priority: Mapped[int] = mapped_column(default=100, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
