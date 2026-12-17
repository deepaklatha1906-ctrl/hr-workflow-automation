"""Structured LLM output parsing and validation tests (no network)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.llm.client import LLMResponse
from app.llm.structured import (
    StructuredOutputError,
    extract_json_object,
    generate_structured,
    try_generate_structured,
)


class Answer(BaseModel):
    rationale: str = Field(min_length=1)
    confidence: float = Field(ge=0, le=1)


class StubClient:
    configured = True

    def __init__(self, *replies: str) -> None:
        self._replies = list(replies)
        self.calls = 0

    def complete(self, _messages, **_kwargs) -> LLMResponse:
        self.calls += 1
        return LLMResponse(
            content=self._replies.pop(0),
            provider="stub",
            model="stub",
            attempts=self.calls,
        )


def test_extract_json_object_handles_fences_and_prose() -> None:
    assert extract_json_object('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert extract_json_object('Sure: {"a": {"b": 2}} done') == '{"a": {"b": 2}}'


def test_generate_structured_validates_schema() -> None:
    client = StubClient('```json\n{"rationale": "Balanced", "confidence": 0.8}\n```')
    result = generate_structured(
        client, Answer, system="test", user="test"  # type: ignore[arg-type]
    )
    assert result.rationale == "Balanced"
    assert result.confidence == 0.8


def test_generate_structured_repairs_one_invalid_reply() -> None:
    client = StubClient("not json", '{"rationale": "Fixed", "confidence": 0.7}')
    result = generate_structured(
        client, Answer, system="test", user="test"  # type: ignore[arg-type]
    )
    assert result.rationale == "Fixed"
    assert client.calls == 2


def test_generate_structured_raises_after_two_failures() -> None:
    client = StubClient("nope", "still nope")
    try:
        generate_structured(
            client, Answer, system="test", user="test"  # type: ignore[arg-type]
        )
    except StructuredOutputError:
        pass
    else:  # pragma: no cover - defensive
        raise AssertionError("StructuredOutputError was not raised")


def test_try_generate_structured_returns_none_when_unconfigured() -> None:
    class Unconfigured:
        configured = False

        def complete(self, *_args, **_kwargs):  # pragma: no cover - must not run
            raise AssertionError("LLM must not be called when unconfigured")

    assert (
        try_generate_structured(
            Unconfigured(), Answer, system="test", user="test"  # type: ignore[arg-type]
        )
        is None
    )
