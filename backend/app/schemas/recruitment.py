"""Recruitment job, candidate, screening, interview and offer schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.core.constants import (
    ApplicationStatus,
    InterviewStatus,
    JobStatus,
    OfferStatus,
)
from app.schemas.agent_io import ScreeningResult
from app.schemas.approval import ApprovalRead
from app.schemas.employee import DepartmentRead
from app.schemas.workflow import WorkflowRunRead


# ---------------------------------------------------------------------------
# Jobs / manpower requests
# ---------------------------------------------------------------------------

class JobCreate(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    department_id: int = Field(ge=1)
    description: str = Field(min_length=10, max_length=5000)
    requirements: str = Field(min_length=10, max_length=5000)
    openings: int = Field(default=1, ge=1, le=100)
    status: JobStatus = JobStatus.DRAFT


class JobStatusUpdate(BaseModel):
    """Change the open/closed state of a manpower request."""

    status: JobStatus


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    department_id: int
    department: DepartmentRead | None = None
    description: str
    requirements: str
    openings: int
    status: JobStatus
    created_by_user_id: int | None = None
    created_at: datetime
    updated_at: datetime


class JobListResponse(BaseModel):
    items: list[JobRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


# ---------------------------------------------------------------------------
# Candidates / applications
# ---------------------------------------------------------------------------

class ApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int
    job_title: str | None = None
    candidate_id: int
    candidate_name: str | None = None
    status: ApplicationStatus
    ai_score: float | None = None
    score_breakdown: dict | None = None
    screening_reasoning: str | None = None
    applied_at: datetime


class CandidateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: EmailStr
    phone: str | None = None
    resume_path: str | None = None
    source: str | None = None
    applications: list[ApplicationRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CandidateListResponse(BaseModel):
    items: list[CandidateRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


class CandidateCreatedResponse(BaseModel):
    candidate: CandidateRead
    application: ApplicationRead


# ---------------------------------------------------------------------------
# Screening and interviews
# ---------------------------------------------------------------------------

class ScreeningResponse(BaseModel):
    application: ApplicationRead
    screening: ScreeningResult


class CandidateScreenRequest(BaseModel):
    job_id: int = Field(ge=1)


class InterviewCreate(BaseModel):
    job_id: int = Field(ge=1)
    scheduled_at: datetime
    mode: str = Field(default="video", min_length=2, max_length=40)
    interviewer_name: str = Field(min_length=2, max_length=150)


class InterviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    candidate_id: int | None = None
    job_id: int | None = None
    candidate_name: str | None = None
    scheduled_at: datetime
    mode: str
    interviewer_name: str
    status: InterviewStatus
    feedback: str | None = None
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Offers
# ---------------------------------------------------------------------------

class OfferDraftRequest(BaseModel):
    ctc: float = Field(gt=0, le=100_000_000)
    joining_date: date
    draft_text: str | None = Field(default=None, max_length=8000)


class OfferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    candidate_id: int | None = None
    candidate_name: str | None = None
    job_id: int | None = None
    job_title: str | None = None
    ctc: float
    joining_date: date
    status: OfferStatus
    draft_text: str | None = None
    approval_id: int | None = None
    created_at: datetime
    updated_at: datetime


class OfferSendResponse(BaseModel):
    offer: OfferRead
    approval: ApprovalRead
    workflow: WorkflowRunRead


class OfferRespondRequest(BaseModel):
    """The candidate's response to a sent offer."""

    response: Literal["accepted", "declined"]


class OfferListResponse(BaseModel):
    items: list[OfferRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
