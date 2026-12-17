"""Resume a LangGraph workflow after an approval decision."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import WorkflowNotFound
from app.models.approval import Approval
from app.models.workflow_run import WorkflowRun
from app.orchestrator.handlers import ActionHandler


def resume_after_decision(
    db: Session,
    approval: Approval,
    *,
    handlers: Mapping[str, ActionHandler] | None = None,
    checkpoint_path: str | Path | None = None,
) -> WorkflowRun:
    """Resume the workflow attached to a decided approval."""
    from app.orchestrator.service import resume_approval_workflow

    run = approval.workflow_run
    if run is None:
        raise WorkflowNotFound(f"Approval {approval.id} has no workflow run")
    resume_value: dict[str, Any] = {
        "approval_id": approval.id,
        "decision": approval.status.value,
    }
    return resume_approval_workflow(
        db,
        thread_id=run.thread_id,
        resume_value=resume_value,
        handlers=handlers,
        checkpoint_path=checkpoint_path,
    )
