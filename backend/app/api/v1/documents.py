"""Employee document endpoints and the gated document-change workflow.

Uploading a document or a new version never activates it directly: the endpoint
returns the pending version together with the ``document.change`` approval that
HR must decide first.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.agents.hr_ops import HROpsAgent
from app.approvals.policies import APPROVER_ROLES
from app.core.constants import DocumentStatus
from app.db.session import get_db
from app.models.user import User
from app.schemas.approval import ApprovalRead
from app.schemas.document import (
    DocumentChangeResponse,
    DocumentListResponse,
    DocumentRead,
)
from app.schemas.workflow import WorkflowRunRead
from app.services.documents import (
    DocumentGate,
    document_read,
    get_document,
    list_documents,
)

router = APIRouter(prefix="/documents", tags=["documents"])


def _change_response(gate: DocumentGate) -> DocumentChangeResponse:
    return DocumentChangeResponse(
        document=document_read(gate.document),
        approval=ApprovalRead.model_validate(gate.approval),
        workflow=WorkflowRunRead.model_validate(gate.workflow),
    )


@router.get("", response_model=DocumentListResponse, summary="List employee documents")
def list_documents_endpoint(
    employee_id: int | None = Query(default=None, ge=1),
    doc_type: str | None = Query(default=None, max_length=80),
    status_filter: DocumentStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> DocumentListResponse:
    return list_documents(
        db,
        employee_id=employee_id,
        doc_type=doc_type,
        status=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get("/{document_id}", response_model=DocumentRead, summary="Document detail")
def get_document_endpoint(
    document_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> DocumentRead:
    return document_read(get_document(db, document_id))


@router.post(
    "",
    response_model=DocumentChangeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document and open the document.change approval gate",
    description=HROpsAgent.gate_policy("document.change"),
)
async def create_document_endpoint(
    employee_id: int = Form(..., ge=1),
    doc_type: str = Form(..., min_length=2, max_length=80),
    title: str = Form(..., min_length=2, max_length=200),
    notes: str | None = Form(default=None, max_length=2000),
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> DocumentChangeResponse:
    if file is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A PDF or TXT document file is required",
        )
    file_bytes = await file.read()
    gate = HROpsAgent(db).upload_document(
        employee_id=employee_id,
        doc_type=doc_type,
        title=title,
        notes=notes,
        file_bytes=file_bytes,
        filename=file.filename,
        requested_by_user_id=current_user.id,
    )
    return _change_response(gate)


@router.post(
    "/{document_id}/change",
    response_model=DocumentChangeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a new version and open the document.change approval gate",
    description=HROpsAgent.gate_policy("document.change"),
)
async def change_document_endpoint(
    document_id: int,
    title: str | None = Form(default=None, max_length=200),
    notes: str | None = Form(default=None, max_length=2000),
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> DocumentChangeResponse:
    if file is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A PDF or TXT document file is required",
        )
    file_bytes = await file.read()
    gate = HROpsAgent(db).revise_document(
        document_id=document_id,
        title=title,
        notes=notes,
        file_bytes=file_bytes,
        filename=file.filename,
        requested_by_user_id=current_user.id,
    )
    return _change_response(gate)
