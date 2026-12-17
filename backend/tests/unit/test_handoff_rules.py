"""Unit tests for the declarative handoff-rule matcher and dispatcher."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.handoff_rule import HandoffRule
from app.orchestrator.handoff import dispatch_event
from app.orchestrator.rules import condition_matches, matching_rules


def _rule(**overrides) -> HandoffRule:
    values = {
        "trigger_event": "leave.approved",
        "condition_json": {},
        "target_agent": "attendance_leave",
        "requires_approval": False,
        "active": True,
        "priority": 100,
        "description": "test rule",
    }
    values.update(overrides)
    return HandoffRule(**values)


class TestConditionMatching:
    def test_empty_condition_matches_everything(self) -> None:
        assert condition_matches({}, {"status": "approved"}) is True
        assert condition_matches(None, {}) is True

    def test_equality_and_enum_values(self) -> None:
        assert condition_matches({"status": "approved"}, {"status": "approved"}) is True
        assert condition_matches({"status": "approved"}, {"status": "rejected"}) is False

    def test_missing_key_does_not_match(self) -> None:
        assert condition_matches({"severity": "high"}, {}) is False

    def test_in_and_not_in(self) -> None:
        assert condition_matches({"status": {"in": ["approved", "edited"]}}, {"status": "edited"})
        assert not condition_matches({"status": {"in": ["approved"]}}, {"status": "rejected"})
        assert condition_matches({"status": {"not_in": ["rejected"]}}, {"status": "approved"})

    def test_numeric_comparisons(self) -> None:
        assert condition_matches({"score": {"gte": 75}}, {"score": 80})
        assert not condition_matches({"score": {"gte": 75}}, {"score": 60})
        assert condition_matches({"score": {"lt": 50}}, {"score": 49})
        assert not condition_matches({"score": {"gte": 75}}, {})

    def test_contains_is_case_insensitive(self) -> None:
        assert condition_matches({"note": {"contains": "URGENT"}}, {"note": "urgent escalation"})
        assert not condition_matches({"note": {"contains": "urgent"}}, {"note": "routine"})

    def test_unknown_operator_never_matches(self) -> None:
        assert not condition_matches({"score": {"between": [1, 2]}}, {"score": 1})


class TestRuleOrdering:
    def test_only_matching_rules_are_returned_in_priority_order(self) -> None:
        rules = [
            _rule(priority=30, condition_json={"severity": "low"}),
            _rule(priority=10, condition_json={"severity": "high"}),
            _rule(priority=20, condition_json={}),
        ]
        matched = matching_rules(rules, {"severity": "high"})
        assert [rule.priority for rule in matched] == [10, 20]

    def test_priority_ties_break_by_id(self) -> None:
        first = _rule(priority=10)
        first.id = 2
        second = _rule(priority=10)
        second.id = 1
        matched = matching_rules([first, second], {})
        assert [rule.id for rule in matched] == [1, 2]


class TestDispatchOutcomes:
    def test_gated_rule_blocks_then_executes_with_a_decision(
        self, seeded_db: Session
    ) -> None:
        rule = _rule(
            trigger_event="document.change",
            condition_json={},
            target_agent="hr_operations",
            requires_approval=True,
            priority=10,
        )
        seeded_db.add(rule)
        seeded_db.commit()

        blocked = dispatch_event(
            seeded_db,
            trigger_event="document.change",
            context={"status": "pending_approval", "approval_status": "pending"},
        )
        assert blocked[0]["status"] == "blocked"
        row = seeded_db.scalar(
            select(AuditLog).where(AuditLog.action == "handoff.blocked")
        )
        assert row is not None
        assert row.details_json["rule_id"] == rule.id
        assert row.details_json["target_agent"] == "hr_operations"

        executed = dispatch_event(
            seeded_db,
            trigger_event="document.change",
            context={
                "status": "active",
                "approval_id": 1,
                "approval_status": "approved",
            },
        )
        assert executed[0]["status"] == "executed"
        assert executed[0]["rule_id"] == rule.id
        row = seeded_db.scalar(
            select(AuditLog).where(AuditLog.action == "handoff.executed")
        )
        assert row is not None
        assert row.details_json["target_agent"] == "hr_operations"
