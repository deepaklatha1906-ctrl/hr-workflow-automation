"""Gated employee-record changes.

Every write to an employee record opens an ``employee.record.change`` approval
first. The proposed fields are stored on the approval payload and applied only
by the approved handler.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.core.constants import (
    ACTION_EMPLOYEE_RECORD_CHANGE,
    AgentName,
    EmploymentStatus,
)
from app.core.errors import HROpsConflict, ResourceNotFound, ValidationAppError
from app.core.json import to_jsonable
from app.models.approval import Approval
from app.models.employee import Department, Employee
from app.models.workflow_run import WorkflowRun
from app.orchestrator import events
from app.orchestrator.service import start_approval_workflow

EDITABLE_FIELDS = {
    "first_name",
    "last_name",
    "email",
    "phone",
    "department_id",
    "designation",
    "manager_id",
    "date_of_joining",
    "status",
    "address",
    "emergency_contact_name",
    "emergency_contact_phone",
}
NULLABLE_FIELDS = {
    "phone",
    "manager_id",
    "address",
    "emergency_contact_name",
    "emergency_contact_phone",
}


@dataclass
class EmployeeChangeGate:
    employee: Employee
    approval: Approval
    workflow: WorkflowRun


def _get_employee(db: Session, employee_id: int) -> Employee:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise ResourceNotFound(f"Employee {employee_id} not found")
    return employee


def _validate_changes(
    db: Session,
    *,
    employee_id: int | None,
    changes: dict[str, Any],
) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for key, value in changes.items():
        if key not in EDITABLE_FIELDS:
            raise ValidationAppError(f"{key!r} is not an editable employee field")
        if value is None and key not in NULLABLE_FIELDS:
            raise ValidationAppError(f"{key} cannot be cleared")
        cleaned[key] = value

    if not cleaned:
        raise ValidationAppError("Provide at least one field to change")

    department_id = cleaned.get("department_id")
    if department_id is not None and db.get(Department, int(department_id)) is None:
        raise ResourceNotFound(f"Department {department_id} not found")

    manager_id = cleaned.get("manager_id")
    if manager_id is not None:
        if employee_id is not None and int(manager_id) == employee_id:
            raise ValidationAppError("An employee cannot manage themselves")
        if db.get(Employee, int(manager_id)) is None:
            raise ResourceNotFound(f"Manager {manager_id} not found")

    email = cleaned.get("email")
    if email is not None:
        normalised = str(email).strip().lower()
        existing = db.scalar(
            select(Employee.id).where(
                Employee.email == normalised,
                Employee.id != (employee_id or 0),
            )
        )
        if existing is not None:
            raise HROpsConflict("Another employee already uses this email address")
        cleaned["email"] = normalised

    for key in ("first_name", "last_name", "designation"):
        if key in cleaned and isinstance(cleaned[key], str):
            cleaned[key] = cleaned[key].strip()
    return cleaned


def open_employee_change_gate(
    db: Session,
    *,
    employee_id: int,
    changes: dict[str, Any],
    requested_by_user_id: int | None,
) -> EmployeeChangeGate:
    employee = _get_employee(db, employee_id)
    cleaned = _validate_changes(db, employee_id=employee.id, changes=changes)

    payload = to_jsonable(
        {
            "employee_id": employee.id,
            "employee_code": employee.employee_code,
            "changes": cleaned,
            "current": {
                key: getattr(employee, key)
                for key in cleaned
                if hasattr(employee, key)
            },
        }
    )
    run, approval = start_approval_workflow(
        db,
        workflow_type="employee_record_change",
        action_type=ACTION_EMPLOYEE_RECORD_CHANGE,
        payload=payload,
        requested_by_agent=AgentName.HR_OPERATIONS.value,
        entity_type="employee",
        entity_id=employee.id,
        requested_by_user_id=requested_by_user_id,
    )
    record_audit(
        db,
        action="employee.change_gate_opened",
        actor_user_id=requested_by_user_id,
        entity_type="employee",
        entity_id=employee.id,
        workflow_run_id=run.id,
        details={
            "employee_id": employee.id,
            "changed_fields": sorted(cleaned),
            "approval_id": approval.id,
            "thread_id": run.thread_id,
        },
    )
    db.commit()
    db.refresh(employee)
    db.refresh(approval)
    db.refresh(run)
    return EmployeeChangeGate(employee=employee, approval=approval, workflow=run)


# ---------------------------------------------------------------------------
# Approval handlers
# ---------------------------------------------------------------------------

def apply_employee_record_change(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    employee_id = payload.get("employee_id")
    if not employee_id:
        raise ValidationAppError("employee_id is missing from the approval payload")
    employee = _get_employee(db, int(employee_id))

    raw_changes = payload.get("changes") or {}
    if not isinstance(raw_changes, dict):
        raise ValidationAppError("changes must be a JSON object")
    changes = _validate_changes(db, employee_id=employee.id, changes=raw_changes)

    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for key, value in changes.items():
        before[key] = to_jsonable(getattr(employee, key))
        if key == "date_of_joining" and isinstance(value, str):
            value = date.fromisoformat(value)
        elif key == "status" and isinstance(value, str):
            value = EmploymentStatus(value)
        setattr(employee, key, value)
        after[key] = to_jsonable(getattr(employee, key))
    db.flush()

    record_audit(
        db,
        action="employee.record_changed",
        actor_user_id=approval.decided_by,
        entity_type="employee",
        entity_id=employee.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "employee_id": employee.id,
            "employee_code": employee.employee_code,
            "approval_id": approval.id,
            "changed_fields": sorted(changes),
            "before": before,
            "after": after,
        },
    )

    from app.orchestrator.handoff import dispatch_event

    dispatch_event(
        db,
        trigger_event=events.EMPLOYEE_RECORD_CHANGE,
        context={
            "status": "applied",
            "approval_id": approval.id,
            "approval_status": approval.status.value,
            "employee_id": employee.id,
            "changed_fields": sorted(changes),
        },
        actor_user_id=approval.decided_by,
        workflow_run_id=approval.workflow_run_id,
        entity_type="employee",
        entity_id=employee.id,
    )

    return {
        "status": "updated",
        "employee_id": employee.id,
        "changed_fields": sorted(changes),
    }


def apply_employee_record_change_rejection(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    employee_id = payload.get("employee_id")
    if not employee_id:
        return {"status": "rejected", "reason": "no_employee_id"}
    employee = db.get(Employee, int(employee_id))
    if employee is None:
        return {"status": "rejected", "reason": "employee_not_found"}

    record_audit(
        db,
        action="employee.record_change_rejected",
        actor_user_id=approval.decided_by,
        entity_type="employee",
        entity_id=employee.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "employee_id": employee.id,
            "approval_id": approval.id,
            "proposed_fields": sorted((payload.get("changes") or {})),
        },
    )
    return {"status": "rejected", "employee_id": employee.id}
