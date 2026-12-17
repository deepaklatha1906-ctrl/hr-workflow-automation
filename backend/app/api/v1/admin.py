"""HR-admin-only administration endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.constants import UserRole
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import UserSummary

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get(
    "/users",
    response_model=list[UserSummary],
    summary="List application users (HR admin only)",
)
def list_users(
    db: Session = Depends(get_db),
    _current_user: User = Depends(require_roles(UserRole.HR_ADMIN)),
) -> list[UserSummary]:
    users = db.scalars(select(User).order_by(User.id)).all()
    return [UserSummary.model_validate(user) for user in users]
