"""Onboarding checklist and task endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.agents.hr_ops import HROpsAgent
from app.approvals.policies import APPROVER_ROLES
from app.core.constants import OnboardingStatus
from app.db.session import get_db
from app.models.user import User
from app.schemas.onboarding import (
    OnboardingChecklistCreate,
    OnboardingChecklistListResponse,
    OnboardingChecklistRead,
    OnboardingTaskRead,
    OnboardingTaskUpdate,
)
from app.services.onboarding import (
    checklist_read,
    get_checklist,
    list_checklists,
)

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get(
    "/checklists",
    response_model=OnboardingChecklistListResponse,
    summary="List onboarding checklists",
)
def list_checklists_endpoint(
    employee_id: int | None = Query(default=None, ge=1),
    status_filter: OnboardingStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> OnboardingChecklistListResponse:
    return list_checklists(
        db,
        employee_id=employee_id,
        status=status_filter,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/checklists/{checklist_id}",
    response_model=OnboardingChecklistRead,
    summary="Onboarding checklist detail",
)
def get_checklist_endpoint(
    checklist_id: int,
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> OnboardingChecklistRead:
    return checklist_read(get_checklist(db, checklist_id))


@router.post(
    "/checklists",
    response_model=OnboardingChecklistRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create an onboarding checklist",
)
def create_checklist_endpoint(
    body: OnboardingChecklistCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> OnboardingChecklistRead:
    checklist = HROpsAgent(db).start_onboarding(
        employee_id=body.employee_id,
        start_date=body.start_date,
        actor_user_id=current_user.id,
        tasks=[task.model_dump() for task in body.tasks] if body.tasks else None,
    )
    return checklist_read(checklist)


@router.patch(
    "/tasks/{task_id}",
    response_model=OnboardingTaskRead,
    summary="Update an onboarding task status",
)
def update_task_endpoint(
    task_id: int,
    body: OnboardingTaskUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVER_ROLES)),
) -> OnboardingTaskRead:
    task = HROpsAgent(db).complete_task(
        task_id=task_id,
        status=body.status,
        actor_user_id=current_user.id,
    )
    return OnboardingTaskRead.model_validate(task)
