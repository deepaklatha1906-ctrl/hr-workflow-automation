"""Leave request submission and decision-gate service.

Submitting a leave request runs the Attendance & Leave agent and starts the
approval-gated workflow. Nothing here changes leave status, balances or
attendance directly: that happens only in ``apply_leave_decision`` after a
human decision, via the approval engine.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.attendance_leave import LeaveAgent
from app.approvals.engine import get_approval
from app.audit.service import record_audit
from app.core.constants import (
    ACTION_LEAVE_DECISION,
    ApprovalStatus,
    LeaveRequestStatus,
)
from app.core.errors import LeaveConflict, LeaveNotFound, ResourceNotFound, ValidationAppError
from app.models.approval import Approval
from app.models.employee import Employee
from app.models.leave import LeaveRequest, LeaveType
from app.models.workflow_run import WorkflowRun
from app.orchestrator.service import start_approval_workflow
from app.schemas.agent_io import LeaveRecommendation


@dataclass
class LeaveSubmission:
    request: LeaveRequest
    recommendation: LeaveRecommendation
    approval: Approval
    run: WorkflowRun


def inclusive_days(start_date: date, end_date: date) -> Decimal:
    if end_date < start_date:
        raise ValidationAppError("end_date must be on or after start_date")
    return Decimal((end_date - start_date).days + 1)


def _overlap_exists(
    db: Session,
    *,
    employee_id: int,
    start_date: date,
    end_date: date,
    exclude_id: int | None = None,
) -> bool:
    query = select(LeaveRequest.id).where(
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.status.in_([LeaveRequestStatus.PENDING, LeaveRequestStatus.APPROVED]),
        LeaveRequest.start_date <= end_date,
        LeaveRequest.end_date >= start_date,
    )
    if exclude_id is not None:
        query = query.where(LeaveRequest.id != exclude_id)
    return db.scalar(query.limit(1)) is not None


def _get_employee(db: Session, employee_id: int) -> Employee:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise ResourceNotFound(f"Employee {employee_id} not found")
    return employee


def _get_leave_type(db: Session, leave_type_id: int) -> LeaveType:
    leave_type = db.get(LeaveType, leave_type_id)
    if leave_type is None:
        raise ResourceNotFound(f"Leave type {leave_type_id} not found")
    if not leave_type.active:
        raise ValidationAppError(f"Leave type {leave_type.code} is not active")
    return leave_type


def _recommendation_payload(
    recommendation: LeaveRecommendation, request: LeaveRequest
) -> dict:
    return {
        **recommendation.model_dump(mode="json"),
        "leave_type_id": request.leave_type_id,
        "start_date": request.start_date.isoformat(),
        "end_date": request.end_date.isoformat(),
    }


def _start_gate(
    db: Session,
    *,
    request: LeaveRequest,
    recommendation: LeaveRecommendation,
    requested_by_user_id: int | None,
) -> LeaveSubmission:
    payload = _recommendation_payload(recommendation, request)
    run, approval = start_approval_workflow(
        db,
        workflow_type="leave_request",
        action_type=ACTION_LEAVE_DECISION,
        payload=payload,
        requested_by_agent=LeaveAgent(db).agent_name,
        entity_type="leave_request",
        entity_id=request.id,
        requested_by_user_id=requested_by_user_id,
    )

    request.approval_id = approval.id
    db.flush()
    record_audit(
        db,
        action="agent.recommendation",
        actor_user_id=requested_by_user_id,
        entity_type="leave_request",
        entity_id=request.id,
        workflow_run_id=run.id,
        details={
            "agent": LeaveAgent(db).agent_name,
            "action_type": ACTION_LEAVE_DECISION,
            "leave_request_id": request.id,
            "recommended_status": recommendation.recommended_status,
            "days": recommendation.days,
            "rationale": recommendation.rationale,
            "rationale_source": recommendation.rationale_source,
            "checks": [check.model_dump() for check in recommendation.checks],
        },
    )
    record_audit(
        db,
        action="leave.decision.opened",
        actor_user_id=requested_by_user_id,
        entity_type="leave_request",
        entity_id=request.id,
        workflow_run_id=run.id,
        details={
            "leave_request_id": request.id,
            "approval_id": approval.id,
            "recommended_status": recommendation.recommended_status,
        },
    )
    db.commit()
    db.refresh(request)
    db.refresh(approval)
    db.refresh(run)
    return LeaveSubmission(
        request=request, recommendation=recommendation, approval=approval, run=run
    )


def submit_leave_request(
    db: Session,
    *,
    employee_id: int,
    leave_type_id: int,
    start_date: date,
    end_date: date,
    reason: str,
    requested_by_user_id: int | None,
) -> LeaveSubmission:
    """Create a pending request, run the agent, and open the approval gate."""
    _get_employee(db, employee_id)
    _get_leave_type(db, leave_type_id)
    reason = reason.strip()
    if not reason:
        raise ValidationAppError("reason is required")
    days = inclusive_days(start_date, end_date)
    if _overlap_exists(
        db, employee_id=employee_id, start_date=start_date, end_date=end_date
    ):
        raise LeaveConflict(
            "This employee already has a pending or approved request overlapping "
            "the selected dates"
        )

    request = LeaveRequest(
        employee_id=employee_id,
        leave_type_id=leave_type_id,
        start_date=start_date,
        end_date=end_date,
        days=days,
        reason=reason,
        status=LeaveRequestStatus.PENDING,
    )
    db.add(request)
    db.flush()

    recommendation = LeaveAgent(db).evaluate(request)
    submission = _start_gate(
        db,
        request=request,
        recommendation=recommendation,
        requested_by_user_id=requested_by_user_id,
    )
    record_audit(
        db,
        action="leave.request.submitted",
        actor_user_id=requested_by_user_id,
        entity_type="leave_request",
        entity_id=request.id,
        workflow_run_id=submission.run.id,
        details={
            "leave_request_id": request.id,
            "employee_id": request.employee_id,
            "leave_type_id": request.leave_type_id,
            "start_date": request.start_date.isoformat(),
            "end_date": request.end_date.isoformat(),
            "days": float(request.days),
        },
    )
    db.commit()
    return submission


def open_leave_decision_gate(
    db: Session,
    *,
    leave_request_id: int,
    requested_by_user_id: int | None,
) -> LeaveSubmission:
    """Open (or reuse) the approval gate for an existing pending request.

    This never decides the request. It is used for requests that predate P3
    (for example the seeded pending rows) and is idempotent while the approval
    is still pending.
    """
    request = db.get(LeaveRequest, leave_request_id)
    if request is None:
        raise LeaveNotFound(f"Leave request {leave_request_id} not found")
    if request.status != LeaveRequestStatus.PENDING:
        raise LeaveConflict(
            f"Leave request {request.id} is already {request.status.value}"
        )

    if request.approval_id is not None:
        approval = db.get(Approval, request.approval_id)
        if approval is not None:
            if approval.status != ApprovalStatus.PENDING:
                raise LeaveConflict(
                    f"Leave request {request.id} already has a "
                    f"{approval.status.value} approval"
                )
            run = db.get(WorkflowRun, approval.workflow_run_id)
            if run is None:
                raise ResourceNotFound(
                    f"Workflow for approval {approval.id} not found"
                )
            recommendation = LeaveRecommendation.model_validate(approval.payload_json)
            return LeaveSubmission(
                request=request,
                recommendation=recommendation,
                approval=approval,
                run=run,
            )

    recommendation = LeaveAgent(db).evaluate(request)
    return _start_gate(
        db,
        request=request,
        recommendation=recommendation,
        requested_by_user_id=requested_by_user_id,
    )


def get_leave_request(db: Session, leave_request_id: int) -> LeaveRequest:
    request = db.get(LeaveRequest, leave_request_id)
    if request is None:
        raise LeaveNotFound(f"Leave request {leave_request_id} not found")
    return request


def get_approval_for_request(db: Session, approval_id: int) -> Approval:
    return get_approval(db, approval_id)
