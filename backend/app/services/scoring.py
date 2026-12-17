"""Deterministic rubric scoring for recruitment screening.

The score is reproducible offline: skills overlap, experience, education and
communication signals are combined with fixed weights. The LLM (when one is
configured) may only rewrite the rationale, never the score.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.services.resume_parser import (
    count_action_verbs,
    extract_skills,
    extract_years_experience,
    highest_education,
)

WEIGHTS = {
    "skills_match": 0.45,
    "experience": 0.25,
    "education": 0.15,
    "communication": 0.15,
}

_EDUCATION_SCORES = {
    "unknown": 40.0,
    "diploma": 55.0,
    "bachelor": 70.0,
    "master": 85.0,
    "doctorate": 100.0,
}

_COMMUNICATION_WORDS = (
    "communication",
    "stakeholder",
    "collaborat",
    "presentation",
    "written",
    "verbal",
    "cross-functional",
)


@dataclass(frozen=True)
class RubricScore:
    """A validated, deterministic screening result without DB identifiers."""

    score: float
    skills_match: float
    experience: float
    education: float
    communication: float
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    recommendation: Literal["shortlist", "review", "reject"] = "review"
    reasoning: str = ""


def _clamp(value: float) -> float:
    return max(0.0, min(100.0, value))


def score_resume(
    *,
    resume_text: str,
    job_title: str,
    job_description: str,
    job_requirements: str,
) -> RubricScore:
    """Score one resume against a job using the fixed rubric."""
    job_text = f"{job_title}\n{job_description}\n{job_requirements}"
    required_skills = extract_skills(job_text)
    resume_skills = extract_skills(resume_text)
    matched = [skill for skill in required_skills if skill in resume_skills]
    missing = [skill for skill in required_skills if skill not in resume_skills]

    if required_skills:
        skills_match = _clamp(100.0 * len(matched) / len(required_skills))
    else:
        # No explicit skills in the JD: stay neutral instead of rewarding a blank.
        skills_match = 50.0

    required_years = extract_years_experience(job_text)
    candidate_years = extract_years_experience(resume_text)
    if required_years <= 0:
        experience = _clamp(55.0 + candidate_years * 9.0)
    elif candidate_years >= required_years:
        experience = 100.0
    else:
        experience = _clamp(100.0 * candidate_years / required_years)

    education = _EDUCATION_SCORES[highest_education(resume_text)]

    lowered = resume_text.lower()
    communication = 45.0
    if any(word in lowered for word in _COMMUNICATION_WORDS):
        communication += 20.0
    if len(resume_text) >= 400:
        communication += 15.0
    communication += min(20.0, count_action_verbs(resume_text) * 4.0)
    communication = _clamp(communication)

    overall = _clamp(
        skills_match * WEIGHTS["skills_match"]
        + experience * WEIGHTS["experience"]
        + education * WEIGHTS["education"]
        + communication * WEIGHTS["communication"]
    )
    overall = round(overall, 1)

    if overall >= 75.0:
        recommendation: Literal["shortlist", "review", "reject"] = "shortlist"
    elif overall >= 50.0:
        recommendation = "review"
    else:
        recommendation = "reject"

    matched_label = ", ".join(matched) if matched else "none"
    missing_label = ", ".join(missing) if missing else "none"
    reasoning = (
        f"Matched {len(matched)}/{len(required_skills)} required skill(s): "
        f"{matched_label}. Missing: {missing_label}. "
        f"Experience: {candidate_years:g} year(s) against {required_years:g} required. "
        f"Highest education: {highest_education(resume_text)}. "
        f"Weighted score {overall:.1f}/100 -> {recommendation}."
    )

    return RubricScore(
        score=overall,
        skills_match=round(skills_match, 1),
        experience=round(experience, 1),
        education=round(education, 1),
        communication=round(communication, 1),
        matched_skills=matched,
        missing_skills=missing,
        recommendation=recommendation,
        reasoning=reasoning,
    )
