"""Import every model so SQLAlchemy and Alembic see the full metadata."""

from app.models.approval import Approval
from app.models.attendance import AttendanceRecord
from app.models.audit_log import AuditLog
from app.models.document import Document
from app.models.employee import Department, Employee
from app.models.handoff_rule import HandoffRule
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType
from app.models.onboarding import OnboardingChecklist, OnboardingTask
from app.models.recruitment import Application, Candidate, Interview, Job, Offer
from app.models.ticket import Ticket
from app.models.user import User
from app.models.workflow_run import WorkflowRun

__all__ = [
    "Application",
    "Approval",
    "AttendanceRecord",
    "AuditLog",
    "Candidate",
    "Department",
    "Document",
    "Employee",
    "HandoffRule",
    "Interview",
    "Job",
    "LeaveBalance",
    "LeaveRequest",
    "LeaveType",
    "Offer",
    "OnboardingChecklist",
    "OnboardingTask",
    "Ticket",
    "User",
    "WorkflowRun",
]
