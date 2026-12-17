"""Shared Pydantic response helpers."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Message(BaseModel):
    detail: str


class PageMeta(BaseModel):
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
