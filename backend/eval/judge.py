"""Deterministic answer judging for the offline evaluation harness.

Policy Q&A is judged against a labelled source document and required keywords
instead of a second LLM. That keeps the evaluation zero-cost and reproducible;
an optional LLM judge would add noise without improving the rubric. The same
helper is used by the tests.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Judgement:
    """Outcome of one judged answer."""

    passed: bool
    score: float
    reason: str
    checks: dict[str, bool] = field(default_factory=dict)


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def citation_source(citation: Any) -> str:
    """Read ``source_file`` from a dict or a Citation dataclass."""
    if isinstance(citation, Mapping):
        return _text(citation.get("source_file"))
    return _text(getattr(citation, "source_file", ""))


def citation_snippet(citation: Any) -> str:
    """Read the snippet/text from a dict or a Citation dataclass."""
    if isinstance(citation, Mapping):
        return _text(citation.get("snippet") or citation.get("text"))
    return _text(getattr(citation, "text", "")) or _text(getattr(citation, "snippet", ""))


def keyword_hits(haystack: str, keywords: Iterable[str]) -> int:
    """Count keywords present case-insensitively in ``haystack``."""
    lowered = haystack.lower()
    return sum(1 for keyword in keywords if keyword.lower() in lowered)


def judge_policy_answer(
    *,
    answer: str,
    citations: Sequence[Any],
    expected_sources: Sequence[str],
    keywords: Sequence[str] = (),
    min_keyword_hits: int = 1,
) -> Judgement:
    """Judge one grounded policy answer.

    The answer passes when it is grounded, cites at least one expected source
    document and contains the labelled keywords. The score is the mean of those
    three checks, so a partially correct answer is visible in the report.
    """

    grounded = bool(citations)
    sources = {citation_source(citation).lower() for citation in citations}
    expected = {source.lower() for source in expected_sources}
    source_match = bool(expected) and bool(sources & expected)

    haystack = "\n".join([answer, *(citation_snippet(citation) for citation in citations)])
    hits = keyword_hits(haystack, keywords)
    keyword_match = hits >= min_keyword_hits if keywords else True

    checks = {
        "grounded": grounded,
        "source_match": source_match,
        "keywords": keyword_match,
    }
    score = sum(checks.values()) / len(checks)
    failed = [name for name, ok in checks.items() if not ok]
    reason = "all checks passed" if not failed else f"failed: {', '.join(failed)}"
    return Judgement(passed=all(checks.values()), score=score, reason=reason, checks=checks)


def judge_classification(
    *,
    expected_category: str,
    expected_severity: str,
    actual_category: str,
    actual_severity: str,
) -> Judgement:
    """Judge one grievance classification pair."""

    category_ok = expected_category == actual_category
    severity_ok = expected_severity == actual_severity
    checks = {"category": category_ok, "severity": severity_ok}
    failed = [name for name, ok in checks.items() if not ok]
    reason = "category and severity match" if not failed else f"mismatch: {', '.join(failed)}"
    return Judgement(
        passed=category_ok and severity_ok,
        score=mean_bool(checks.values()),
        reason=reason,
        checks=checks,
    )


def judge_screening(
    *,
    expected_recommendation: str,
    actual_recommendation: str,
    actual_score: float,
    expected_score: float | None = None,
    tolerance: float = 12.0,
) -> Judgement:
    """Judge one screening result against its labelled rubric band."""

    recommendation_ok = expected_recommendation == actual_recommendation
    score_ok = (
        expected_score is None
        or abs(float(actual_score) - float(expected_score)) <= tolerance
    )
    checks = {"recommendation": recommendation_ok, "score_band": score_ok}
    failed = [name for name, ok in checks.items() if not ok]
    reason = (
        "recommendation and score band match"
        if not failed
        else f"mismatch: {', '.join(failed)}"
    )
    return Judgement(
        passed=recommendation_ok and score_ok,
        score=mean_bool(checks.values()),
        reason=reason,
        checks=checks,
    )


def mean_bool(values: Iterable[bool]) -> float:
    """Mean of boolean checks as a 0-1 score."""
    items = [1.0 if value else 0.0 for value in values]
    return sum(items) / len(items) if items else 0.0
