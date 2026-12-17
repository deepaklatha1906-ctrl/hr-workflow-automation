"""Structured input/output models shared by the specialist HR agents.

Every agent output is a Pydantic model. The approval payload stores the
model's JSON form, so the same schema validates what the human reviews and what
the gated handler later applies.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LeaveCheck(BaseModel):
    """One deterministic validation performed before a recommendation."""

    name: str
    passed: bool
    detail: str


class LeaveRecommendation(BaseModel):
    """Structured output of the Attendance & Leave agent."""

    leave_request_id: int
    employee_id: int
    recommended_status: Literal["approved", "rejected"]
    days: float = Field(gt=0)
    leave_type_code: str
    balance_before: float = Field(ge=0)
    balance_after: float
    checks: list[LeaveCheck]
    rationale: str = Field(min_length=1, max_length=2000)
    rationale_source: Literal["rules", "llm"] = "rules"
    confidence: float = Field(ge=0, le=1, default=0.5)
    requires_approval: bool = True


class LLMRationale(BaseModel):
    """The only free-text field the LLM is allowed to draft for P3."""

    rationale: str = Field(min_length=1, max_length=1200)
    confidence: float = Field(ge=0, le=1)


class GrievanceClassification(BaseModel):
    """Structured output of the Employee Relations agent's classification step."""

    category: Literal["helpdesk", "grievance", "request"]
    severity: Literal["low", "medium", "high"]
    confidence: float = Field(ge=0, le=1)
    reasoning: str = Field(min_length=1, max_length=2000)
    rationale_source: Literal["rules", "llm"] = "rules"


class CitationRef(BaseModel):
    """A single citation reference for a policy answer."""

    source_file: str
    page_number: int | None = None
    section_heading: str | None = None
    chunk_index: int
    score: float = Field(ge=0, le=1)
    snippet: str = Field(max_length=500)


class PolicyAnswer(BaseModel):
    """Structured output of the Employee Relations agent's policy Q&A."""

    answer: str = Field(min_length=1)
    citations: list[CitationRef]
    grounded: bool


class ScreeningBreakdown(BaseModel):
    """Sub-scores (0-100) behind a candidate screening result."""

    skills_match: float = Field(ge=0, le=100)
    experience: float = Field(ge=0, le=100)
    education: float = Field(ge=0, le=100)
    communication: float = Field(ge=0, le=100)


class ScreeningResult(BaseModel):
    """Structured output of the Recruitment agent's rubric screening."""

    application_id: int
    candidate_id: int
    job_id: int
    score: float = Field(ge=0, le=100)
    breakdown: ScreeningBreakdown
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)
    recommendation: Literal["shortlist", "review", "reject"]
    reasoning: str = Field(min_length=1, max_length=2000)
    rationale_source: Literal["rules", "llm"] = "rules"
    confidence: float = Field(ge=0, le=1, default=0.6)
    requires_approval: bool = False


class LLMScreeningRationale(BaseModel):
    """The only field the LLM may draft for P5 screening."""

    reasoning: str = Field(min_length=1, max_length=1200)
    confidence: float = Field(ge=0, le=1)
