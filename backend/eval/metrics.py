"""Small, dependency-free metrics used by ``eval.run_eval``.

The functions accept plain lists so the harness can evaluate deterministic
rules, structured agent output and retrieval results without pulling in
scikit-learn or pandas.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from typing import Any


def _normalise(value: Any) -> str:
    return str(getattr(value, "value", value))


def mean(values: Iterable[float]) -> float:
    """Arithmetic mean; ``0.0`` for an empty sequence."""
    items = list(values)
    return sum(items) / len(items) if items else 0.0


def accuracy(expected: Sequence[Any], predicted: Sequence[Any]) -> float:
    """Fraction of positions where the two sequences agree."""
    if len(expected) != len(predicted) or not expected:
        return 0.0
    hits = sum(_normalise(a) == _normalise(b) for a, b in zip(expected, predicted))
    return hits / len(expected)


def confusion_matrix(
    expected: Sequence[Any],
    predicted: Sequence[Any],
    labels: Sequence[str] | None = None,
) -> dict[str, dict[str, int]]:
    """Return ``{expected_label: {predicted_label: count}}``."""
    expected_norm = [_normalise(value) for value in expected]
    predicted_norm = [_normalise(value) for value in predicted]
    resolved_labels = list(labels or sorted(set(expected_norm) | set(predicted_norm)))
    matrix = {label: {inner: 0 for inner in resolved_labels} for label in resolved_labels}
    for gold, guess in zip(expected_norm, predicted_norm):
        if gold not in matrix:
            matrix[gold] = {inner: 0 for inner in resolved_labels}
        if guess not in matrix[gold]:
            matrix[gold][guess] = 0
        matrix[gold][guess] += 1
    return matrix


def macro_f1(
    expected: Sequence[Any],
    predicted: Sequence[Any],
    labels: Sequence[str] | None = None,
) -> float:
    """Macro-averaged F1 over the supplied (or observed) labels."""
    expected_norm = [_normalise(value) for value in expected]
    predicted_norm = [_normalise(value) for value in predicted]
    resolved_labels = list(labels or sorted(set(expected_norm) | set(predicted_norm)))
    if not resolved_labels:
        return 0.0

    scores: list[float] = []
    for label in resolved_labels:
        tp = sum(
            1
            for gold, guess in zip(expected_norm, predicted_norm)
            if gold == label and guess == label
        )
        fp = sum(
            1
            for gold, guess in zip(expected_norm, predicted_norm)
            if gold != label and guess == label
        )
        fn = sum(
            1
            for gold, guess in zip(expected_norm, predicted_norm)
            if gold == label and guess != label
        )
        if tp == 0 and fp == 0 and fn == 0:
            scores.append(0.0)
            continue
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return mean(scores)


def precision_at_k(relevant: Iterable[Any], ranked: Sequence[Any], k: int) -> float:
    """Share of the first ``k`` ranked items that are relevant."""
    if k <= 0:
        return 0.0
    relevant_set = {_normalise(item) for item in relevant}
    top = [_normalise(item) for item in ranked[:k]]
    if not top:
        return 0.0
    return sum(item in relevant_set for item in top) / len(top)


def recall_at_k(relevant: Iterable[Any], ranked: Sequence[Any], k: int) -> float:
    """Share of relevant items that appear in the first ``k`` ranked items."""
    relevant_set = {_normalise(item) for item in relevant}
    if not relevant_set or k <= 0:
        return 0.0
    top = {_normalise(item) for item in ranked[:k]}
    return len(relevant_set & top) / len(relevant_set)


def mae(expected: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean absolute error; ``0.0`` when either sequence is empty."""
    if len(expected) != len(predicted) or not expected:
        return 0.0
    return mean(abs(float(a) - float(b)) for a, b in zip(expected, predicted))


def label_counts(values: Sequence[Any]) -> dict[str, int]:
    """Count labels after normalising enum members to their values."""
    return dict(Counter(_normalise(value) for value in values))


def percentage(value: float) -> str:
    """Format a 0-1 metric as a percentage for the results table."""
    return f"{value * 100:.1f}%"
