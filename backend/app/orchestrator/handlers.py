"""Action-handler registry for approved side effects.

P2 ships a record-only handler so the approval and checkpoint plumbing can be
demonstrated end to end. Later phases register real handlers (for example the
leave agent updating balances and attendance) without changing the gate.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.models.approval import Approval

ActionHandler = Callable[[Session, Approval, dict[str, Any]], dict[str, Any]]

_HANDLERS: dict[str, ActionHandler] = {}
_REJECTION_HANDLERS: dict[str, ActionHandler] = {}
_DEFAULTS_LOADED = False


def record_only_handler(
    _db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Default P2 handler: record the approved action without business effects."""
    return {
        "status": "recorded",
        "action_type": approval.action_type,
        "entity_type": approval.entity_type,
        "entity_id": approval.entity_id,
        "payload_keys": sorted(payload),
    }


def register_action_handler(action_type: str, handler: ActionHandler) -> None:
    _HANDLERS[action_type] = handler


def register_rejection_handler(action_type: str, handler: ActionHandler) -> None:
    """Register a domain callback for rejected approvals (no side effects)."""
    _REJECTION_HANDLERS[action_type] = handler


def unregister_action_handler(action_type: str) -> None:
    _HANDLERS.pop(action_type, None)
    _REJECTION_HANDLERS.pop(action_type, None)


@contextmanager
def override_action_handler(action_type: str, handler: ActionHandler) -> Iterator[None]:
    """Temporarily replace a handler (used by tests and agent registration)."""
    previous = _HANDLERS.get(action_type)
    _HANDLERS[action_type] = handler
    try:
        yield
    finally:
        if previous is None:
            _HANDLERS.pop(action_type, None)
        else:
            _HANDLERS[action_type] = previous


def _load_default_handlers() -> None:
    """Register the built-in handlers once, without clobbering overrides."""
    global _DEFAULTS_LOADED
    if _DEFAULTS_LOADED:
        return
    _DEFAULTS_LOADED = True
    # Imported lazily to avoid an import cycle with the approval engine.
    from app.agents.attendance_leave import apply_leave_decision, apply_leave_rejection
    from app.agents.employee_relations import (
        apply_grievance_escalation,
        apply_grievance_escalation_rejection,
    )
    from app.core.constants import (
        ACTION_DOCUMENT_CHANGE,
        ACTION_EMPLOYEE_RECORD_CHANGE,
        ACTION_GRIEVANCE_ESCALATE,
        ACTION_LEAVE_DECISION,
        ACTION_OFFER_SEND,
    )
    from app.services.documents import (
        apply_document_change,
        apply_document_change_rejection,
    )
    from app.services.employees import (
        apply_employee_record_change,
        apply_employee_record_change_rejection,
    )
    from app.services.recruitment import apply_offer_send, apply_offer_send_rejection

    _HANDLERS.setdefault(ACTION_LEAVE_DECISION, apply_leave_decision)
    _REJECTION_HANDLERS.setdefault(ACTION_LEAVE_DECISION, apply_leave_rejection)
    _HANDLERS.setdefault(ACTION_GRIEVANCE_ESCALATE, apply_grievance_escalation)
    _REJECTION_HANDLERS.setdefault(ACTION_GRIEVANCE_ESCALATE, apply_grievance_escalation_rejection)
    _HANDLERS.setdefault(ACTION_OFFER_SEND, apply_offer_send)
    _REJECTION_HANDLERS.setdefault(ACTION_OFFER_SEND, apply_offer_send_rejection)
    _HANDLERS.setdefault(ACTION_DOCUMENT_CHANGE, apply_document_change)
    _REJECTION_HANDLERS.setdefault(
        ACTION_DOCUMENT_CHANGE, apply_document_change_rejection
    )
    _HANDLERS.setdefault(ACTION_EMPLOYEE_RECORD_CHANGE, apply_employee_record_change)
    _REJECTION_HANDLERS.setdefault(
        ACTION_EMPLOYEE_RECORD_CHANGE, apply_employee_record_change_rejection
    )


def resolve_action_handler(
    action_type: str,
    handlers: Mapping[str, ActionHandler] | None = None,
) -> ActionHandler:
    if handlers is not None and action_type in handlers:
        return handlers[action_type]
    _load_default_handlers()
    return _HANDLERS.get(action_type, record_only_handler)


def resolve_rejection_handler(action_type: str) -> ActionHandler | None:
    """Return the optional rejection callback for a gated action.

    Rejection callbacks are deliberately separate from the approved-action
    handler mapping: a rejected workflow must never run the side-effect handler,
    even when a test or caller supplies one.
    """
    _load_default_handlers()
    return _REJECTION_HANDLERS.get(action_type)
