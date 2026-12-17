"""Read-only (except the enabled flag) declarative handoff-rule endpoints.

The routing table is the source of truth for cross-agent handoffs. Both HR
roles may inspect it; only an HR administrator may enable or disable a rule.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.constants import UserRole
from app.core.errors import ResourceNotFound
from app.db.session import get_db
from app.models.handoff_rule import HandoffRule
from app.models.user import User
from app.schemas.handoff_rule import (
    HandoffRuleListResponse,
    HandoffRuleRead,
    HandoffRuleUpdate,
)

router = APIRouter(prefix="/handoff-rules", tags=["handoff-rules"])


@router.get("", response_model=HandoffRuleListResponse, summary="List handoff rules")
def list_handoff_rules(
    trigger_event: str | None = Query(default=None, max_length=100),
    active: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> HandoffRuleListResponse:
    filters = []
    if trigger_event:
        filters.append(HandoffRule.trigger_event == trigger_event)
    if active is not None:
        filters.append(HandoffRule.active.is_(active))

    total = db.scalar(select(func.count()).select_from(HandoffRule).where(*filters)) or 0
    rows = db.scalars(
        select(HandoffRule)
        .where(*filters)
        .order_by(HandoffRule.trigger_event, HandoffRule.priority, HandoffRule.id)
    ).all()
    return HandoffRuleListResponse(
        items=[HandoffRuleRead.model_validate(row) for row in rows],
        total=total,
    )


@router.patch(
    "/{rule_id}",
    response_model=HandoffRuleRead,
    summary="Enable or disable a handoff rule (HR admin only)",
)
def update_handoff_rule(
    rule_id: int,
    body: HandoffRuleUpdate,
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(UserRole.HR_ADMIN)),
) -> HandoffRuleRead:
    rule = db.get(HandoffRule, rule_id)
    if rule is None:
        raise ResourceNotFound(f"Handoff rule {rule_id} not found")
    rule.active = body.active
    db.commit()
    db.refresh(rule)
    return HandoffRuleRead.model_validate(rule)
