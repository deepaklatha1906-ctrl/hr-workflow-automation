"""Audit table immutability and masking tests."""

from __future__ import annotations

import pytest
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.models.audit_log import AuditLog


def test_audit_details_are_masked(db_session: Session) -> None:
    entry = record_audit(
        db_session,
        action="test.action",
        details={"email": "person@example.com", "phone": "+91-90000-12345"},
        commit=True,
    )
    assert entry.details_json is not None
    assert entry.details_json["email"] != "person@example.com"
    assert entry.details_json["phone"] != "+91-90000-12345"


def test_audit_rows_cannot_be_updated(db_session: Session) -> None:
    record_audit(db_session, action="test.action", details={"step": 1}, commit=True)

    with pytest.raises(IntegrityError, match="append-only"):
        db_session.execute(update(AuditLog).values(action="tampered"))
        db_session.commit()
    db_session.rollback()

    assert db_session.scalar(select(AuditLog.action)) == "test.action"


def test_audit_rows_cannot_be_deleted(db_session: Session) -> None:
    record_audit(db_session, action="test.action", details={"step": 1}, commit=True)

    with pytest.raises(IntegrityError, match="append-only"):
        db_session.execute(delete(AuditLog))
        db_session.commit()
    db_session.rollback()

    assert db_session.scalar(select(AuditLog.id)) is not None
