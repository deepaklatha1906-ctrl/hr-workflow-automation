"""Interview scheduling validation helpers (local, deterministic)."""

from __future__ import annotations

from datetime import datetime

from app.core.errors import ValidationAppError

ALLOWED_MODES = {"video", "onsite", "phone"}


def normalise_mode(mode: str) -> str:
    """Return a supported interview mode or raise a 422."""
    normalised = (mode or "").strip().lower()
    if normalised not in ALLOWED_MODES:
        allowed = ", ".join(sorted(ALLOWED_MODES))
        raise ValidationAppError(f"Interview mode must be one of: {allowed}")
    return normalised


def validate_interview(
    *,
    scheduled_at: datetime,
    mode: str,
    interviewer_name: str,
) -> str:
    """Validate scheduling input and return the normalised mode."""
    if not isinstance(scheduled_at, datetime):
        raise ValidationAppError("scheduled_at must be an ISO-8601 datetime")
    name = (interviewer_name or "").strip()
    if len(name) < 2:
        raise ValidationAppError("interviewer_name is required")
    return normalise_mode(mode)
