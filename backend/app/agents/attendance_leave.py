"""Attendance & Leave agent: deterministic validation plus optional LLM rationale.

The recommendation itself is rule-based (balance, date sanity, overlaps); the
LLM, when configured, only drafts the human-readable rationale. That keeps the
gated decision reproducible offline while still exercising structured LLM
output when a free model is available.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.agents.prompts import load_prompt
from app.audit.service import record_audit
from app.core.constants import (
    AgentName,
    ApprovalStatus,
    AttendanceStatus,
    LeaveRequestStatus,
)
from app.core.errors import LeaveNotFound, ValidationAppError
from app.llm.client import LLMClient
from app.llm.structured import try_generate_structured
from app.models.approval import Approval
from app.models.attendance import AttendanceRecord
from app.models.leave import LeaveBalance, LeaveRequest, LeaveType
from app.models.user import User
from app.orchestrator import events
from app.schemas.agent_io import LLMRationale, LeaveCheck, LeaveRecommendation


def _balance_for(
    db: Session,
    *,
    employee_id: int,
    leave_type_id: int,
    year: int,
) -> LeaveBalance | None:
    return db.scalar(
        select(LeaveBalance).where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.leave_type_id == leave_type_id,
            LeaveBalance.year == year,
        )
    )


def _has_overlap(db: Session, request: LeaveRequest) -> bool:
    return (
        db.scalar(
            select(LeaveRequest.id)
            .where(
                LeaveRequest.employee_id == request.employee_id,
                LeaveRequest.id != request.id,
                LeaveRequest.status.in_(
                    [LeaveRequestStatus.PENDING, LeaveRequestStatus.APPROVED]
                ),
                LeaveRequest.start_date <= request.end_date,
                LeaveRequest.end_date >= request.start_date,
            )
            .limit(1)
        )
        is not None
    )


class LeaveAgent(BaseAgent):
    name = AgentName.ATTENDANCE_LEAVE

    def __init__(self, db: Session, *, llm: LLMClient | None = None) -> None:
        super().__init__(db)
        self.llm = llm or LLMClient()

    def evaluate(self, request: LeaveRequest) -> LeaveRecommendation:
        leave_type = request.leave_type
        if leave_type is None:
            raise ValidationAppError(f"Leave type {request.leave_type_id} not found")

        days = Decimal(str(request.days))
        balance = _balance_for(
            self.db,
            employee_id=request.employee_id,
            leave_type_id=request.leave_type_id,
            year=request.start_date.year,
        )
        balance_before = float(balance.remaining) if balance is not None else 0.0

        checks: list[LeaveCheck] = [
            LeaveCheck(
                name="dates_valid",
                passed=request.end_date >= request.start_date,
                detail=(
                    f"{request.start_date.isoformat()} to {request.end_date.isoformat()}"
                ),
            )
        ]

        if balance is None:
            checks.append(
                LeaveCheck(
                    name="balance_present",
                    passed=not leave_type.paid,
                    detail=(
                        f"No tracked {leave_type.code} balance; "
                        + (
                            "unpaid leave is allowed"
                            if not leave_type.paid
                            else "paid leave is not available"
                        )
                    ),
                )
            )
        else:
            checks.append(
                LeaveCheck(
                    name="balance_present",
                    passed=True,
                    detail=(
                        f"{leave_type.code} remaining {float(balance.remaining):g} day(s)"
                    ),
                )
            )
            checks.append(
                LeaveCheck(
                    name="sufficient_balance",
                    passed=Decimal(str(days)) <= Decimal(str(balance.remaining)),
                    detail=(
                        f"requested {float(days):g} day(s), "
                        f"remaining {float(balance.remaining):g} day(s)"
                    ),
                )
            )

        overlap = _has_overlap(self.db, request)
        checks.append(
            LeaveCheck(
                name="no_overlap",
                passed=not overlap,
                detail=(
                    "no overlapping pending/approved request"
                    if not overlap
                    else "overlaps another pending or approved request"
                ),
            )
        )

        approved = all(check.passed for check in checks)
        recommended_status = "approved" if approved else "rejected"
        balance_after = (
            balance_before - float(days) if approved and balance is not None else balance_before
        )

        rationale, source, confidence = self._rationale(
            request=request,
            leave_type=leave_type,
            checks=checks,
            recommended_status=recommended_status,
            balance_before=balance_before,
        )

        return LeaveRecommendation(
            leave_request_id=request.id,
            employee_id=request.employee_id,
            recommended_status=recommended_status,
            days=float(days),
            leave_type_code=leave_type.code,
            balance_before=balance_before,
            balance_after=round(balance_after, 1),
            checks=checks,
            rationale=rationale,
            rationale_source=source,
            confidence=confidence,
        )

    def _rule_rationale(
        self,
        *,
        request: LeaveRequest,
        leave_type: LeaveType,
        checks: list[LeaveCheck],
        recommended_status: str,
        balance_before: float,
    ) -> str:
        failed = [check for check in checks if not check.passed]
        if recommended_status == "approved":
            return (
                f"Approve {float(request.days):g} day(s) of {leave_type.name}. "
                f"The {leave_type.code} balance is {balance_before:g} day(s) and no "
                "overlapping request was found."
            )
        reasons = "; ".join(f"{check.name}: {check.detail}" for check in failed)
        return f"Reject the request because {reasons}."

    def _rationale(
        self,
        *,
        request: LeaveRequest,
        leave_type: LeaveType,
        checks: list[LeaveCheck],
        recommended_status: str,
        balance_before: float,
    ) -> tuple[str, str, float]:
        fallback = self._rule_rationale(
            request=request,
            leave_type=leave_type,
            checks=checks,
            recommended_status=recommended_status,
            balance_before=balance_before,
        )
        facts = {
            "leave_type": leave_type.name,
            "requested_days": float(request.days),
            "start_date": request.start_date.isoformat(),
            "end_date": request.end_date.isoformat(),
            "recommended_status": recommended_status,
            "balance_before": balance_before,
            "checks": [check.model_dump() for check in checks],
        }
        result = try_generate_structured(
            self.llm,
            LLMRationale,
            system=load_prompt("attendance_leave"),
            user=(
                "Draft the rationale for this leave recommendation.\n"
                f"{facts}"
            ),
            max_tokens=400,
        )
        if result is None:
            return fallback, "rules", 0.55 if recommended_status == "approved" else 0.6
        return result.rationale, "llm", result.confidence


def _role_of(db: Session, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return user.role.value if user is not None else None


def _upsert_attendance(
    db: Session,
    *,
    employee_id: int,
    day: date,
    status: AttendanceStatus,
    note: str,
) -> None:
    record = db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.employee_id == employee_id,
            AttendanceRecord.date == day,
        )
    )
    if record is None:
        record = AttendanceRecord(
            employee_id=employee_id,
            date=day,
            status=status,
            source="leave_approval",
            notes=note,
        )
        db.add(record)
    else:
        record.status = status
        record.check_in = None
        record.check_out = None
        record.source = "leave_approval"
        record.notes = note


def _mark_attendance(db: Session, request: LeaveRequest, days: Decimal) -> int:
    """Mark approved leave on working days, starting at the request start date."""
    whole_days = int(days)
    has_half_day = days - whole_days > 0
    note = f"Approved leave request #{request.id}"
    current = request.start_date
    marked = 0

    while marked < whole_days and current <= request.end_date:
        if current.weekday() < 5:
            _upsert_attendance(
                db,
                employee_id=request.employee_id,
                day=current,
                status=AttendanceStatus.ON_LEAVE,
                note=note,
            )
            marked += 1
        current += timedelta(days=1)

    if has_half_day:
        while current <= request.end_date and current.weekday() >= 5:
            current += timedelta(days=1)
        if current <= request.end_date:
            _upsert_attendance(
                db,
                employee_id=request.employee_id,
                day=current,
                status=AttendanceStatus.HALF_DAY,
                note=note,
            )
            marked += 1

    return marked


def _apply_leave(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
    *,
    forced_decision: str | None = None,
) -> dict[str, Any]:
    """Gated side effect: update the leave request, balance and attendance.

    ``forced_decision`` is set by the rejection callback, which must record the
    rejection without ever touching the balance or attendance.
    """
    request_id = payload.get("leave_request_id")
    if request_id is None:
        raise ValidationAppError("leave_request_id is missing from the approval payload")

    request = db.get(LeaveRequest, int(request_id))
    if request is None:
        raise LeaveNotFound(f"Leave request {request_id} not found")

    explicit = str(payload.get("status", "")).lower()
    if forced_decision is not None:
        decision = forced_decision
    elif explicit in {"approved", "rejected"}:
        decision = explicit
    elif approval.status in (ApprovalStatus.APPROVED, ApprovalStatus.EDITED):
        decision = "approved"
    else:
        decision = "rejected"

    days = Decimal(str(payload.get("days", request.days)))
    if days <= 0:
        raise ValidationAppError("days must be greater than zero")

    if decision == "approved":
        # HR edits may adjust dates or the leave type before approving.
        start_date = payload.get("start_date")
        end_date = payload.get("end_date")
        if start_date:
            request.start_date = date.fromisoformat(str(start_date))
        if end_date:
            request.end_date = date.fromisoformat(str(end_date))
        if request.end_date < request.start_date:
            raise ValidationAppError("end_date must be on or after start_date")
        if payload.get("leave_type_id") is not None:
            request.leave_type_id = int(payload["leave_type_id"])

    request.days = days
    request.approver_id = approval.decided_by
    request.approval_id = approval.id
    request.status = (
        LeaveRequestStatus.APPROVED
        if decision == "approved"
        else LeaveRequestStatus.REJECTED
    )

    attendance_marked = 0
    balance_remaining: float | None = None
    if decision == "approved":
        balance = _balance_for(
            db,
            employee_id=request.employee_id,
            leave_type_id=request.leave_type_id,
            year=request.start_date.year,
        )
        leave_type = db.get(LeaveType, request.leave_type_id)
        if balance is None:
            if leave_type is not None and leave_type.paid:
                raise ValidationAppError(
                    f"No {leave_type.code} balance exists for this employee and year"
                )
        else:
            if days > Decimal(str(balance.remaining)):
                raise ValidationAppError(
                    f"Only {float(balance.remaining):g} day(s) remain; "
                    f"cannot approve {float(days):g} day(s)"
                )
            balance.used = Decimal(str(balance.used)) + days
            balance.remaining = Decimal(str(balance.remaining)) - days
            balance_remaining = float(balance.remaining)
        attendance_marked = _mark_attendance(db, request, days)

    db.flush()
    record_audit(
        db,
        action="leave.status.changed",
        actor_user_id=approval.decided_by,
        actor_role=_role_of(db, approval.decided_by),
        entity_type="leave_request",
        entity_id=request.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "approval_id": approval.id,
            "leave_request_id": request.id,
            "employee_id": request.employee_id,
            "status": decision,
            "days": float(days),
            "balance_remaining": balance_remaining,
        },
    )
    if attendance_marked:
        record_audit(
            db,
            action="attendance.updated",
            actor_user_id=approval.decided_by,
            actor_role=_role_of(db, approval.decided_by),
            entity_type="leave_request",
            entity_id=request.id,
            workflow_run_id=approval.workflow_run_id,
            details={
                "leave_request_id": request.id,
                "employee_id": request.employee_id,
                "working_days_marked": attendance_marked,
                "status": AttendanceStatus.ON_LEAVE.value,
            },
        )

    # Declarative routing: the seeded leave.approved / leave.rejected rules
    # record the Attendance & Leave agent handoff (never an LLM choice).
    from app.orchestrator.handoff import dispatch_event

    dispatch_event(
        db,
        trigger_event=events.leave_decision_event(decision),
        context={
            "status": decision,
            "leave_request_id": request.id,
            "employee_id": request.employee_id,
            "attendance_days_marked": attendance_marked,
            "approval_id": approval.id,
            "approval_status": approval.status.value,
        },
        actor_user_id=approval.decided_by,
        workflow_run_id=approval.workflow_run_id,
        entity_type="leave_request",
        entity_id=request.id,
    )

    return {
        "leave_request_id": request.id,
        "employee_id": request.employee_id,
        "status": request.status.value,
        "days": float(days),
        "balance_remaining": balance_remaining,
        "attendance_days_marked": attendance_marked,
    }


def apply_leave_decision(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Approved/edited leave decision: update balance and attendance."""
    return _apply_leave(db, approval, payload)


def apply_leave_rejection(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Rejected leave decision: mark the request rejected, nothing else."""
    return _apply_leave(db, approval, payload, forced_decision="rejected")
