"""Application-level errors mapped to HTTP responses by the FastAPI app.

Using one small hierarchy keeps the approval, workflow and API layers aligned:
services raise a typed error with an HTTP status, and ``main.py`` renders the
standard ``{"detail": "..."}`` body. No business rule depends on FastAPI.
"""

from __future__ import annotations


class AppError(Exception):
    """Base class for expected application errors."""

    status_code: int = 400

    def __init__(self, detail: str, *, status_code: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        if status_code is not None:
            self.status_code = status_code


class ValidationAppError(AppError):
    """Invalid input that is not already caught by Pydantic."""

    status_code = 422


class ResourceNotFound(AppError):
    """A requested business record does not exist."""

    status_code = 404


class LeaveError(AppError):
    """Base class for leave-domain conflicts."""

    status_code = 409


class LeaveNotFound(LeaveError):
    status_code = 404


class LeaveConflict(LeaveError):
    """A leave request is not in a state that allows the operation."""

    status_code = 409


class RecruitmentError(AppError):
    """Base class for recruitment-domain conflicts."""

    status_code = 409


class RecruitmentConflict(RecruitmentError):
    """A job, application, interview or offer is not in an allowed state."""

    status_code = 409


class HROpsError(AppError):
    """Base class for HR Operations conflicts."""

    status_code = 409


class HROpsConflict(HROpsError):
    """A document, onboarding or employee record is not in an allowed state."""

    status_code = 409


class ApprovalError(AppError):
    """Base class for approval state-machine violations."""

    status_code = 409


class ApprovalNotFound(ApprovalError):
    status_code = 404


class ApprovalConflict(ApprovalError):
    """The approval is not in a state that allows the requested transition."""

    status_code = 409


class ApprovalRequired(ApprovalError):
    """A gated side effect was attempted without a non-pending approval."""

    status_code = 409


class WorkflowError(AppError):
    """Base class for workflow/orchestrator errors."""

    status_code = 409


class WorkflowNotFound(WorkflowError):
    status_code = 404


class WorkflowConflict(WorkflowError):
    status_code = 409


class WorkflowExecutionError(WorkflowError):
    """An unexpected failure while starting or resuming a graph."""

    status_code = 500
