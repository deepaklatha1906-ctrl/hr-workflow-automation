"""Specialist HR agents."""

from app.agents.attendance_leave import (
    LeaveAgent,
    apply_leave_decision,
    apply_leave_rejection,
)

__all__ = ["LeaveAgent", "apply_leave_decision", "apply_leave_rejection"]
