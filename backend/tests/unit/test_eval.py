"""Tests for the offline evaluation harness (metrics, judge, scenario loading)."""

from __future__ import annotations

import json

import pytest

from eval import metrics
from eval.judge import judge_classification, judge_policy_answer, judge_screening
from eval.run_eval import DEFAULT_SCENARIOS, SUITE_FILES, load_scenarios


def test_metrics_accuracy_and_mae() -> None:
    assert metrics.accuracy(["a", "b", "c"], ["a", "b", "c"]) == 1.0
    assert metrics.accuracy(["a", "b"], ["a", "x"]) == 0.5
    assert metrics.mae([10.0, 20.0], [12.0, 25.0]) == pytest.approx(3.5)


def test_metrics_macro_f1() -> None:
    expected = ["a", "a", "b", "c"]
    predicted = ["a", "b", "b", "c"]
    score = metrics.macro_f1(expected, predicted, labels=["a", "b", "c"])
    assert score == pytest.approx((2 / 1.5 + 1.0) / 3.0)


def test_metrics_precision_and_recall_at_k() -> None:
    assert metrics.precision_at_k(["x", "y"], ["x", "z", "y"], 2) == pytest.approx(0.5)
    assert metrics.recall_at_k(["x", "y"], ["x", "z", "y"], 2) == pytest.approx(0.5)


def test_judge_policy_answer_passes_and_fails() -> None:
    citations = [{"source_file": "leave-policy.pdf", "snippet": "Casual leave: 12 days."}]
    passed = judge_policy_answer(
        answer="Casual leave: 12 days.",
        citations=citations,
        expected_sources=["leave-policy.pdf"],
        keywords=["12 days"],
    )
    assert passed.passed
    assert passed.checks == {"grounded": True, "source_match": True, "keywords": True}

    failed = judge_policy_answer(
        answer="I could not find the policy.",
        citations=[],
        expected_sources=["leave-policy.pdf"],
        keywords=["12 days"],
    )
    assert not failed.passed
    assert not failed.checks["grounded"]


def test_judge_classification_and_screening() -> None:
    classification = judge_classification(
        expected_category="grievance",
        expected_severity="high",
        actual_category="grievance",
        actual_severity="high",
    )
    assert classification.passed
    screening = judge_screening(
        expected_recommendation="shortlist",
        actual_recommendation="shortlist",
        actual_score=92.0,
        expected_score=95.0,
        tolerance=5.0,
    )
    assert screening.passed


def test_scenario_loading_counts() -> None:
    expected_counts = {
        "screening": 10,
        "grievance": 10,
        "policy_qa": 10,
        "gating": 10,
        "handoffs": 7,
    }
    for suite, count in expected_counts.items():
        path = DEFAULT_SCENARIOS / SUITE_FILES[suite]
        scenarios = load_scenarios(path)
        assert len(scenarios) == count, (suite, len(scenarios))
        for scenario in scenarios:
            assert isinstance(scenario["id"], str)


def test_scenario_files_are_valid_jsonl() -> None:
    for path in sorted(DEFAULT_SCENARIOS.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                json.loads(line)
