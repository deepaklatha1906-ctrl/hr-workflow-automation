"""Declarative handoff-rule matching.

The routing table is the only source of cross-agent handoffs. A rule matches
when every key in ``condition_json`` matches the event context. Conditions are
plain values or one of the small operators below; there is no LLM involved.

Supported condition forms::

    {"severity": "high"}                  # equality
    {"status": {"in": ["approved"]}}      # membership
    {"score": {"gte": 75}}                # numeric comparison
    {"note": {"contains": "urgent"}}      # substring
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from app.models.handoff_rule import HandoffRule

_OPERATORS = {"in", "not_in", "gte", "lte", "gt", "lt", "contains", "ne"}


def _normalise(value: Any) -> Any:
    """Compare enum members by their stored string value."""
    return getattr(value, "value", value)


def _operator_matches(actual: Any, expected: Any) -> bool:
    if not isinstance(expected, dict):
        return _normalise(actual) == _normalise(expected)

    unknown = set(expected) - _OPERATORS
    if unknown:
        return False

    value = _normalise(actual)
    for operator, operand in expected.items():
        if operator == "in":
            choices = [_normalise(item) for item in operand]
            if value not in choices:
                return False
        elif operator == "not_in":
            choices = [_normalise(item) for item in operand]
            if value in choices:
                return False
        elif operator == "ne":
            if value == _normalise(operand):
                return False
        elif operator == "gte":
            if value is None or value < operand:
                return False
        elif operator == "lte":
            if value is None or value > operand:
                return False
        elif operator == "gt":
            if value is None or value <= operand:
                return False
        elif operator == "lt":
            if value is None or value >= operand:
                return False
        elif operator == "contains":
            if value is None or str(operand).lower() not in str(value).lower():
                return False
    return True


def condition_matches(
    condition: Mapping[str, Any] | None,
    context: Mapping[str, Any],
) -> bool:
    """Return whether a rule condition applies to an event context."""
    if not condition:
        return True
    for key, expected in condition.items():
        if not _operator_matches(context.get(key), expected):
            return False
    return True


def matching_rules(
    rules: Iterable[HandoffRule],
    context: Mapping[str, Any],
) -> list[HandoffRule]:
    """Filter and order rules: lower priority number runs first."""
    return sorted(
        (rule for rule in rules if condition_matches(rule.condition_json, context)),
        key=lambda rule: (rule.priority, rule.id or 0),
    )
