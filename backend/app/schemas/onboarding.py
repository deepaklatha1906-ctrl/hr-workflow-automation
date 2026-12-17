"""Onboarding checklist and task schemas."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.core.constants import OnboardingStatus


class OnboardingTaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    checklist_id: int
    title: str
    owner: str
    due_date: date | None = None
    status: OnboardingStatus
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class OnboardingTaskUpdate(BaseModel):
    status: OnboardingStatus


class OnboardingChecklistRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    employee_name: str | None = None
    employee_code: str | None = None
    start_date: date
    status: OnboardingStatus
    completed_at: datetime | None = None
    tasks: list[OnboardingTaskRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class OnboardingTaskSeed(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    owner: str = Field(default="HR", min_length=1, max_length=100)
    due_date: date | None = None


class OnboardingChecklistCreate(BaseModel):
    employee_id: int = Field(ge=1)
    start_date: date
    tasks: list[OnboardingTaskSeed] | None = None


class OnboardingChecklistListResponse(BaseModel):
    items: list[OnboardingChecklistRead]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
