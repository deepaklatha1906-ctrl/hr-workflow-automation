"""Rule-driven cross-agent handoff dispatcher.

Every cross-agent transfer goes through the ``handoff_rules`` table: the table
decides whether a handoff happens, which agent receives it and whether it needs
an approval first. An LLM never selects a target agent. Each executed handoff
is written to the append-only audit log with the rule id, reason and target.
"""

from __future__ import annotations

from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.models.handoff_rule import HandoffRule
from app.orchestrator.rules import matching_rules

HandoffAction = Callable[[Session, dict[str, Any]], dict[str, Any]]


def _ack(context: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {"status": "acknowledged", **extra}


def _offer_accepted(db: Session, context: dict[str, Any]) -> dict[str, Any]:
    from app.services.onboarding import ensure_onboarding_from_offer

    return ensure_onboarding_from_offer(db, context)


def _offer_closed(_db: Session, context: dict[str, Any]) -> dict[str, Any]:
    return _ack(context, closed_offer_id=context.get("offer_id"))


def _leave_decision(_db: Session, context: dict[str, Any]) -> dict[str, Any]:
    return _ack(
        context,
        leave_request_id=context.get("leave_request_id"),
        attendance_days_marked=context.get("attendance_days_marked", 0),
    )


def _grievance_routed(_db: Session, context: dict[str, Any]) -> dict[str, Any]:
    return _ack(context, ticket_id=context.get("ticket_id"))


def _onboarding_completed(db: Session, context: dict[str, Any]) -> dict[str, Any]:
    from app.services.onboarding import initialise_leave_balances

    return initialise_leave_balances(db, context)


def _change_recorded(_db: Session, context: dict[str, Any]) -> dict[str, Any]:
    return _ack(context)


# The table chooses the target agent; this map supplies the concrete action for
# each (trigger event, target agent) pair. Unknown pairs are audited, not
# guessed.
_ACTIONS: dict[tuple[str, str], HandoffAction] = {
    ("offer.accepted", "hr_operations"): _offer_accepted,
    ("offer.declined", "recruitment"): _offer_closed,
    ("offer.rejected", "recruitment"): _offer_closed,
    ("leave.approved", "attendance_leave"): _leave_decision,
    ("leave.rejected", "attendance_leave"): _leave_decision,
    ("grievance.escalate", "hr_operations"): _grievance_routed,
    ("grievance.low", "employee_relations"): _grievance_routed,
    ("onboarding.completed", "hr_operations"): _onboarding_completed,
    ("document.change", "hr_operations"): _change_recorded,
    ("employee.record.change", "hr_operations"): _change_recorded,
}


def _approved(context: dict[str, Any]) -> bool:
    if context.get("approval_id") is not None:
        return True
    return str(context.get("approval_status", "")).lower() in {"approved", "edited"}


def dispatch_event(
    db: Session,
    *,
    trigger_event: str,
    context: dict[str, Any],
    actor_user_id: int | None = None,
    workflow_run_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
) -> list[dict[str, Any]]:
    """Route one event through the active declarative rules.

    Returns one result per matching rule. A rule whose ``requires_approval`` flag
    is set only executes when the context carries a decided approval id; this
    makes the seed table self-documenting without bypassing the state machine.
    """
    rules = db.scalars(
        select(HandoffRule)
        .where(
            HandoffRule.trigger_event == trigger_event,
            HandoffRule.active.is_(True),
        )
        .order_by(HandoffRule.priority, HandoffRule.id)
    ).all()

    if not rules:
        record_audit(
            db,
            action="handoff.unrouted",
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            workflow_run_id=workflow_run_id,
            details={
                "trigger_event": trigger_event,
                "reason": "No active handoff rule matches this event",
                "context": context,
            },
        )
        db.flush()
        return []

    matched = matching_rules(rules, context)
    if not matched:
        record_audit(
            db,
            action="handoff.no_match",
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            workflow_run_id=workflow_run_id,
            details={
                "trigger_event": trigger_event,
                "reason": "Active rules exist but no condition matched",
                "context": context,
            },
        )
        db.flush()
        return []

    results: list[dict[str, Any]] = []
    for rule in matched:
        base = {
            "rule_id": rule.id,
            "trigger_event": trigger_event,
            "target_agent": rule.target_agent,
            "requires_approval": rule.requires_approval,
            "reason": rule.description,
        }

        if rule.requires_approval and not _approved(context):
            record_audit(
                db,
                action="handoff.blocked",
                actor_user_id=actor_user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                workflow_run_id=workflow_run_id,
                details={
                    **base,
                    "reason": "Handoff requires a decided approval",
                    "context": context,
                },
            )
            db.flush()
            results.append({**base, "status": "blocked"})
            continue

        action = _ACTIONS.get((trigger_event, rule.target_agent))
        if action is None:
            record_audit(
                db,
                action="handoff.no_action",
                actor_user_id=actor_user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                workflow_run_id=workflow_run_id,
                details={
                    **base,
                    "reason": "No action is registered for this target agent",
                },
            )
            db.flush()
            results.append({**base, "status": "no_action"})
            continue

        try:
            effect = action(db, context)
        except Exception as exc:  # noqa: BLE001 - audit then re-raise
            record_audit(
                db,
                action="handoff.failed",
                actor_user_id=actor_user_id,
                entity_type=entity_type,
                entity_id=entity_id,
                workflow_run_id=workflow_run_id,
                details={**base, "error_type": type(exc).__name__},
            )
            db.flush()
            raise

        record_audit(
            db,
            action="handoff.executed",
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            workflow_run_id=workflow_run_id,
            details={
                **base,
                "condition": rule.condition_json,
                "context": context,
                "effect": effect,
            },
        )
        db.flush()
        results.append({**base, "status": "executed", "effect": effect})

    return results
