"""Start and resume approval-gated workflows.

The service owns the transaction boundary around a graph invocation: the
workflow run is committed before the graph starts (so a failure leaves a
diagnosable row), and the final state is committed after the graph returns.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any
from uuid import uuid4

from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.policies import is_gated_action
from app.core.constants import WorkflowStatus
from app.core.errors import (
    AppError,
    ValidationAppError,
    WorkflowConflict,
    WorkflowExecutionError,
    WorkflowNotFound,
)
from app.core.json import to_jsonable
from app.models.approval import Approval
from app.models.workflow_run import WorkflowRun
from app.orchestrator.checkpointer import sqlite_checkpointer
from app.orchestrator.graph import build_approval_graph
from app.orchestrator.handlers import ActionHandler


def _new_thread_id(workflow_type: str) -> str:
    return f"{workflow_type[:24]}-{uuid4().hex}"


def _load_run(db: Session, thread_id: str) -> WorkflowRun:
    db.expire_all()
    run = db.scalar(select(WorkflowRun).where(WorkflowRun.thread_id == thread_id))
    if run is None:
        raise WorkflowNotFound(f"Workflow {thread_id} not found")
    return run


def _record_failure(db: Session, run: WorkflowRun, exc: Exception, stage: str) -> None:
    from app.audit.service import record_audit

    run.status = WorkflowStatus.FAILED
    run.current_node = "failed"
    run.state_json = {
        **(run.state_json or {}),
        "error": type(exc).__name__,
        "error_stage": stage,
    }
    record_audit(
        db,
        action="workflow.failed",
        actor_user_id=run.created_by_user_id,
        entity_type="workflow_run",
        entity_id=run.id,
        workflow_run_id=run.id,
        details={"stage": stage, "error_type": type(exc).__name__},
    )


def start_approval_workflow(
    db: Session,
    *,
    workflow_type: str,
    action_type: str,
    payload: dict[str, Any],
    requested_by_agent: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
    requested_by_user_id: int | None = None,
    thread_id: str | None = None,
    handlers: Mapping[str, ActionHandler] | None = None,
    checkpoint_path: str | Path | None = None,
) -> tuple[WorkflowRun, Approval]:
    """Create a workflow, interrupt at the approval gate, and return both rows."""
    if not workflow_type:
        raise ValidationAppError("workflow_type is required")
    if not action_type or not is_gated_action(action_type):
        raise ValidationAppError(f"{action_type!r} is not a gated action")
    if not isinstance(payload, dict):
        raise ValidationAppError("payload must be a JSON object")

    thread_id = thread_id or _new_thread_id(workflow_type)
    if db.scalar(select(WorkflowRun.id).where(WorkflowRun.thread_id == thread_id)):
        raise WorkflowConflict(f"Thread {thread_id} already exists")

    run = WorkflowRun(
        thread_id=thread_id,
        workflow_type=workflow_type,
        status=WorkflowStatus.RUNNING,
        current_node="request_approval",
        state_json=to_jsonable(
            {
                "workflow_type": workflow_type,
                "action_type": action_type,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "current_node": "request_approval",
            }
        ),
        created_by_user_id=requested_by_user_id,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    initial_state = {
        "workflow_run_id": run.id,
        "thread_id": thread_id,
        "workflow_type": workflow_type,
        "action_type": action_type,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "payload": to_jsonable(payload),
        "requested_by_agent": requested_by_agent or "orchestrator",
        "requested_by_user_id": requested_by_user_id,
        "current_node": "request_approval",
    }

    try:
        with sqlite_checkpointer(checkpoint_path) as saver:
            graph = build_approval_graph(db=db, checkpointer=saver, handlers=handlers)
            graph.invoke(initial_state, {"configurable": {"thread_id": thread_id}})
    except Exception as exc:  # noqa: BLE001 - persist a failed run, then re-raise
        db.rollback()
        failed_run = db.scalar(select(WorkflowRun).where(WorkflowRun.thread_id == thread_id))
        if failed_run is not None:
            _record_failure(db, failed_run, exc, "start")
            db.commit()
        if isinstance(exc, AppError):
            raise
        raise WorkflowExecutionError(
            f"Workflow start failed: {type(exc).__name__}"
        ) from exc

    run = _load_run(db, thread_id)
    approval = db.scalar(
        select(Approval)
        .where(Approval.workflow_run_id == run.id)
        .order_by(Approval.id.desc())
    )
    if approval is None:
        _record_failure(db, run, WorkflowExecutionError("Approval was not created"), "start")
        db.commit()
        raise WorkflowExecutionError("Workflow started but no approval was created")
    db.commit()
    db.refresh(run)
    db.refresh(approval)
    return run, approval


def resume_approval_workflow(
    db: Session,
    *,
    thread_id: str,
    resume_value: dict[str, Any],
    handlers: Mapping[str, ActionHandler] | None = None,
    checkpoint_path: str | Path | None = None,
) -> WorkflowRun:
    """Resume a paused workflow after HR has decided the approval."""
    run = _load_run(db, thread_id)
    if run.status != WorkflowStatus.WAITING_APPROVAL:
        raise WorkflowConflict(
            f"Workflow {thread_id} is {run.status.value}, not waiting_approval"
        )

    try:
        with sqlite_checkpointer(checkpoint_path) as saver:
            graph = build_approval_graph(db=db, checkpointer=saver, handlers=handlers)
            graph.invoke(
                Command(resume=to_jsonable(resume_value)),
                {"configurable": {"thread_id": thread_id}},
            )
    except Exception as exc:  # noqa: BLE001 - persist a failed run, then re-raise
        db.rollback()
        failed_run = db.scalar(select(WorkflowRun).where(WorkflowRun.thread_id == thread_id))
        if failed_run is not None:
            _record_failure(db, failed_run, exc, "resume")
            db.commit()
        if isinstance(exc, AppError):
            raise
        raise WorkflowExecutionError(
            f"Workflow resume failed: {type(exc).__name__}"
        ) from exc

    run = _load_run(db, thread_id)
    db.commit()
    db.refresh(run)
    return run
