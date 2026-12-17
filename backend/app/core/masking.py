"""PII masking helpers used by logging and (later) the audit service."""

from __future__ import annotations

import re

EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+)@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
# 10-15 digit phone numbers, optionally with +, spaces, dashes or parentheses.
PHONE_RE = re.compile(r"(?<!\d)(\+?\d[\d\s().-]{8,14}\d)(?!\d)")
# Common Indian identifiers used in HR documents.
AADHAAR_RE = re.compile(r"(?<!\d)(\d{4})\s?(\d{4})\s?(\d{4})(?!\d)")
PAN_RE = re.compile(r"\b([A-Z]{5})(\d{4})([A-Z])\b")


def _mask_email(match: re.Match[str]) -> str:
    local, domain = match.group(1), match.group(2)
    return f"{local[0]}***@{domain}"


def _mask_phone(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    if len(digits) < 6:
        return match.group(0)
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def _mask_aadhaar(match: re.Match[str]) -> str:
    return f"XXXX XXXX {match.group(3)}"


def _mask_pan(match: re.Match[str]) -> str:
    return f"{match.group(1)}****{match.group(3)}"


def mask_pii(value: str) -> str:
    """Return a copy of ``value`` with common personal identifiers masked."""
    if not value:
        return value
    value = AADHAAR_RE.sub(_mask_aadhaar, value)
    value = PAN_RE.sub(_mask_pan, value)
    value = EMAIL_RE.sub(_mask_email, value)
    value = PHONE_RE.sub(_mask_phone, value)
    return value


def mask_value(value: object) -> object:
    """Recursively mask strings inside JSON-like audit detail values."""
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, dict):
        return mask_mapping(value)
    if isinstance(value, (list, tuple)):
        return [mask_value(item) for item in value]
    return value


def mask_mapping(data: dict) -> dict:
    """Recursively mask string values in a mapping (used by audit details)."""
    return {key: mask_value(value) for key, value in data.items()}
