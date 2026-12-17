"""Append-only audit trail service.

P1 records authentication events. From P2 onward the same helper records
approval decisions, gated-action execution and workflow events, so every write
goes through PII masking. Rows are never updated or deleted by application code.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.json import to_jsonable
from app.core.masking import mask_mapping
from app.models.audit_log import AuditLog


def record_audit(
    db: Session,
    *,
    action: str,
    actor_user_id: int | None = None,
    actor_role: str | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    workflow_run_id: int | None = None,
    details: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = False,
) -> AuditLog:
    """Append one audit row.

    ``details`` is masked before it is stored, and the row is never updated by
    application code. The SQLite triggers on ``audit_log`` additionally reject
    UPDATE/DELETE statements at the database level.
    """

    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action[:100],
        entity_type=entity_type[:64] if entity_type else None,
        entity_id=entity_id,
        workflow_run_id=workflow_run_id,
        details_json=mask_mapping(to_jsonable(details)) if details else None,
        ip_address=ip_address[:45] if ip_address else None,
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()
    return entry
