"""Workflow run read model for the timeline UI."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import WorkflowStatus
from app.db.base import Base
from app.models.base import TimestampMixin, enum_type

if TYPE_CHECKING:
    from app.models.approval import Approval
    from app.models.user import User


class WorkflowRun(TimestampMixin, Base):
    __tablename__ = "workflow_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    workflow_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    status: Mapped[WorkflowStatus] = mapped_column(
        enum_type(WorkflowStatus, "workflow_status"),
        default=WorkflowStatus.RUNNING,
        nullable=False,
        index=True,
    )
    current_node: Mapped[str | None] = mapped_column(String(80), nullable=True)
    state_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_user_id])
    approvals: Mapped[list["Approval"]] = relationship(
        back_populates="workflow_run",
        cascade="all, delete-orphan",
    )
