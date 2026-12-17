"""Unit tests for the declarative handoff condition matcher.

``test_handoff_rules.py`` covers the dispatcher and rule ordering; this module
focuses on the condition language itself so the routing table stays predictable.
"""

from __future__ import annotations

from enum import Enum

from app.orchestrator.rules import condition_matches


class _Status(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"


class TestConditionLanguage:
    def test_all_keys_must_match(self) -> None:
        condition = {"status": "approved", "target_agent": "hr_operations"}
        assert condition_matches(
            condition, {"status": "approved", "target_agent": "hr_operations"}
        )
        assert not condition_matches(
            condition, {"status": "approved", "target_agent": "recruitment"}
        )

    def test_enum_actual_values_are_normalised(self) -> None:
        assert condition_matches({"status": "approved"}, {"status": _Status.APPROVED})
        assert not condition_matches(
            {"status": "approved"}, {"status": _Status.REJECTED}
        )

    def test_ne_operator(self) -> None:
        assert condition_matches({"status": {"ne": "rejected"}}, {"status": "approved"})
        assert not condition_matches(
            {"status": {"ne": "rejected"}}, {"status": "rejected"}
        )

    def test_gt_and_lte_operators(self) -> None:
        assert condition_matches({"score": {"gt": 50}}, {"score": 51})
        assert not condition_matches({"score": {"gt": 50}}, {"score": 50})
        assert condition_matches({"score": {"lte": 50}}, {"score": 50})
        assert not condition_matches({"score": {"lte": 50}}, {"score": 51})

    def test_none_never_satisfies_numeric_comparison(self) -> None:
        assert not condition_matches({"score": {"lte": 50}}, {"score": None})
        assert not condition_matches({"score": {"gt": 0}}, {})

    def test_multiple_operators_are_all_required(self) -> None:
        condition = {"score": {"gte": 50, "lt": 75}}
        assert condition_matches(condition, {"score": 60})
        assert not condition_matches(condition, {"score": 80})

    def test_contains_on_a_missing_value_does_not_match(self) -> None:
        assert not condition_matches({"note": {"contains": "urgent"}}, {})

    def test_plain_values_are_compared_without_substring_magic(self) -> None:
        assert not condition_matches({"status": "approve"}, {"status": "approved"})
