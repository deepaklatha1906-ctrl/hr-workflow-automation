"""Service-level tests for the document gate and file validation."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.engine import ApprovalRequired, execute_gated_action
from app.core.constants import ACTION_DOCUMENT_CHANGE, ApprovalStatus, DocumentStatus
from app.core.errors import ValidationAppError
from app.models.approval import Approval
from app.models.document import Document
from app.models.employee import Employee
from app.services.documents import (
    create_document,
    open_document_change,
    pending_approval_for_document,
)


@pytest.fixture(autouse=True)
def isolated_document_dir(tmp_path, monkeypatch) -> str:
    from app.core.config import get_settings

    target = tmp_path / "documents"
    target.mkdir()
    monkeypatch.setattr(get_settings(), "document_dir", str(target))
    return str(target)


def _employee(db: Session) -> Employee:
    employee = db.scalar(select(Employee).order_by(Employee.id))
    assert employee is not None
    return employee


def test_create_document_stores_a_pending_version(seeded_db: Session) -> None:
    employee = _employee(seeded_db)
    gate = create_document(
        seeded_db,
        employee_id=employee.id,
        doc_type="Offer Letter",
        title="Offer letter",
        notes=None,
        file_bytes=b"%PDF-1.4 stored",
        filename="offer.pdf",
        requested_by_user_id=employee.id,
    )
    assert gate.document.status == DocumentStatus.PENDING_APPROVAL
    assert gate.approval.status.value == "pending"
    assert gate.approval.action_type == ACTION_DOCUMENT_CHANGE
    assert gate.document.file_path.endswith(".pdf")
    assert pending_approval_for_document(seeded_db, gate.document) is not None


def test_unsupported_file_type_is_rejected(seeded_db: Session) -> None:
    employee = _employee(seeded_db)
    with pytest.raises(ValidationAppError):
        create_document(
            seeded_db,
            employee_id=employee.id,
            doc_type="offer_letter",
            title="Offer letter",
            notes=None,
            file_bytes=b"binary",
            filename="offer.exe",
            requested_by_user_id=employee.id,
        )


def test_empty_file_is_rejected(seeded_db: Session) -> None:
    employee = _employee(seeded_db)
    with pytest.raises(ValidationAppError):
        create_document(
            seeded_db,
            employee_id=employee.id,
            doc_type="offer_letter",
            title="Offer letter",
            notes=None,
            file_bytes=b"",
            filename="offer.pdf",
            requested_by_user_id=employee.id,
        )


def test_pending_document_change_cannot_execute(seeded_db: Session) -> None:
    employee = _employee(seeded_db)
    gate = create_document(
        seeded_db,
        employee_id=employee.id,
        doc_type="contract",
        title="Contract",
        notes=None,
        file_bytes=b"%PDF-1.4 contract",
        filename="contract.pdf",
        requested_by_user_id=employee.id,
    )
    with pytest.raises(ApprovalRequired):
        execute_gated_action(
            seeded_db,
            approval_id=gate.approval.id,
            action_type=ACTION_DOCUMENT_CHANGE,
        )
    seeded_db.expire_all()
    assert seeded_db.get(Document, gate.document.id).status == DocumentStatus.PENDING_APPROVAL


def test_only_one_pending_change_per_document(seeded_db: Session) -> None:
    employee = _employee(seeded_db)
    gate = create_document(
        seeded_db,
        employee_id=employee.id,
        doc_type="contract",
        title="Contract",
        notes=None,
        file_bytes=b"%PDF-1.4 contract",
        filename="contract.pdf",
        requested_by_user_id=employee.id,
    )
    # Approve the first version so a change can be opened against it.
    approval = seeded_db.get(Approval, gate.approval.id)
    approval.status = ApprovalStatus.APPROVED
    seeded_db.commit()
    execute_gated_action(seeded_db, approval_id=approval.id, action_type=ACTION_DOCUMENT_CHANGE)
    seeded_db.commit()

    open_document_change(
        seeded_db,
        document_id=gate.document.id,
        title=None,
        notes=None,
        file_bytes=b"%PDF-1.4 v2",
        filename="contract-v2.pdf",
        requested_by_user_id=employee.id,
    )
    from app.core.errors import HROpsConflict

    with pytest.raises(HROpsConflict):
        open_document_change(
            seeded_db,
            document_id=gate.document.id,
            title=None,
            notes=None,
            file_bytes=b"%PDF-1.4 v3",
            filename="contract-v3.pdf",
            requested_by_user_id=employee.id,
        )
