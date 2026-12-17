"""Recruitment endpoints: jobs, candidates, screening, interviews and offers."""

from __future__ import annotations

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    UploadFile,
    status,
)
from pydantic import EmailStr
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.approvals.policies import APPROVER_ROLES
from app.core.constants import ApplicationStatus, JobStatus, OfferStatus
from app.db.session import get_db
from app.models.user import User
from app.schemas.approval import ApprovalRead
from app.schemas.recruitment import (
    CandidateCreatedResponse,
    CandidateListResponse,
    CandidateScreenRequest,
    InterviewCreate,
    InterviewRead,
    JobCreate,
    JobListResponse,
    JobRead,
    JobStatusUpdate,
    OfferDraftRequest,
    OfferListResponse,
    OfferRead,
    OfferRespondRequest,
    OfferSendResponse,
    ScreeningResponse,
)
from app.schemas.workflow import WorkflowRunRead
from app.services.recruitment import (
    application_read,
    candidate_read,
    create_candidate,
    create_job,
    draft_offer,
    interview_read,
    list_candidates,
    list_jobs,
    list_offers,
    offer_read,
    open_offer_send_gate,
    respond_to_offer,
    schedule_interview,
    screen_candidate,
    update_job_status,
)

router = APIRouter(prefix="/recruitment", tags=["recruitment"])


# ---------------------------------------------------------------------------
# Jobs / manpower requests
# ---------------------------------------------------------------------------

@router.get(
    "/jobs",
    response_model=JobListResponse,
    summary="List jobs and manpower requests",
)
def list_jobs_endpoint(
    department_id: int | None = Query(default=None, ge=1),
    status_filter: JobStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> JobListResponse:
    return list_jobs(
        db,
        department_id=department_id,
        status=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/jobs",
    response_model=JobRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a job / manpower request",
)
def create_job_endpoint(
    body: JobCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> JobRead:
    job = create_job(
        db,
        title=body.title,
        department_id=body.department_id,
        description=body.description,
        requirements=body.requirements,
        openings=body.openings,
        status=body.status,
        created_by_user_id=current_user.id,
    )
    return JobRead.model_validate(job)


@router.patch(
    "/jobs/{job_id}",
    response_model=JobRead,
    summary="Update a job's status (open / closed / on hold / draft)",
)
def update_job_endpoint(
    job_id: int,
    body: JobStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> JobRead:
    job = update_job_status(
        db,
        job_id=job_id,
        status=body.status,
        actor_user_id=current_user.id,
    )
    return JobRead.model_validate(job)


# ---------------------------------------------------------------------------
# Candidates
# ---------------------------------------------------------------------------

@router.get(
    "/candidates",
    response_model=CandidateListResponse,
    summary="List candidates and their applications",
)
def list_candidates_endpoint(
    job_id: int | None = Query(default=None, ge=1),
    status_filter: ApplicationStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> CandidateListResponse:
    return list_candidates(
        db,
        job_id=job_id,
        status=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/candidates",
    response_model=CandidateCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a candidate from an uploaded PDF/TXT resume or text",
)
async def create_candidate_endpoint(
    full_name: str = Form(..., min_length=2, max_length=150),
    email: EmailStr = Form(...),
    job_id: int = Form(..., ge=1),
    phone: str | None = Form(default=None, max_length=30),
    source: str | None = Form(default=None, max_length=80),
    resume_text: str | None = Form(default=None, max_length=20000),
    resume_file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> CandidateCreatedResponse:
    resume_bytes = await resume_file.read() if resume_file is not None else None
    created = create_candidate(
        db,
        full_name=full_name,
        email=str(email),
        job_id=job_id,
        phone=phone,
        source=source,
        resume_text=resume_text,
        resume_bytes=resume_bytes,
        resume_filename=resume_file.filename if resume_file is not None else None,
        requested_by_user_id=current_user.id,
    )
    return CandidateCreatedResponse(
        candidate=candidate_read(created.candidate),
        application=application_read(created.application),
    )


@router.post(
    "/candidates/{candidate_id}/screen",
    response_model=ScreeningResponse,
    summary="Screen a candidate's resume for a job (validated rubric score)",
)
def screen_candidate_endpoint(
    candidate_id: int,
    body: CandidateScreenRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> ScreeningResponse:
    submission = screen_candidate(
        db,
        candidate_id=candidate_id,
        job_id=body.job_id,
        requested_by_user_id=current_user.id,
    )
    return ScreeningResponse(
        application=application_read(submission.application),
        screening=submission.screening,
    )


@router.post(
    "/candidates/{candidate_id}/interviews",
    response_model=InterviewRead,
    status_code=status.HTTP_201_CREATED,
    summary="Schedule an interview for a candidate's application",
)
def schedule_interview_endpoint(
    candidate_id: int,
    body: InterviewCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> InterviewRead:
    interview = schedule_interview(
        db,
        candidate_id=candidate_id,
        job_id=body.job_id,
        scheduled_at=body.scheduled_at,
        mode=body.mode,
        interviewer_name=body.interviewer_name,
        requested_by_user_id=current_user.id,
    )
    return interview_read(interview)


# ---------------------------------------------------------------------------
# Offers
# ---------------------------------------------------------------------------

@router.get(
    "/offers",
    response_model=OfferListResponse,
    summary="List offers with their application/candidate context",
)
def list_offers_endpoint(
    application_id: int | None = Query(default=None, ge=1),
    status_filter: OfferStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> OfferListResponse:
    return list_offers(
        db,
        application_id=application_id,
        status=status_filter,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/offers/{application_id}/draft",
    response_model=OfferRead,
    summary="Create or update a draft offer for an application",
)
def draft_offer_endpoint(
    application_id: int,
    body: OfferDraftRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> OfferRead:
    offer = draft_offer(
        db,
        application_id=application_id,
        ctc=body.ctc,
        joining_date=body.joining_date,
        draft_text=body.draft_text,
        requested_by_user_id=current_user.id,
    )
    return offer_read(offer)


@router.post(
    "/offers/{offer_id}/send",
    response_model=OfferSendResponse,
    summary="Open the offer.send approval gate (never sends directly)",
)
def send_offer_endpoint(
    offer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> OfferSendResponse:
    gate = open_offer_send_gate(
        db,
        offer_id=offer_id,
        requested_by_user_id=current_user.id,
    )
    return OfferSendResponse(
        offer=offer_read(gate.offer),
        approval=ApprovalRead.model_validate(gate.approval),
        workflow=WorkflowRunRead.model_validate(gate.run),
    )


@router.post(
    "/offers/{offer_id}/respond",
    response_model=OfferRead,
    summary="Record the candidate's accepted/declined response and route the handoff",
)
def respond_offer_endpoint(
    offer_id: int,
    body: OfferRespondRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> OfferRead:
    offer = respond_to_offer(
        db,
        offer_id=offer_id,
        response=body.response,
        requested_by_user_id=current_user.id,
    )
    return offer_read(offer)

