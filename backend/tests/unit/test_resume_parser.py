"""Unit tests for local resume parsing and feature extraction."""

from __future__ import annotations

from io import BytesIO

import pytest

from app.core.errors import ValidationAppError
from app.services.resume_parser import (
    MAX_RESUME_BYTES,
    count_action_verbs,
    extract_skills,
    extract_years_experience,
    highest_education,
    normalize_resume_text,
    parse_resume_bytes,
)

RESUME_TEXT = """Priya Sharma
Senior Backend Engineer

Summary
Backend engineer with 6 years of experience building Python and FastAPI
services. Led a team of four and delivered a payments platform.

Skills
Python, FastAPI, SQL, PostgreSQL, Docker, AWS, Git
Communication and stakeholder management.

Education
B.Tech in Computer Science
"""


def _pdf_bytes(text: str) -> bytes:
    """Build a tiny text-based PDF with reportlab (already a project dependency)."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    y = 800
    for line in text.splitlines():
        pdf.drawString(40, y, line)
        y -= 16
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_parse_plain_text_resume() -> None:
    text = parse_resume_bytes(RESUME_TEXT.encode("utf-8"), filename="priya.txt")
    assert "Priya Sharma" in text
    assert "\n\n" in text  # paragraph breaks survive normalisation


def test_parse_pdf_resume() -> None:
    text = parse_resume_bytes(_pdf_bytes(RESUME_TEXT), filename="priya.pdf")
    assert "Priya Sharma" in text
    assert "FastAPI" in text


def test_parse_detects_pdf_by_magic_bytes() -> None:
    text = parse_resume_bytes(_pdf_bytes(RESUME_TEXT), filename="resume.bin")
    assert "Priya Sharma" in text


def test_parse_rejects_empty_file() -> None:
    with pytest.raises(ValidationAppError):
        parse_resume_bytes(b"", filename="empty.txt")


def test_parse_rejects_oversized_file() -> None:
    with pytest.raises(ValidationAppError):
        parse_resume_bytes(b"x" * (MAX_RESUME_BYTES + 1), filename="big.txt")


def test_parse_rejects_unsupported_format() -> None:
    with pytest.raises(ValidationAppError):
        parse_resume_bytes(b"not a resume", filename="resume.docx")


def test_normalize_collapses_whitespace() -> None:
    assert normalize_resume_text("  Hello   world \n\n\n  Next line  ") == (
        "Hello world\n\nNext line"
    )


def test_extract_skills_matches_aliases() -> None:
    skills = extract_skills("Built REST APIs with Python, FastAPI, PostgreSQL and React.")
    assert {"python", "fastapi", "sql", "rest api", "react"} <= set(skills)


def test_extract_skills_respects_word_boundaries() -> None:
    # "hr" must not match inside "through" or "chrome".
    assert "human resources" not in extract_skills("Walked through chrome settings.")


def test_extract_years_prefers_explicit_experience() -> None:
    assert extract_years_experience("6 years of experience; 2 years with Python") == 6.0
    assert extract_years_experience("3+ years in data analysis") == 3.0
    assert extract_years_experience("No dates here") == 0.0


def test_highest_education_levels() -> None:
    assert highest_education("PhD in Economics") == "doctorate"
    assert highest_education("MBA from IIM") == "master"
    assert highest_education("Bachelor of Engineering") == "bachelor"
    assert highest_education("Diploma in HR") == "diploma"
    assert highest_education("No education section") == "unknown"


def test_count_action_verbs() -> None:
    assert count_action_verbs("Led the team, built the product and delivered it.") == 3
    assert count_action_verbs("Responsible for tasks.") == 0
