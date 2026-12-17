"""Employee document read and gated-change schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import DocumentStatus
from app.schemas.approval import ApprovalRead
from app.schemas.workflow import WorkflowRunRead


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    employee_name: str | None = None
    employee_code: str | None = None
    doc_type: str
    title: str
    file_path: str
    version: int
    status: DocumentStatus
    notes: str | None = None
    uploaded_by_user_id: int | None = None
    approval_id: int | None = None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


class DocumentChangeResponse(BaseModel):
    """A pending document version plus the approval gate that protects it."""

    document: DocumentRead
    approval: ApprovalRead
    workflow: WorkflowRunRead
