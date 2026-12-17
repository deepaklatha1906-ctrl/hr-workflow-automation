"""Leave types, balances and requests."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Date,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import LeaveRequestStatus
from app.db.base import Base
from app.models.base import TimestampMixin, enum_type

if TYPE_CHECKING:
    from app.models.approval import Approval
    from app.models.employee import Employee
    from app.models.user import User


class LeaveType(TimestampMixin, Base):
    __tablename__ = "leave_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(20), unique=True, index=True, nullable=False)
    annual_quota: Mapped[int] = mapped_column(default=0, nullable=False)
    paid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    balances: Mapped[list["LeaveBalance"]] = relationship(back_populates="leave_type")
    requests: Mapped[list["LeaveRequest"]] = relationship(back_populates="leave_type")


class LeaveBalance(TimestampMixin, Base):
    __tablename__ = "leave_balances"
    __table_args__ = (
        UniqueConstraint(
            "employee_id",
            "leave_type_id",
            "year",
            name="uq_leave_balances_employee_type_year",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    leave_type_id: Mapped[int] = mapped_column(
        ForeignKey("leave_types.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    year: Mapped[int] = mapped_column(index=True, nullable=False)
    entitled: Mapped[Decimal] = mapped_column(Numeric(6, 1), default=0, nullable=False)
    used: Mapped[Decimal] = mapped_column(Numeric(6, 1), default=0, nullable=False)
    remaining: Mapped[Decimal] = mapped_column(Numeric(6, 1), default=0, nullable=False)

    employee: Mapped["Employee"] = relationship(back_populates="leave_balances")
    leave_type: Mapped["LeaveType"] = relationship(back_populates="balances")


class LeaveRequest(TimestampMixin, Base):
    __tablename__ = "leave_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    leave_type_id: Mapped[int] = mapped_column(
        ForeignKey("leave_types.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    days: Mapped[Decimal] = mapped_column(Numeric(5, 1), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[LeaveRequestStatus] = mapped_column(
        enum_type(LeaveRequestStatus, "leave_request_status"),
        default=LeaveRequestStatus.PENDING,
        nullable=False,
        index=True,
    )
    approver_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    approval_id: Mapped[int | None] = mapped_column(
        ForeignKey("approvals.id", ondelete="SET NULL"),
        nullable=True,
    )

    employee: Mapped["Employee"] = relationship(
        back_populates="leave_requests",
        foreign_keys=[employee_id],
    )
    leave_type: Mapped["LeaveType"] = relationship(back_populates="requests")
    approver: Mapped["User | None"] = relationship(foreign_keys=[approver_id])
    approval: Mapped["Approval | None"] = relationship()
