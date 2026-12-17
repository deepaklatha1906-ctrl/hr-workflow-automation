"""HR helpdesk tickets and grievances."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import TicketCategory, TicketSeverity, TicketStatus
from app.db.base import Base
from app.models.base import TimestampMixin, enum_type

if TYPE_CHECKING:
    from app.models.approval import Approval
    from app.models.employee import Employee
    from app.models.user import User


class Ticket(TimestampMixin, Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    category: Mapped[TicketCategory] = mapped_column(
        enum_type(TicketCategory, "ticket_category"),
        default=TicketCategory.HELPDESK,
        nullable=False,
        index=True,
    )
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[TicketSeverity] = mapped_column(
        enum_type(TicketSeverity, "ticket_severity"),
        default=TicketSeverity.LOW,
        nullable=False,
        index=True,
    )
    status: Mapped[TicketStatus] = mapped_column(
        enum_type(TicketStatus, "ticket_status"),
        default=TicketStatus.OPEN,
        nullable=False,
        index=True,
    )
    assigned_to_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    resolution: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The employee's reaction to the current status: "approved" or "disputed"
    # (validated by the API) plus an optional comment. Cleared when HR changes
    # the status, because the feedback referred to the previous status.
    employee_feedback_decision: Mapped[str | None] = mapped_column(
        String(16), nullable=True
    )
    employee_feedback: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_id: Mapped[int | None] = mapped_column(
        ForeignKey("approvals.id", ondelete="SET NULL"),
        nullable=True,
    )

    employee: Mapped["Employee"] = relationship(back_populates="tickets")
    assigned_to: Mapped["User | None"] = relationship(foreign_keys=[assigned_to_user_id])
    approval: Mapped["Approval | None"] = relationship()
