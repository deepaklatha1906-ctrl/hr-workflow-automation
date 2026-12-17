"""Recruitment agent: resume rubric screening, interviews and offer drafting.

The rubric score is deterministic and offline. When an LLM is configured it may
only rewrite the screening rationale; it can never change the score,
recommendation or any database state. Sending an offer is a gated action owned
by the approval engine.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.agents.base import BaseAgent
from app.agents.prompts import load_prompt
from app.core.constants import AgentName
from app.llm.client import LLMClient
from app.llm.structured import try_generate_structured
from app.models.recruitment import Application
from app.schemas.agent_io import (
    LLMScreeningRationale,
    ScreeningBreakdown,
    ScreeningResult,
)
from app.services.scoring import score_resume


def format_ctc(ctc: Decimal | float | int) -> str:
    """Format an annual CTC for offer text (Indian lakh notation above 1 lakh)."""
    amount = float(ctc)
    if amount >= 100_000:
        return f"INR {amount / 100_000:.2f} LPA"
    return f"INR {amount:,.2f}"


class RecruitmentAgent(BaseAgent):
    """Specialist agent for candidate screening and offer drafting."""

    name = AgentName.RECRUITMENT

    def __init__(self, db: Session, *, llm: LLMClient | None = None) -> None:
        super().__init__(db)
        self.llm = llm or LLMClient()

    # ------------------------------------------------------------------
    # Screening
    # ------------------------------------------------------------------

    def screen_application(
        self,
        application: Application,
        resume_text: str,
    ) -> ScreeningResult:
        """Score a resume against the application's job and return a proposal."""
        job = application.job
        if job is None:
            raise ValueError(f"Application {application.id} has no job loaded")

        rubric = score_resume(
            resume_text=resume_text,
            job_title=job.title,
            job_description=job.description,
            job_requirements=job.requirements,
        )
        reasoning, source, confidence = self._rationale(
            application=application,
            resume_text=resume_text,
            rubric=rubric,
        )

        return ScreeningResult(
            application_id=application.id,
            candidate_id=application.candidate_id,
            job_id=application.job_id,
            score=rubric.score,
            breakdown=ScreeningBreakdown(
                skills_match=rubric.skills_match,
                experience=rubric.experience,
                education=rubric.education,
                communication=rubric.communication,
            ),
            matched_skills=rubric.matched_skills,
            missing_skills=rubric.missing_skills,
            recommendation=rubric.recommendation,
            reasoning=reasoning,
            rationale_source=source,
            confidence=confidence,
        )

    def _rationale(
        self,
        *,
        application: Application,
        resume_text: str,
        rubric,
    ) -> tuple[str, str, float]:
        fallback = rubric.reasoning
        if not self.llm.configured:
            return fallback, "rules", 0.65

        facts = {
            "job_title": application.job.title,
            "score": rubric.score,
            "recommendation": rubric.recommendation,
            "matched_skills": rubric.matched_skills,
            "missing_skills": rubric.missing_skills,
            "breakdown": {
                "skills_match": rubric.skills_match,
                "experience": rubric.experience,
                "education": rubric.education,
                "communication": rubric.communication,
            },
            "resume_excerpt": resume_text[:1500],
        }
        result = try_generate_structured(
            self.llm,
            LLMScreeningRationale,
            system=load_prompt("recruitment"),
            user=f"Draft the screening rationale.\n{facts}",
            max_tokens=450,
        )
        if result is None:
            return fallback, "rules", 0.65
        return result.reasoning, "llm", result.confidence

    # ------------------------------------------------------------------
    # Offer drafting (automatic, not gated until send)
    # ------------------------------------------------------------------

    def draft_offer_text(
        self,
        application: Application,
        *,
        ctc: Decimal | float | int,
        joining_date: date,
    ) -> str:
        """Generate a deterministic offer letter draft."""
        candidate = application.candidate
        job = application.job
        candidate_name = candidate.full_name if candidate is not None else "Candidate"
        job_title = job.title if job is not None else "the role"
        department = (
            job.department.name
            if job is not None and job.department is not None
            else "the team"
        )
        return (
            f"Dear {candidate_name},\n\n"
            f"We are pleased to offer you the position of {job_title} in the "
            f"{department} team.\n\n"
            f"Annual compensation: {format_ctc(ctc)}\n"
            f"Proposed joining date: {joining_date:%d %B %Y}\n\n"
            "This offer is subject to the standard background checks and to HR "
            "approval before it is sent. Please reply with your acceptance or any "
            "questions.\n\n"
            "We look forward to welcoming you aboard.\n\n"
            "Human Resources"
        )
