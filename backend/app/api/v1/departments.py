"""Department lookup endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.employee import Department
from app.models.user import User
from app.schemas.employee import DepartmentRead

router = APIRouter(prefix="/departments", tags=["departments"])


@router.get("", response_model=list[DepartmentRead], summary="List departments")
def list_departments(
    db: Session = Depends(get_db),
    _current_user: User = Depends(get_current_user),
) -> list[DepartmentRead]:
    departments = db.scalars(select(Department).order_by(Department.name)).all()
    return [DepartmentRead.model_validate(department) for department in departments]
