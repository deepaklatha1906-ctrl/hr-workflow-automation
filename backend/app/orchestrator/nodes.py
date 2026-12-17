"""LangGraph nodes for the approval-gated workflow.

Order: request_approval -> await_approval (interrupt) -> apply -> finalize.

Only ``request_approval`` writes the approval row; the interrupt node is pure
after the resume value arrives, so a restart cannot create a duplicate approval.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from langgraph.types import interrupt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.engine import execute_gated_action
from app.core.constants import ApprovalStatus, WorkflowStatus
from app.core.errors import (
    ApprovalNotFound,
    ApprovalRequired,
    WorkflowConflict,
    WorkflowNotFound,
)
from app.core.json import to_jsonable
from app.models.approval import Approval
from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.workflow_run import WorkflowRun
from app.orchestrator.handlers import (
    ActionHandler,
    resolve_action_handler,
    resolve_rejection_handler,
)
from app.orchestrator.state import ApprovalWorkflowState


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _actor_role(db: Session, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return user.role.value if user is not None else None


def _snapshot(state: ApprovalWorkflowState) -> dict[str, Any]:
    return to_jsonable(
        {
            "workflow_type": state.get("workflow_type"),
            "action_type": state.get("action_type"),
            "entity_type": state.get("entity_type"),
            "entity_id": state.get("entity_id"),
            "approval_id": state.get("approval_id"),
            "decision": state.get("decision"),
            "applied": state.get("applied", False),
            "current_node": state.get("current_node"),
            "result": state.get("result"),
        }
    )


def _load_run(db: Session, state: ApprovalWorkflowState) -> WorkflowRun:
    run_id = state.get("workflow_run_id")
    if run_id is None:
        raise WorkflowNotFound("Workflow run id is missing from the graph state")
    run = db.get(WorkflowRun, int(run_id), populate_existing=True)
    if run is None:
        raise WorkflowNotFound(f"Workflow run {run_id} not found")
    return run


def _record(
    db: Session,
    *,
    action: str,
    run: WorkflowRun,
    user_id: int | None,
    entity_type: str | None,
    entity_id: int | None,
    details: dict[str, Any],
) -> None:
    from app.audit.service import record_audit

    record_audit(
        db,
        action=action,
        actor_user_id=user_id,
        actor_role=_actor_role(db, user_id),
        entity_type=entity_type,
        entity_id=entity_id,
        workflow_run_id=run.id,
        details=details,
    )


def make_request_approval_node(db: Session):
    def request_approval(state: ApprovalWorkflowState) -> ApprovalWorkflowState:
        run = _load_run(db, state)
        action_type = state.get("action_type")
        if not action_type:
            raise WorkflowConflict("action_type is required to request an approval")

        existing = db.scalar(
            select(Approval)
            .where(
                Approval.workflow_run_id == run.id,
                Approval.action_type == action_type,
            )
            .order_by(Approval.id.desc())
        )
        created = existing is None
        if existing is None:
            requested_by_user_id = state.get("requested_by_user_id")
            approval = Approval(
                workflow_run_id=run.id,
                action_type=action_type,
                entity_type=state.get("entity_type"),
                entity_id=state.get("entity_id"),
                payload_json=to_jsonable(state.get("payload") or {}),
                status=ApprovalStatus.PENDING,
                requested_by_agent=state.get("requested_by_agent") or "orchestrator",
                requested_by_user_id=requested_by_user_id,
            )
            db.add(approval)
            db.flush()
        else:
            approval = existing
            if approval.status != ApprovalStatus.PENDING:
                raise WorkflowConflict(
                    f"Workflow already has a {approval.status.value} approval; "
                    "resume it instead of restarting"
                )

        if created:
            _record(
                db,
                action="approval.requested",
                run=run,
                user_id=state.get("requested_by_user_id"),
                entity_type="approval",
                entity_id=approval.id,
                details={
                    "approval_id": approval.id,
                    "action_type": action_type,
                    "requested_by_agent": approval.requested_by_agent,
                    "entity_type": approval.entity_type,
                    "entity_id": approval.entity_id,
                    "payload": approval.payload_json,
                },
            )

        run.status = WorkflowStatus.WAITING_APPROVAL
        run.current_node = "await_approval"
        run.state_json = _snapshot({**state, "approval_id": approval.id, "current_node": "await_approval"})
        if created:
            _record(
                db,
                action="workflow.waiting_approval",
                run=run,
                user_id=state.get("requested_by_user_id"),
                entity_type="workflow_run",
                entity_id=run.id,
                details={
                    "approval_id": approval.id,
                    "action_type": action_type,
                    "current_node": run.current_node,
                },
            )
        db.flush()
        return {"approval_id": approval.id, "current_node": "await_approval"}

    return request_approval


def make_await_approval_node(db: Session):
    def await_approval(state: ApprovalWorkflowState) -> ApprovalWorkflowState:
        approval_id = state.get("approval_id")
        if approval_id is None:
            raise ApprovalNotFound("approval_id is missing from the graph state")

        resume_value = interrupt(
            {
                "approval_id": approval_id,
                "action_type": state.get("action_type"),
                "entity_type": state.get("entity_type"),
                "entity_id": state.get("entity_id"),
            }
        )
        if (
            not isinstance(resume_value, dict)
            or int(resume_value.get("approval_id", -1)) != int(approval_id)
        ):
            raise WorkflowConflict("Resume payload does not match the paused approval")

        approval = db.get(Approval, int(approval_id), populate_existing=True)
        if approval is None:
            raise ApprovalNotFound(f"Approval {approval_id} not found")
        if approval.status == ApprovalStatus.PENDING:
            raise ApprovalRequired(
                f"Approval {approval_id} is still pending; the workflow cannot resume"
            )

        run = _load_run(db, state)
        run.status = WorkflowStatus.RUNNING
        run.current_node = "apply"
        run.state_json = _snapshot(
            {
                **state,
                "decision": approval.status.value,
                "decided_by_user_id": approval.decided_by,
                "decision_comment": approval.comment,
                "current_node": "apply",
            }
        )
        _record(
            db,
            action="workflow.resumed",
            run=run,
            user_id=approval.decided_by,
            entity_type="approval",
            entity_id=approval.id,
            details={
                "approval_id": approval.id,
                "action_type": approval.action_type,
                "decision": approval.status.value,
                "comment": approval.comment,
            },
        )
        db.flush()
        return {
            "decision": approval.status.value,
            "decided_by_user_id": approval.decided_by,
            "decision_comment": approval.comment,
            "current_node": "apply",
        }

    return await_approval


def make_apply_node(
    db: Session,
    handlers: dict[str, ActionHandler] | None = None,
):
    def apply(state: ApprovalWorkflowState) -> ApprovalWorkflowState:
        approval_id = state.get("approval_id")
        if approval_id is None:
            raise ApprovalNotFound("approval_id is missing from the graph state")
        approval = db.get(Approval, int(approval_id), populate_existing=True)
        if approval is None:
            raise ApprovalNotFound(f"Approval {approval_id} not found")

        if approval.status == ApprovalStatus.REJECTED:
            result: dict[str, Any] = {"applied": False, "reason": "rejected"}
            run = _load_run(db, state)
            rejection_handler = resolve_rejection_handler(approval.action_type)
            if rejection_handler is not None:
                try:
                    result["effect"] = rejection_handler(
                        db, approval, approval.effective_payload
                    )
                except Exception as exc:  # noqa: BLE001 - audit then re-raise
                    _record(
                        db,
                        action="approval.apply_failed",
                        run=run,
                        user_id=approval.decided_by,
                        entity_type="approval",
                        entity_id=approval.id,
                        details={
                            "approval_id": approval.id,
                            "action_type": approval.action_type,
                            "error_type": type(exc).__name__,
                        },
                    )
                    db.flush()
                    raise
            _record(
                db,
                action="workflow.side_effect_skipped",
                run=run,
                user_id=approval.decided_by,
                entity_type="approval",
                entity_id=approval.id,
                details={
                    "approval_id": approval.id,
                    "action_type": approval.action_type,
                    "reason": "rejected",
                    "domain_callback": rejection_handler is not None,
                },
            )
            applied = False
        else:
            handler = resolve_action_handler(approval.action_type, handlers)
            result = execute_gated_action(
                db,
                approval_id=approval.id,
                action_type=approval.action_type,
                handler=handler,
            )
            applied = True

        run = _load_run(db, state)
        run.current_node = "finalize"
        run.state_json = _snapshot(
            {
                **state,
                "applied": applied,
                "result": result,
                "current_node": "finalize",
            }
        )
        db.flush()
        return {
            "applied": applied,
            "result": result,
            "current_node": "finalize",
        }

    return apply


def make_finalize_node(db: Session):
    def finalize(state: ApprovalWorkflowState) -> ApprovalWorkflowState:
        run = _load_run(db, state)
        run.status = WorkflowStatus.COMPLETED
        run.current_node = "completed"
        run.completed_at = _utcnow()
        run.state_json = _snapshot({**state, "current_node": "completed"})
        _record(
            db,
            action="workflow.completed",
            run=run,
            user_id=state.get("decided_by_user_id") or state.get("requested_by_user_id"),
            entity_type="workflow_run",
            entity_id=run.id,
            details={
                "decision": state.get("decision"),
                "applied": state.get("applied", False),
                "approval_id": state.get("approval_id"),
            },
        )
        db.flush()
        return {"current_node": "completed"}

    return finalize
