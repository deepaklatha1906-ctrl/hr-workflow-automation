"""Employee document storage and the gated document-change workflow.

Creating a document or uploading a new version never activates it directly: a
pending version row is stored and an ``document.change`` approval is opened.
Only the approved handler archives the previous version and activates the new
one, so the mandatory document gate cannot be bypassed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.approvals.engine import get_approval
from app.audit.service import record_audit
from app.core.config import get_settings
from app.core.constants import (
    ACTION_DOCUMENT_CHANGE,
    AgentName,
    ApprovalStatus,
    DocumentStatus,
)
from app.core.errors import HROpsConflict, ResourceNotFound, ValidationAppError
from app.models.approval import Approval
from app.models.document import Document
from app.models.employee import Employee
from app.models.workflow_run import WorkflowRun
from app.orchestrator import events
from app.orchestrator.service import start_approval_workflow
from app.schemas.document import DocumentListResponse, DocumentRead

ALLOWED_DOCUMENT_SUFFIXES = {".pdf", ".txt"}
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024


@dataclass
class DocumentGate:
    document: Document
    approval: Approval
    workflow: WorkflowRun


def document_read(document: Document) -> DocumentRead:
    data = DocumentRead.model_validate(document)
    if document.employee is not None:
        data.employee_name = document.employee.full_name
        data.employee_code = document.employee.employee_code
    return data


def get_document(db: Session, document_id: int) -> Document:
    document = db.scalar(
        select(Document)
        .where(Document.id == document_id)
        .options(selectinload(Document.employee))
    )
    if document is None:
        raise ResourceNotFound(f"Document {document_id} not found")
    return document


def list_documents(
    db: Session,
    *,
    employee_id: int | None = None,
    doc_type: str | None = None,
    status: DocumentStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> DocumentListResponse:
    filters = []
    if employee_id is not None:
        filters.append(Document.employee_id == employee_id)
    if doc_type:
        filters.append(Document.doc_type == doc_type)
    if status is not None:
        filters.append(Document.status == status)

    total = db.scalar(select(func.count()).select_from(Document).where(*filters)) or 0
    rows = db.scalars(
        select(Document)
        .where(*filters)
        .options(selectinload(Document.employee))
        .order_by(Document.created_at.desc(), Document.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return DocumentListResponse(
        items=[document_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def _validate_file(file_bytes: bytes | None, filename: str | None) -> str:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in ALLOWED_DOCUMENT_SUFFIXES:
        raise ValidationAppError("Only PDF and TXT documents are supported")
    if not file_bytes:
        raise ValidationAppError("The uploaded document is empty")
    if len(file_bytes) > MAX_DOCUMENT_BYTES:
        raise ValidationAppError("The uploaded document exceeds the 10 MB limit")
    return suffix


def _store_document(file_bytes: bytes, suffix: str) -> str:
    settings = get_settings()
    target = settings.resolved_document_dir / f"document-{uuid4().hex}{suffix}"
    target.write_bytes(file_bytes)
    try:
        return target.relative_to(settings.backend_dir).as_posix()
    except ValueError:  # pragma: no cover - only if configured outside backend
        return str(target)


def _next_version(db: Session, employee_id: int, doc_type: str) -> int:
    current = db.scalar(
        select(func.max(Document.version)).where(
            Document.employee_id == employee_id,
            Document.doc_type == doc_type,
        )
    )
    return int(current or 0) + 1


def _pending_document(db: Session, employee_id: int, doc_type: str) -> Document | None:
    return db.scalar(
        select(Document).where(
            Document.employee_id == employee_id,
            Document.doc_type == doc_type,
            Document.status == DocumentStatus.PENDING_APPROVAL,
        )
    )


def _open_gate(db: Session, document: Document, *, requested_by_user_id: int | None, change_type: str, base_document_id: int | None = None) -> DocumentGate:
    payload: dict[str, Any] = {
        "document_id": document.id,
        "employee_id": document.employee_id,
        "doc_type": document.doc_type,
        "title": document.title,
        "file_path": document.file_path,
        "version": document.version,
        "notes": document.notes,
        "change_type": change_type,
        "base_document_id": base_document_id,
    }
    run, approval = start_approval_workflow(
        db,
        workflow_type="document_change",
        action_type=ACTION_DOCUMENT_CHANGE,
        payload=payload,
        requested_by_agent=AgentName.HR_OPERATIONS.value,
        entity_type="document",
        entity_id=document.id,
        requested_by_user_id=requested_by_user_id,
    )
    document.status = DocumentStatus.PENDING_APPROVAL
    document.approval_id = approval.id
    db.flush()
    record_audit(
        db,
        action="document.change_gate_opened",
        actor_user_id=requested_by_user_id,
        entity_type="document",
        entity_id=document.id,
        workflow_run_id=run.id,
        details={
            "document_id": document.id,
            "employee_id": document.employee_id,
            "doc_type": document.doc_type,
            "version": document.version,
            "change_type": change_type,
            "approval_id": approval.id,
            "thread_id": run.thread_id,
        },
    )
    db.commit()
    db.refresh(document)
    db.refresh(approval)
    db.refresh(run)
    return DocumentGate(document=document, approval=approval, workflow=run)


def create_document(
    db: Session,
    *,
    employee_id: int,
    doc_type: str,
    title: str,
    notes: str | None,
    file_bytes: bytes | None,
    filename: str | None,
    requested_by_user_id: int | None,
) -> DocumentGate:
    if db.get(Employee, employee_id) is None:
        raise ResourceNotFound(f"Employee {employee_id} not found")
    suffix = _validate_file(file_bytes, filename)
    normalised_type = doc_type.strip().lower().replace(" ", "_")
    if not normalised_type:
        raise ValidationAppError("doc_type is required")
    if _pending_document(db, employee_id, normalised_type) is not None:
        raise HROpsConflict(
            "A document of this type is already awaiting HR approval for the employee"
        )

    document = Document(
        employee_id=employee_id,
        doc_type=normalised_type,
        title=title.strip(),
        file_path=_store_document(file_bytes or b"", suffix),
        version=_next_version(db, employee_id, normalised_type),
        status=DocumentStatus.PENDING_APPROVAL,
        notes=(notes or "").strip() or None,
        uploaded_by_user_id=requested_by_user_id,
    )
    db.add(document)
    db.flush()
    record_audit(
        db,
        action="document.uploaded",
        actor_user_id=requested_by_user_id,
        entity_type="document",
        entity_id=document.id,
        details={
            "document_id": document.id,
            "employee_id": employee_id,
            "doc_type": normalised_type,
            "version": document.version,
            "pending_approval": True,
        },
    )
    db.flush()
    return _open_gate(
        db,
        document,
        requested_by_user_id=requested_by_user_id,
        change_type="create",
    )


def open_document_change(
    db: Session,
    *,
    document_id: int,
    title: str | None,
    notes: str | None,
    file_bytes: bytes | None,
    filename: str | None,
    requested_by_user_id: int | None,
) -> DocumentGate:
    base = get_document(db, document_id)
    if base.status != DocumentStatus.ACTIVE:
        raise HROpsConflict(
            f"Document {base.id} is {base.status.value}; only active documents can change"
        )
    suffix = _validate_file(file_bytes, filename)
    if _pending_document(db, base.employee_id, base.doc_type) is not None:
        raise HROpsConflict(
            "A change for this document is already awaiting HR approval"
        )

    document = Document(
        employee_id=base.employee_id,
        doc_type=base.doc_type,
        title=(title or base.title).strip(),
        file_path=_store_document(file_bytes or b"", suffix),
        version=_next_version(db, base.employee_id, base.doc_type),
        status=DocumentStatus.PENDING_APPROVAL,
        notes=(notes if notes is not None else base.notes),
        uploaded_by_user_id=requested_by_user_id,
    )
    db.add(document)
    db.flush()
    record_audit(
        db,
        action="document.version_uploaded",
        actor_user_id=requested_by_user_id,
        entity_type="document",
        entity_id=document.id,
        details={
            "document_id": document.id,
            "base_document_id": base.id,
            "employee_id": base.employee_id,
            "doc_type": base.doc_type,
            "version": document.version,
            "pending_approval": True,
        },
    )
    db.flush()
    return _open_gate(
        db,
        document,
        requested_by_user_id=requested_by_user_id,
        change_type="update",
        base_document_id=base.id,
    )


# ---------------------------------------------------------------------------
# Approval handlers
# ---------------------------------------------------------------------------

def apply_document_change(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Activate the approved version and archive the previous active one."""
    document_id = payload.get("document_id")
    if not document_id:
        raise ValidationAppError("document_id is missing from the approval payload")
    document = db.get(Document, int(document_id))
    if document is None:
        raise ResourceNotFound(f"Document {document_id} not found")

    change_type = str(payload.get("change_type") or "create")
    archived = 0
    if change_type == "update":
        previous = db.scalars(
            select(Document).where(
                Document.employee_id == document.employee_id,
                Document.doc_type == document.doc_type,
                Document.id != document.id,
                Document.status == DocumentStatus.ACTIVE,
            )
        ).all()
        for row in previous:
            row.status = DocumentStatus.ARCHIVED
            archived += 1

    if payload.get("title"):
        document.title = str(payload["title"])
    if "notes" in payload:
        document.notes = payload.get("notes")
    if payload.get("file_path"):
        document.file_path = str(payload["file_path"])
    document.status = DocumentStatus.ACTIVE
    document.approval_id = approval.id
    db.flush()

    record_audit(
        db,
        action=(
            "document.version_activated"
            if change_type == "update"
            else "document.activated"
        ),
        actor_user_id=approval.decided_by,
        entity_type="document",
        entity_id=document.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "document_id": document.id,
            "employee_id": document.employee_id,
            "doc_type": document.doc_type,
            "version": document.version,
            "change_type": change_type,
            "archived_versions": archived,
            "approval_id": approval.id,
        },
    )

    from app.orchestrator.handoff import dispatch_event

    dispatch_event(
        db,
        trigger_event=events.DOCUMENT_CHANGE,
        context={
            "status": document.status.value,
            "approval_id": approval.id,
            "approval_status": approval.status.value,
            "document_id": document.id,
            "employee_id": document.employee_id,
            "doc_type": document.doc_type,
            "change_type": change_type,
        },
        actor_user_id=approval.decided_by,
        workflow_run_id=approval.workflow_run_id,
        entity_type="document",
        entity_id=document.id,
    )

    return {
        "status": "active",
        "document_id": document.id,
        "version": document.version,
        "change_type": change_type,
        "archived_versions": archived,
    }


def apply_document_change_rejection(
    db: Session,
    approval: Approval,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Rejection callback: the pending version never becomes active."""
    document_id = payload.get("document_id")
    if not document_id:
        return {"status": "rejected", "reason": "no_document_id"}
    document = db.get(Document, int(document_id))
    if document is None:
        return {"status": "rejected", "reason": "document_not_found"}

    document.status = DocumentStatus.REJECTED
    document.approval_id = approval.id
    db.flush()
    record_audit(
        db,
        action="document.change_rejected",
        actor_user_id=approval.decided_by,
        entity_type="document",
        entity_id=document.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "document_id": document.id,
            "employee_id": document.employee_id,
            "doc_type": document.doc_type,
            "version": document.version,
            "approval_id": approval.id,
        },
    )
    return {"status": "rejected", "document_id": document.id}


def pending_approval_for_document(db: Session, document: Document) -> Approval | None:
    if document.approval_id is None:
        return None
    approval = get_approval(db, document.approval_id)
    if approval.status == ApprovalStatus.PENDING:
        return approval
    return None
