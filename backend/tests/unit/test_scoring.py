"""Unit tests for the deterministic recruitment rubric."""

from __future__ import annotations

from app.services.scoring import WEIGHTS, score_resume

JOB = {
    "job_title": "Backend Engineer",
    "job_description": "Build REST APIs and services.",
    "job_requirements": (
        "4+ years of experience with Python, FastAPI, SQL and Docker."
    ),
}

STRONG_RESUME = """Ananya Rao
Backend Engineer with 6 years of experience.

Skills: Python, FastAPI, SQL, PostgreSQL, Docker, AWS, Git.
Built REST APIs, led a team and delivered three production services.
Communication with stakeholders and written documentation.
B.Tech in Computer Science.
"""

WEAK_RESUME = """Sam Lee
Looking for a first opportunity.

Interests: painting and travel.
Diploma in Arts.
"""


def test_strong_resume_scores_higher_than_weak() -> None:
    strong = score_resume(resume_text=STRONG_RESUME, **JOB)
    weak = score_resume(resume_text=WEAK_RESUME, **JOB)

    assert strong.score > weak.score
    assert strong.recommendation == "shortlist"
    assert weak.recommendation == "reject"


def test_breakdown_is_bounded_and_weighted() -> None:
    result = score_resume(resume_text=STRONG_RESUME, **JOB)

    for value in (
        result.skills_match,
        result.experience,
        result.education,
        result.communication,
    ):
        assert 0.0 <= value <= 100.0

    weighted = (
        result.skills_match * WEIGHTS["skills_match"]
        + result.experience * WEIGHTS["experience"]
        + result.education * WEIGHTS["education"]
        + result.communication * WEIGHTS["communication"]
    )
    assert abs(result.score - round(weighted, 1)) < 0.05


def test_matched_and_missing_skills() -> None:
    result = score_resume(resume_text=STRONG_RESUME, **JOB)
    assert {"python", "fastapi", "sql", "docker"} <= set(result.matched_skills)
    assert result.missing_skills == []

    weak = score_resume(resume_text=WEAK_RESUME, **JOB)
    assert {"python", "fastapi", "sql", "docker"} <= set(weak.missing_skills)


def test_job_without_detectable_skills_stays_neutral() -> None:
    result = score_resume(
        resume_text=STRONG_RESUME,
        job_title="Generalist",
        job_description="Support the team with varied tasks.",
        job_requirements="A positive attitude and willingness to learn.",
    )
    assert result.skills_match == 50.0


def test_scoring_is_deterministic() -> None:
    first = score_resume(resume_text=STRONG_RESUME, **JOB)
    second = score_resume(resume_text=STRONG_RESUME, **JOB)
    assert first == second


def test_reasoning_mentions_score_and_recommendation() -> None:
    result = score_resume(resume_text=STRONG_RESUME, **JOB)
    assert f"{result.score:.1f}/100" in result.reasoning
    assert result.recommendation in result.reasoning
