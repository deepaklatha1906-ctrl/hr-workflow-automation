"""Dashboard summary response."""

from __future__ import annotations

from pydantic import BaseModel


class DashboardSummary(BaseModel):
    employees: int
    departments: int
    pending_approvals: int
    open_tickets: int
    active_workflows: int
