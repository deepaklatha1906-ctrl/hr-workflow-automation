"""Thin base class shared by the specialist HR agents.

Agents are pure-ish services: they read the database, validate, and return a
Pydantic proposal. They never write gated side effects; the orchestrator and
approval engine own that boundary.
"""

from __future__ import annotations

from app.core.constants import AgentName
from sqlalchemy.orm import Session


class BaseAgent:
    name: AgentName = AgentName.ATTENDANCE_LEAVE

    def __init__(self, db: Session) -> None:
        self.db = db

    @property
    def agent_name(self) -> str:
        return self.name.value
