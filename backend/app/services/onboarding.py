"""Onboarding checklists and the offer-accepted onboarding handoff."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.audit.service import record_audit
from app.core.constants import (
    AgentName,
    ApplicationStatus,
    EmploymentStatus,
    OnboardingStatus,
)
from app.core.errors import ResourceNotFound, ValidationAppError
from app.models.employee import Employee
from app.models.leave import LeaveBalance, LeaveType
from app.models.onboarding import OnboardingChecklist, OnboardingTask
from app.models.recruitment import Application, Candidate, Job, Offer
from app.orchestrator import events
from app.schemas.onboarding import (
    OnboardingChecklistListResponse,
    OnboardingChecklistRead,
    OnboardingTaskRead,
)

DEFAULT_ONBOARDING_TASKS: tuple[tuple[str, str], ...] = (
    ("Sign employment contract", "HR"),
    ("Allocate laptop and access", "IT"),
    ("Payroll and bank setup", "Finance"),
    ("Acknowledge HR policies", "Employee"),
)

_TERMINAL = {OnboardingStatus.COMPLETED}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def checklist_read(checklist: OnboardingChecklist) -> OnboardingChecklistRead:
    data = OnboardingChecklistRead.model_validate(checklist)
    if checklist.employee is not None:
        data.employee_name = checklist.employee.full_name
        data.employee_code = checklist.employee.employee_code
    data.tasks = [
        OnboardingTaskRead.model_validate(task)
        for task in sorted(checklist.tasks, key=lambda row: (row.id or 0))
    ]
    return data


def get_checklist(db: Session, checklist_id: int) -> OnboardingChecklist:
    checklist = db.scalar(
        select(OnboardingChecklist)
        .where(OnboardingChecklist.id == checklist_id)
        .options(
            selectinload(OnboardingChecklist.tasks),
            selectinload(OnboardingChecklist.employee),
        )
    )
    if checklist is None:
        raise ResourceNotFound(f"Onboarding checklist {checklist_id} not found")
    return checklist


def list_checklists(
    db: Session,
    *,
    employee_id: int | None = None,
    status: OnboardingStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> OnboardingChecklistListResponse:
    filters = []
    if employee_id is not None:
        filters.append(OnboardingChecklist.employee_id == employee_id)
    if status is not None:
        filters.append(OnboardingChecklist.status == status)

    total = (
        db.scalar(select(func.count()).select_from(OnboardingChecklist).where(*filters))
        or 0
    )
    rows = db.scalars(
        select(OnboardingChecklist)
        .where(*filters)
        .options(
            selectinload(OnboardingChecklist.tasks),
            selectinload(OnboardingChecklist.employee),
        )
        .order_by(OnboardingChecklist.created_at.desc(), OnboardingChecklist.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return OnboardingChecklistListResponse(
        items=[checklist_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def create_checklist(
    db: Session,
    *,
    employee_id: int,
    start_date: date,
    actor_user_id: int | None,
    tasks: list[dict[str, Any]] | None = None,
) -> OnboardingChecklist:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise ResourceNotFound(f"Employee {employee_id} not found")
    if db.scalar(
        select(OnboardingChecklist.id).where(
            OnboardingChecklist.employee_id == employee_id
        )
    ):
        raise ValidationAppError(
            f"Employee {employee_id} already has an onboarding checklist"
        )

    checklist = OnboardingChecklist(
        employee_id=employee_id,
        start_date=start_date,
        status=OnboardingStatus.IN_PROGRESS,
    )
    db.add(checklist)
    db.flush()

    task_specs = tasks or [
        {"title": title, "owner": owner} for title, owner in DEFAULT_ONBOARDING_TASKS
    ]
    for spec in task_specs:
        db.add(
            OnboardingTask(
                checklist_id=checklist.id,
                title=spec["title"],
                owner=spec.get("owner") or "HR",
                due_date=spec.get("due_date"),
                status=OnboardingStatus.NOT_STARTED,
            )
        )
    db.flush()

    record_audit(
        db,
        action="onboarding.checklist_created",
        actor_user_id=actor_user_id,
        entity_type="onboarding_checklist",
        entity_id=checklist.id,
        details={
            "checklist_id": checklist.id,
            "employee_id": employee_id,
            "start_date": start_date.isoformat(),
            "task_count": len(task_specs),
        },
    )
    db.commit()
    return get_checklist(db, checklist.id)


def update_task(
    db: Session,
    *,
    task_id: int,
    status: OnboardingStatus,
    actor_user_id: int | None,
) -> OnboardingTask:
    task = db.get(OnboardingTask, task_id)
    if task is None:
        raise ResourceNotFound(f"Onboarding task {task_id} not found")
    checklist = db.get(OnboardingChecklist, task.checklist_id)
    if checklist is None:  # pragma: no cover - FK guarantees it exists
        raise ResourceNotFound(f"Onboarding checklist {task.checklist_id} not found")

    previous = task.status
    task.status = status
    task.completed_at = _utcnow() if status == OnboardingStatus.COMPLETED else None
    db.flush()

    record_audit(
        db,
        action="onboarding.task_updated",
        actor_user_id=actor_user_id,
        entity_type="onboarding_task",
        entity_id=task.id,
        details={
            "task_id": task.id,
            "checklist_id": checklist.id,
            "employee_id": checklist.employee_id,
            "previous_status": previous.value,
            "new_status": status.value,
        },
    )

    if checklist.status not in _TERMINAL:
        tasks = db.scalars(
            select(OnboardingTask).where(OnboardingTask.checklist_id == checklist.id)
        ).all()
        all_complete = bool(tasks) and all(
            row.status == OnboardingStatus.COMPLETED for row in tasks
        )
        if all_complete:
            checklist.status = OnboardingStatus.COMPLETED
            checklist.completed_at = _utcnow()
            db.flush()
            record_audit(
                db,
                action="onboarding.completed",
                actor_user_id=actor_user_id,
                entity_type="onboarding_checklist",
                entity_id=checklist.id,
                details={
                    "checklist_id": checklist.id,
                    "employee_id": checklist.employee_id,
                    "status": checklist.status.value,
                },
            )
            # Declarative routing: the seeded onboarding.completed rule decides
            # that HR Operations creates the new hire's leave balance.
            from app.orchestrator.handoff import dispatch_event

            dispatch_event(
                db,
                trigger_event=events.ONBOARDING_COMPLETED,
                context={
                    "status": checklist.status.value,
                    "employee_id": checklist.employee_id,
                    "checklist_id": checklist.id,
                },
                actor_user_id=actor_user_id,
                entity_type="onboarding_checklist",
                entity_id=checklist.id,
            )
        elif checklist.status == OnboardingStatus.NOT_STARTED:
            checklist.status = OnboardingStatus.IN_PROGRESS
            db.flush()

    db.commit()
    db.refresh(task)
    return task


# ---------------------------------------------------------------------------
# Handoff actions (called only by the declarative rule dispatcher)
# ---------------------------------------------------------------------------

def _next_employee_code(db: Session) -> str:
    codes = db.scalars(
        select(Employee.employee_code).where(Employee.employee_code.like("EMP-%"))
    ).all()
    highest = 0
    for code in codes:
        suffix = code.removeprefix("EMP-")
        if suffix.isdigit():
            highest = max(highest, int(suffix))
    return f"EMP-{highest + 1:04d}"


def _split_name(full_name: str) -> tuple[str, str]:
    parts = [part for part in (full_name or "").strip().split() if part]
    if not parts:
        return "New", "Hire"
    if len(parts) == 1:
        return parts[0], "Hire"
    return " ".join(parts[:-1]), parts[-1]


def ensure_onboarding_from_offer(db: Session, context: dict[str, Any]) -> dict[str, Any]:
    """Offer-accepted handoff: create the employee row and onboarding checklist."""
    offer_id = context.get("offer_id")
    application_id = context.get("application_id")
    if not application_id and not offer_id:
        raise ValidationAppError(
            "offer.accepted handoff requires offer_id or application_id"
        )

    offer = db.get(Offer, int(offer_id)) if offer_id else None
    application = db.get(Application, int(application_id)) if application_id else None
    if application is None and offer is not None:
        application = db.get(Application, offer.application_id)
    if application is None:
        raise ResourceNotFound("Offer application not found")
    if offer is None:
        offer = db.scalar(select(Offer).where(Offer.application_id == application.id))

    candidate = db.get(Candidate, application.candidate_id)
    job = db.get(Job, application.job_id)
    if candidate is None:  # pragma: no cover - FK guarantees it exists
        raise ResourceNotFound(f"Candidate {application.candidate_id} not found")
    if job is None:  # pragma: no cover - FK guarantees it exists
        raise ResourceNotFound(f"Job {application.job_id} not found")

    employee = db.scalar(select(Employee).where(Employee.email == candidate.email))
    created_employee = False
    if employee is None:
        first_name, last_name = _split_name(candidate.full_name)
        employee = Employee(
            employee_code=_next_employee_code(db),
            first_name=first_name,
            last_name=last_name,
            email=candidate.email,
            phone=candidate.phone,
            department_id=job.department_id,
            designation=job.title,
            date_of_joining=offer.joining_date if offer else date.today(),
            status=EmploymentStatus.PROBATION,
        )
        db.add(employee)
        db.flush()
        created_employee = True
        record_audit(
            db,
            action="employee.created_from_offer",
            entity_type="employee",
            entity_id=employee.id,
            details={
                "employee_id": employee.id,
                "employee_code": employee.employee_code,
                "candidate_id": candidate.id,
                "application_id": application.id,
                "offer_id": offer.id if offer else None,
                "department_id": job.department_id,
                "designation": job.title,
            },
        )

    application.status = ApplicationStatus.HIRED
    db.flush()

    checklist = db.scalar(
        select(OnboardingChecklist).where(
            OnboardingChecklist.employee_id == employee.id
        )
    )
    created_checklist = False
    if checklist is None:
        checklist = OnboardingChecklist(
            employee_id=employee.id,
            start_date=offer.joining_date if offer else date.today(),
            status=OnboardingStatus.IN_PROGRESS,
        )
        db.add(checklist)
        db.flush()
        for title, owner in DEFAULT_ONBOARDING_TASKS:
            db.add(
                OnboardingTask(
                    checklist_id=checklist.id,
                    title=title,
                    owner=owner,
                    due_date=(offer.joining_date if offer else date.today()),
                    status=OnboardingStatus.NOT_STARTED,
                )
            )
        db.flush()
        created_checklist = True
        record_audit(
            db,
            action="onboarding.checklist_created",
            entity_type="onboarding_checklist",
            entity_id=checklist.id,
            details={
                "checklist_id": checklist.id,
                "employee_id": employee.id,
                "start_date": checklist.start_date.isoformat(),
                "task_count": len(DEFAULT_ONBOARDING_TASKS),
                "source": "offer.accepted",
            },
        )

    return {
        "employee_id": employee.id,
        "employee_code": employee.employee_code,
        "checklist_id": checklist.id,
        "created_employee": created_employee,
        "created_checklist": created_checklist,
    }


def initialise_leave_balances(
    db: Session,
    context: dict[str, Any],
) -> dict[str, Any]:
    """Onboarding-completed handoff: grant the year's paid leave balances."""
    employee_id = context.get("employee_id")
    if not employee_id:
        raise ValidationAppError("onboarding.completed requires employee_id")
    employee = db.get(Employee, int(employee_id))
    if employee is None:
        raise ResourceNotFound(f"Employee {employee_id} not found")

    year = int(context.get("year") or date.today().year)
    leave_types = db.scalars(
        select(LeaveType).where(LeaveType.active.is_(True), LeaveType.paid.is_(True))
    ).all()

    created = 0
    for leave_type in leave_types:
        existing = db.scalar(
            select(LeaveBalance.id).where(
                LeaveBalance.employee_id == employee.id,
                LeaveBalance.leave_type_id == leave_type.id,
                LeaveBalance.year == year,
            )
        )
        if existing is not None:
            continue
        db.add(
            LeaveBalance(
                employee_id=employee.id,
                leave_type_id=leave_type.id,
                year=year,
                entitled=Decimal(leave_type.annual_quota),
                used=Decimal(0),
                remaining=Decimal(leave_type.annual_quota),
            )
        )
        created += 1
    db.flush()

    if created:
        record_audit(
            db,
            action="leave.balance.initialized",
            entity_type="employee",
            entity_id=employee.id,
            details={
                "employee_id": employee.id,
                "year": year,
                "balances_created": created,
                "source": "onboarding.completed",
                "target_agent": AgentName.HR_OPERATIONS.value,
            },
        )

    return {
        "employee_id": employee.id,
        "year": year,
        "balances_created": created,
    }
