"""Recruitment service: jobs, resumes, screening, interviews and offer gate.

Screening and offer drafting are automatic (audited) actions. Sending an offer
is the one gated action in this phase: it always opens an ``offer.send``
approval, and the offer only becomes ``sent`` after HR approves.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.agents.recruitment import RecruitmentAgent
from app.approvals.engine import get_approval
from app.audit.service import record_audit
from app.core.config import get_settings
from app.core.constants import (
    ACTION_OFFER_SEND,
    ApplicationStatus,
    ApprovalStatus,
    InterviewStatus,
    JobStatus,
    OfferStatus,
)
from app.core.errors import (
    RecruitmentConflict,
    ResourceNotFound,
    ValidationAppError,
)
from app.models.approval import Approval
from app.models.employee import Department
from app.models.recruitment import Application, Candidate, Interview, Job, Offer
from app.models.workflow_run import WorkflowRun
from app.orchestrator import events
from app.orchestrator.service import start_approval_workflow
from app.schemas.agent_io import ScreeningResult
from app.schemas.recruitment import (
    ApplicationRead,
    CandidateCreatedResponse,
    CandidateListResponse,
    CandidateRead,
    InterviewRead,
    JobListResponse,
    JobRead,
    OfferListResponse,
    OfferRead,
)
from app.services.resume_parser import normalize_resume_text, parse_resume_bytes
from app.services.scheduling import validate_interview

_OFFER_CLOSED = {
    OfferStatus.SENT,
    OfferStatus.ACCEPTED,
    OfferStatus.DECLINED,
    OfferStatus.REJECTED,
    OfferStatus.EXPIRED,
}
_APPLICATION_CLOSED = {
    ApplicationStatus.HIRED,
    ApplicationStatus.REJECTED,
    ApplicationStatus.WITHDRAWN,
}


@dataclass
class CandidateCreated:
    candidate: Candidate
    application: Application


@dataclass
class ScreeningSubmission:
    application: Application
    screening: ScreeningResult


@dataclass
class OfferGate:
    offer: Offer
    approval: Approval
    run: WorkflowRun


# ---------------------------------------------------------------------------
# Resume storage
# ---------------------------------------------------------------------------

def _store_resume_text(text: str) -> str:
    """Persist resume text locally and return a backend-relative path."""
    settings = get_settings()
    target = settings.resolved_resume_dir / f"resume-{uuid4().hex}.txt"
    target.write_text(text, encoding="utf-8")
    try:
        return target.relative_to(settings.backend_dir).as_posix()
    except ValueError:  # pragma: no cover - only if configured outside backend
        return str(target)


def read_resume_text(resume_path: str | None) -> str | None:
    """Read stored resume text (PDF or TXT) for screening."""
    if not resume_path:
        return None
    settings = get_settings()
    path = Path(resume_path)
    if not path.is_absolute():
        path = settings.backend_dir / path
    if not path.exists():
        return None
    if path.suffix.lower() == ".pdf":
        return parse_resume_bytes(path.read_bytes(), filename=path.name)
    return normalize_resume_text(path.read_text(encoding="utf-8", errors="replace"))


# ---------------------------------------------------------------------------
# Serialisation helpers
# ---------------------------------------------------------------------------

def application_read(application: Application) -> ApplicationRead:
    data = ApplicationRead.model_validate(application)
    if application.job is not None:
        data.job_title = application.job.title
    if application.candidate is not None:
        data.candidate_name = application.candidate.full_name
    return data


def candidate_read(candidate: Candidate) -> CandidateRead:
    data = CandidateRead.model_validate(candidate)
    applications = []
    for application in sorted(
        candidate.applications, key=lambda row: (row.applied_at, row.id), reverse=True
    ):
        applications.append(application_read(application))
    data.applications = applications
    return data


def offer_read(offer: Offer) -> OfferRead:
    data = OfferRead.model_validate(offer)
    application = offer.application
    if application is not None:
        data.application_id = application.id
        data.candidate_id = application.candidate_id
        data.job_id = application.job_id
        if application.candidate is not None:
            data.candidate_name = application.candidate.full_name
        if application.job is not None:
            data.job_title = application.job.title
    return data


def interview_read(interview: Interview) -> InterviewRead:
    data = InterviewRead.model_validate(interview)
    application = interview.application
    if application is not None:
        data.candidate_id = application.candidate_id
        data.job_id = application.job_id
        if application.candidate is not None:
            data.candidate_name = application.candidate.full_name
    return data


# ---------------------------------------------------------------------------
# Jobs
# ---------------------------------------------------------------------------

def create_job(
    db: Session,
    *,
    title: str,
    department_id: int,
    description: str,
    requirements: str,
    openings: int,
    status: JobStatus,
    created_by_user_id: int | None,
) -> Job:
    if db.get(Department, department_id) is None:
        raise ResourceNotFound(f"Department {department_id} not found")

    job = Job(
        title=title.strip(),
        department_id=department_id,
        description=description.strip(),
        requirements=requirements.strip(),
        openings=openings,
        status=status,
        created_by_user_id=created_by_user_id,
    )
    db.add(job)
    db.flush()
    record_audit(
        db,
        action="job.created",
        actor_user_id=created_by_user_id,
        entity_type="job",
        entity_id=job.id,
        details={
            "job_id": job.id,
            "title": job.title[:150],
            "department_id": department_id,
            "openings": openings,
            "status": status.value,
        },
    )
    db.commit()
    db.refresh(job)
    return job


def update_job_status(
    db: Session,
    *,
    job_id: int,
    status: JobStatus,
    actor_user_id: int | None,
) -> Job:
    """Change a job's status (open/closed/on hold/draft) and audit it."""
    job = db.get(Job, job_id)
    if job is None:
        raise ResourceNotFound(f"Job {job_id} not found")

    previous = job.status
    if previous == status:
        return job

    job.status = status
    db.flush()
    record_audit(
        db,
        action="job.status.changed",
        actor_user_id=actor_user_id,
        entity_type="job",
        entity_id=job.id,
        details={
            "job_id": job.id,
            "title": job.title[:150],
            "from": previous.value,
            "to": status.value,
        },
    )
    db.commit()
    db.refresh(job)
    return job


def list_jobs(
    db: Session,
    *,
    department_id: int | None = None,
    status: JobStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> JobListResponse:
    filters = []
    if department_id is not None:
        filters.append(Job.department_id == department_id)
    if status is not None:
        filters.append(Job.status == status)

    total = db.scalar(select(func.count()).select_from(Job).where(*filters)) or 0
    rows = db.scalars(
        select(Job)
        .where(*filters)
        .options(selectinload(Job.department))
        .order_by(Job.created_at.desc(), Job.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return JobListResponse(
        items=[JobRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------------------
# Candidates and applications
# ---------------------------------------------------------------------------

def get_candidate(db: Session, candidate_id: int) -> Candidate:
    candidate = db.scalar(
        select(Candidate)
        .where(Candidate.id == candidate_id)
        .options(
            selectinload(Candidate.applications).selectinload(Application.job),
        )
    )
    if candidate is None:
        raise ResourceNotFound(f"Candidate {candidate_id} not found")
    return candidate


def _get_application(db: Session, candidate_id: int, job_id: int) -> Application:
    application = db.scalar(
        select(Application)
        .where(
            Application.candidate_id == candidate_id,
            Application.job_id == job_id,
        )
        .options(
            selectinload(Application.job).selectinload(Job.department),
            selectinload(Application.candidate),
        )
    )
    if application is None:
        raise ResourceNotFound(
            f"Candidate {candidate_id} has no application for job {job_id}"
        )
    return application


def create_candidate(
    db: Session,
    *,
    full_name: str,
    email: str,
    job_id: int,
    phone: str | None,
    source: str | None,
    resume_text: str | None,
    resume_bytes: bytes | None,
    resume_filename: str | None,
    requested_by_user_id: int | None,
) -> CandidateCreated:
    """Create a candidate and their first application, storing resume text."""
    name = (full_name or "").strip()
    if len(name) < 2:
        raise ValidationAppError("full_name must be at least 2 characters")
    normalised_email = (email or "").strip().lower()
    if not normalised_email:
        raise ValidationAppError("email is required")

    if db.get(Job, job_id) is None:
        raise ResourceNotFound(f"Job {job_id} not found")
    if db.scalar(select(Candidate.id).where(Candidate.email == normalised_email)):
        raise RecruitmentConflict("A candidate with this email already exists")

    if resume_bytes:
        parsed = parse_resume_bytes(resume_bytes, filename=resume_filename)
    elif resume_text and resume_text.strip():
        parsed = normalize_resume_text(resume_text)
        if len(parsed) < 20:
            raise ValidationAppError("resume_text is too short to screen")
    else:
        raise ValidationAppError("Upload a PDF/TXT resume or provide resume_text")

    candidate = Candidate(
        full_name=name,
        email=normalised_email,
        phone=(phone or "").strip() or None,
        source=(source or "").strip() or None,
    )
    db.add(candidate)
    db.flush()
    candidate.resume_path = _store_resume_text(parsed)

    application = Application(
        job_id=job_id,
        candidate_id=candidate.id,
        status=ApplicationStatus.APPLIED,
    )
    db.add(application)
    db.flush()

    record_audit(
        db,
        action="candidate.created",
        actor_user_id=requested_by_user_id,
        entity_type="candidate",
        entity_id=candidate.id,
        details={
            "candidate_id": candidate.id,
            "job_id": job_id,
            "application_id": application.id,
            "source": candidate.source,
        },
    )
    db.commit()
    candidate = get_candidate(db, candidate.id)
    application = _get_application(db, candidate.id, job_id)
    return CandidateCreated(candidate=candidate, application=application)


def list_candidates(
    db: Session,
    *,
    job_id: int | None = None,
    status: ApplicationStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> CandidateListResponse:
    filters = []
    if job_id is not None or status is not None:
        app_filters = [Application.candidate_id == Candidate.id]
        if job_id is not None:
            app_filters.append(Application.job_id == job_id)
        if status is not None:
            app_filters.append(Application.status == status)
        filters.append(select(Application.id).where(*app_filters).exists())

    total = (
        db.scalar(select(func.count()).select_from(Candidate).where(*filters)) or 0
    )
    rows = db.scalars(
        select(Candidate)
        .where(*filters)
        .options(selectinload(Candidate.applications).selectinload(Application.job))
        .order_by(Candidate.created_at.desc(), Candidate.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return CandidateListResponse(
        items=[candidate_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------------------
# Screening
# ---------------------------------------------------------------------------

def screen_candidate(
    db: Session,
    *,
    candidate_id: int,
    job_id: int,
    requested_by_user_id: int | None,
) -> ScreeningSubmission:
    application = _get_application(db, candidate_id, job_id)
    resume_text = read_resume_text(application.candidate.resume_path)
    if not resume_text:
        raise ValidationAppError(
            "This candidate has no readable resume on file; upload one first"
        )

    screening = RecruitmentAgent(db).screen_application(application, resume_text)

    application.ai_score = screening.score
    application.score_breakdown = screening.breakdown.model_dump()
    application.screening_reasoning = screening.reasoning
    if application.status in (ApplicationStatus.APPLIED, ApplicationStatus.SCREENING):
        if screening.recommendation == "shortlist":
            application.status = ApplicationStatus.SHORTLISTED
        elif screening.recommendation == "reject":
            application.status = ApplicationStatus.REJECTED
        else:
            application.status = ApplicationStatus.SCREENING
    db.flush()

    record_audit(
        db,
        action="agent.recommendation",
        actor_user_id=requested_by_user_id,
        entity_type="application",
        entity_id=application.id,
        details={
            "agent": RecruitmentAgent(db).agent_name,
            "candidate_id": application.candidate_id,
            "job_id": application.job_id,
            "score": screening.score,
            "recommendation": screening.recommendation,
            "rationale_source": screening.rationale_source,
        },
    )
    record_audit(
        db,
        action="candidate.screened",
        actor_user_id=requested_by_user_id,
        entity_type="application",
        entity_id=application.id,
        details={
            "application_id": application.id,
            "candidate_id": application.candidate_id,
            "job_id": application.job_id,
            "score": screening.score,
            "breakdown": screening.breakdown.model_dump(),
            "matched_skills": screening.matched_skills,
            "missing_skills": screening.missing_skills,
            "recommendation": screening.recommendation,
            "new_status": application.status.value,
        },
    )
    db.commit()
    db.refresh(application)
    return ScreeningSubmission(application=application, screening=screening)


# ---------------------------------------------------------------------------
# Interviews
# ---------------------------------------------------------------------------

def schedule_interview(
    db: Session,
    *,
    candidate_id: int,
    job_id: int,
    scheduled_at,
    mode: str,
    interviewer_name: str,
    requested_by_user_id: int | None,
) -> Interview:
    application = _get_application(db, candidate_id, job_id)
    if application.status in _APPLICATION_CLOSED:
        raise RecruitmentConflict(
            f"Application {application.id} is {application.status.value}; "
            "interviews cannot be scheduled"
        )
    normalised_mode = validate_interview(
        scheduled_at=scheduled_at,
        mode=mode,
        interviewer_name=interviewer_name,
    )

    interview = Interview(
        application_id=application.id,
        scheduled_at=scheduled_at,
        mode=normalised_mode,
        interviewer_name=interviewer_name.strip(),
        status=InterviewStatus.SCHEDULED,
    )
    db.add(interview)
    db.flush()

    if application.status in (
        ApplicationStatus.APPLIED,
        ApplicationStatus.SCREENING,
        ApplicationStatus.SHORTLISTED,
    ):
        application.status = ApplicationStatus.INTERVIEW
    db.flush()

    record_audit(
        db,
        action="interview.scheduled",
        actor_user_id=requested_by_user_id,
        entity_type="application",
        entity_id=application.id,
        details={
            "interview_id": interview.id,
            "application_id": application.id,
            "candidate_id": application.candidate_id,
            "job_id": application.job_id,
            "scheduled_at": interview.scheduled_at.isoformat(),
            "mode": interview.mode,
            "interviewer_name": interview.interviewer_name,
        },
    )
    db.commit()
    db.refresh(interview)
    return interview


# ---------------------------------------------------------------------------
# Offers: draft (automatic) and send (gated)
# ---------------------------------------------------------------------------

def _offer_options():
    """Eager-load the application -> candidate/job/department chain."""
    return (
        selectinload(Offer.application).selectinload(Application.candidate),
        selectinload(Offer.application)
        .selectinload(Application.job)
        .selectinload(Job.department),
    )


def _get_offer(db: Session, offer_id: int) -> Offer:
    offer = db.scalar(
        select(Offer)
        .where(Offer.id == offer_id)
        .options(*_offer_options())
    )
    if offer is None:
        raise ResourceNotFound(f"Offer {offer_id} not found")
    return offer


def list_offers(
    db: Session,
    *,
    application_id: int | None = None,
    status: OfferStatus | None = None,
    page: int = 1,
    page_size: int = 20,
) -> OfferListResponse:
    """List offers, newest first (needed by the recruitment UI)."""
    filters = []
    if application_id is not None:
        filters.append(Offer.application_id == application_id)
    if status is not None:
        filters.append(Offer.status == status)

    total = db.scalar(select(func.count()).select_from(Offer).where(*filters)) or 0
    rows = db.scalars(
        select(Offer)
        .where(*filters)
        .options(*_offer_options())
        .order_by(Offer.created_at.desc(), Offer.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return OfferListResponse(
        items=[offer_read(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def draft_offer(
    db: Session,
    *,
    application_id: int,
    ctc: float,
    joining_date: date,
    draft_text: str | None,
    requested_by_user_id: int | None,
) -> Offer:
    application = db.scalar(
        select(Application)
        .where(Application.id == application_id)
        .options(
            selectinload(Application.candidate),
            selectinload(Application.job).selectinload(Job.department),
        )
    )
    if application is None:
        raise ResourceNotFound(f"Application {application_id} not found")
    if application.status in _APPLICATION_CLOSED:
        raise RecruitmentConflict(
            f"Application {application.id} is {application.status.value}; "
            "an offer cannot be drafted"
        )
    if ctc <= 0:
        raise ValidationAppError("ctc must be greater than zero")

    offer = db.scalar(select(Offer).where(Offer.application_id == application.id))
    if offer is not None:
        if offer.status in _OFFER_CLOSED:
            raise RecruitmentConflict(
                f"Offer {offer.id} is {offer.status.value} and cannot be edited"
            )
        if offer.status == OfferStatus.PENDING_APPROVAL and offer.approval_id:
            approval = db.get(Approval, offer.approval_id)
            if approval is not None and approval.status == ApprovalStatus.PENDING:
                raise RecruitmentConflict(
                    f"Offer {offer.id} is awaiting HR approval; decide it first"
                )

    text = (draft_text or "").strip()
    if not text:
        text = RecruitmentAgent(db).draft_offer_text(
            application, ctc=ctc, joining_date=joining_date
        )

    if offer is None:
        offer = Offer(
            application_id=application.id,
            ctc=Decimal(str(ctc)),
            joining_date=joining_date,
            status=OfferStatus.DRAFT,
            draft_text=text,
        )
        db.add(offer)
        db.flush()
    else:
        offer.ctc = Decimal(str(ctc))
        offer.joining_date = joining_date
        offer.status = OfferStatus.DRAFT
        offer.draft_text = text
        db.flush()

    record_audit(
        db,
        action="offer.drafted",
        actor_user_id=requested_by_user_id,
        entity_type="offer",
        entity_id=offer.id,
        details={
            "offer_id": offer.id,
            "application_id": application.id,
            "candidate_id": application.candidate_id,
            "job_id": application.job_id,
            "ctc": float(offer.ctc),
            "joining_date": offer.joining_date.isoformat(),
        },
    )
    db.commit()
    return _get_offer(db, offer.id)


def open_offer_send_gate(
    db: Session,
    *,
    offer_id: int,
    requested_by_user_id: int | None,
) -> OfferGate:
    offer = _get_offer(db, offer_id)
    if offer.status in _OFFER_CLOSED:
        raise RecruitmentConflict(
            f"Offer {offer.id} is {offer.status.value}; it cannot be sent again"
        )

    if offer.status == OfferStatus.PENDING_APPROVAL and offer.approval_id:
        approval = get_approval(db, offer.approval_id)
        if approval.status == ApprovalStatus.PENDING:
            run = db.get(WorkflowRun, approval.workflow_run_id)
            if run is None:  # pragma: no cover - FK guarantees it exists
                raise ResourceNotFound(
                    f"Workflow for approval {approval.id} not found"
                )
            return OfferGate(offer=offer, approval=approval, run=run)

    application = offer.application
    if application is None:  # pragma: no cover - FK guarantees it exists
        raise ResourceNotFound(f"Application {offer.application_id} not found")
    if application.status in _APPLICATION_CLOSED:
        raise RecruitmentConflict(
            f"Application {application.id} is {application.status.value}; "
            "an offer cannot be sent"
        )

    payload = {
        "offer_id": offer.id,
        "application_id": application.id,
        "candidate_id": application.candidate_id,
        "candidate_name": (
            application.candidate.full_name if application.candidate else None
        ),
        "job_id": application.job_id,
        "job_title": application.job.title if application.job else None,
        "ctc": float(offer.ctc),
        "joining_date": offer.joining_date.isoformat(),
        "draft_text": offer.draft_text,
    }
    run, approval = start_approval_workflow(
        db,
        workflow_type="offer_send",
        action_type=ACTION_OFFER_SEND,
        payload=payload,
        requested_by_agent=RecruitmentAgent(db).agent_name,
        entity_type="offer",
        entity_id=offer.id,
        requested_by_user_id=requested_by_user_id,
    )
    offer.status = OfferStatus.PENDING_APPROVAL
    offer.approval_id = approval.id
    db.flush()
    record_audit(
        db,
        action="offer.send_gate_opened",
        actor_user_id=requested_by_user_id,
        entity_type="offer",
        entity_id=offer.id,
        workflow_run_id=run.id,
        details={
            "offer_id": offer.id,
            "application_id": application.id,
            "approval_id": approval.id,
            "thread_id": run.thread_id,
        },
    )

    # The routing table records why the send handoff waits for HR: the rule for
    # offer.send.requested requires approval, so it is audited as blocked now.
    from app.orchestrator.handoff import dispatch_event

    dispatch_event(
        db,
        trigger_event=events.OFFER_SEND_REQUESTED,
        context={
            "status": "pending_approval",
            "approval_status": approval.status.value,
            "offer_id": offer.id,
            "application_id": application.id,
        },
        actor_user_id=requested_by_user_id,
        workflow_run_id=run.id,
        entity_type="offer",
        entity_id=offer.id,
    )

    db.commit()
    db.refresh(offer)
    db.refresh(approval)
    db.refresh(run)
    return OfferGate(offer=offer, approval=approval, run=run)


# ---------------------------------------------------------------------------
# Approval handlers
# ---------------------------------------------------------------------------

def apply_offer_send(
    db: Session,
    approval: Approval,
    payload: dict,
) -> dict:
    """Gated side effect: mark the offer sent only after HR approval."""
    offer_id = payload.get("offer_id")
    if not offer_id:
        raise ValidationAppError("offer_id is missing from the approval payload")
    offer = db.get(Offer, int(offer_id))
    if offer is None:
        raise ResourceNotFound(f"Offer {offer_id} not found")

    if payload.get("ctc") is not None:
        offer.ctc = Decimal(str(payload["ctc"]))
    if payload.get("joining_date"):
        offer.joining_date = date.fromisoformat(str(payload["joining_date"]))
    if payload.get("draft_text"):
        offer.draft_text = str(payload["draft_text"])

    offer.status = OfferStatus.SENT
    offer.approval_id = approval.id

    application = db.get(Application, offer.application_id)
    if application is not None:
        application.status = ApplicationStatus.OFFER
    db.flush()

    record_audit(
        db,
        action="offer.sent",
        actor_user_id=approval.decided_by,
        entity_type="offer",
        entity_id=offer.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "offer_id": offer.id,
            "application_id": offer.application_id,
            "approval_id": approval.id,
            "candidate_id": application.candidate_id if application else None,
            "ctc": float(offer.ctc),
            "joining_date": offer.joining_date.isoformat(),
        },
    )
    return {
        "status": "sent",
        "offer_id": offer.id,
        "application_id": offer.application_id,
        "offer_status": offer.status.value,
        "application_status": application.status.value if application else None,
    }


def apply_offer_send_rejection(
    db: Session,
    approval: Approval,
    payload: dict,
) -> dict:
    """Rejection callback: close the offer/application with no send side effect."""
    offer_id = payload.get("offer_id")
    if not offer_id:
        return {"status": "rejected", "reason": "no_offer_id"}
    offer = db.get(Offer, int(offer_id))
    if offer is None:
        return {"status": "rejected", "reason": "offer_not_found"}

    offer.status = OfferStatus.REJECTED
    application = db.get(Application, offer.application_id)
    if application is not None:
        application.status = ApplicationStatus.REJECTED
        application.screening_reasoning = (
            "Offer send rejected by HR; candidate closed without a handoff."
        )
    db.flush()

    record_audit(
        db,
        action="offer.send_rejected",
        actor_user_id=approval.decided_by,
        entity_type="offer",
        entity_id=offer.id,
        workflow_run_id=approval.workflow_run_id,
        details={
            "offer_id": offer.id,
            "application_id": offer.application_id,
            "approval_id": approval.id,
        },
    )

    # Close the candidate through the declarative routing table as well.
    from app.orchestrator.handoff import dispatch_event

    dispatch_event(
        db,
        trigger_event=events.OFFER_REJECTED,
        context={
            "status": offer.status.value,
            "approval_id": approval.id,
            "approval_status": approval.status.value,
            "offer_id": offer.id,
            "application_id": offer.application_id,
        },
        actor_user_id=approval.decided_by,
        workflow_run_id=approval.workflow_run_id,
        entity_type="offer",
        entity_id=offer.id,
    )
    return {
        "status": "rejected",
        "offer_id": offer.id,
        "application_id": offer.application_id,
        "offer_status": offer.status.value,
    }


def respond_to_offer(
    db: Session,
    *,
    offer_id: int,
    response: str,
    requested_by_user_id: int | None,
) -> Offer:
    """Record the candidate's acceptance or decline and route the handoff.

    Only a ``sent`` offer can receive a response. Acceptance is routed through
    the ``offer.accepted`` handoff rule (HR Operations creates the employee and
    onboarding checklist); decline closes the application with no handoff.
    """
    if response not in {"accepted", "declined"}:
        raise ValidationAppError("response must be 'accepted' or 'declined'")

    offer = _get_offer(db, offer_id)
    if offer.status != OfferStatus.SENT:
        raise RecruitmentConflict(
            f"Offer {offer.id} is {offer.status.value}; only a sent offer can be "
            "accepted or declined"
        )

    accepted = response == "accepted"
    offer.status = OfferStatus.ACCEPTED if accepted else OfferStatus.DECLINED
    application = db.get(Application, offer.application_id)
    if application is None:  # pragma: no cover - FK guarantees it exists
        raise ResourceNotFound(f"Application {offer.application_id} not found")
    if not accepted:
        application.status = ApplicationStatus.WITHDRAWN
    db.flush()

    record_audit(
        db,
        action="offer.accepted" if accepted else "offer.declined",
        actor_user_id=requested_by_user_id,
        entity_type="offer",
        entity_id=offer.id,
        details={
            "offer_id": offer.id,
            "application_id": application.id,
            "candidate_id": application.candidate_id,
            "job_id": application.job_id,
            "status": response,
            "candidate_response": response,
        },
    )

    from app.orchestrator.handoff import dispatch_event

    dispatch_event(
        db,
        trigger_event=events.offer_response_event(response),
        context={
            "status": response,
            "candidate_response": response,
            "offer_id": offer.id,
            "application_id": application.id,
            "candidate_id": application.candidate_id,
            "job_id": application.job_id,
            "joining_date": offer.joining_date.isoformat(),
        },
        actor_user_id=requested_by_user_id,
        entity_type="offer",
        entity_id=offer.id,
    )

    db.commit()
    return _get_offer(db, offer.id)
