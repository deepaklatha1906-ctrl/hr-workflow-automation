"""Structured (Pydantic-validated) LLM output helpers."""

from __future__ import annotations

import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.llm.client import LLMClient, LLMError

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)


class StructuredOutputError(LLMError):
    """The model did not return JSON matching the requested schema."""


def extract_json_object(text: str) -> str:
    """Pull the first JSON object out of an LLM reply (handles code fences)."""
    fenced = _FENCE.search(text)
    candidate = fenced.group(1) if fenced else text
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise StructuredOutputError("No JSON object found in the model reply")
    return candidate[start : end + 1]


def generate_structured(
    client: LLMClient,
    schema: type[SchemaT],
    *,
    system: str,
    user: str,
    max_tokens: int = 600,
) -> SchemaT:
    """Ask the model for JSON and validate it against ``schema``.

    One repair attempt is made if the first reply is not valid JSON or fails
    validation.
    """
    schema_json = json.dumps(schema.model_json_schema(), separators=(",", ":"))
    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": (
                f"{system}\n\nReturn ONLY a single JSON object that conforms to "
                f"this JSON Schema. Do not add prose or markdown.\n{schema_json}"
            ),
        },
        {"role": "user", "content": user},
    ]

    last_error: Exception | None = None
    for attempt in range(2):
        response = client.complete(messages, max_tokens=max_tokens, json_mode=True)
        try:
            return schema.model_validate_json(extract_json_object(response.content))
        except (StructuredOutputError, ValidationError, ValueError) as exc:
            last_error = exc
            messages = [
                messages[0],
                messages[1],
                {"role": "assistant", "content": response.content[:2000]},
                {
                    "role": "user",
                    "content": (
                        "That reply was not valid for the schema. Return ONLY the "
                        "corrected JSON object."
                    ),
                },
            ]

    raise StructuredOutputError(
        f"Model output failed schema {schema.__name__}: {last_error}"
    ) from last_error


def try_generate_structured(
    client: LLMClient,
    schema: type[SchemaT],
    *,
    system: str,
    user: str,
    max_tokens: int = 600,
) -> SchemaT | None:
    """Return validated structured output, or ``None`` when unavailable.

    Used by agents that must keep working offline (zero-cost deterministic
    fallback) while still benefiting from an LLM when one is configured.
    """
    if not client.configured:
        return None
    try:
        return generate_structured(
            client, schema, system=system, user=user, max_tokens=max_tokens
        )
    except LLMError:
        return None
