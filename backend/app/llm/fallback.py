"""Ordered model chain and retry/backoff helpers for the LLM gateway.

The chain is built from configuration only: every configured OpenRouter free
model first (primary, then comma-separated fallbacks), and optionally a local
Ollama model. No model name is guessed at runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.core.config import Settings, get_settings

Provider = Literal["openrouter", "ollama"]


@dataclass(frozen=True)
class ModelTarget:
    provider: Provider
    model: str


def model_chain(settings: Settings | None = None) -> list[ModelTarget]:
    """Return the models to try, in order, for the current configuration."""
    settings = settings or get_settings()
    targets: list[ModelTarget] = []
    if settings.openrouter_api_key.get_secret_value():
        targets.extend(
            ModelTarget(provider="openrouter", model=model)
            for model in settings.openrouter_models
        )
    if settings.ollama_enabled and settings.ollama_model:
        targets.append(ModelTarget(provider="ollama", model=settings.ollama_model))
    return targets


def backoff_delay(settings: Settings, attempt: int) -> float:
    """Exponential backoff: base, base*2, base*4, ... (attempt is zero-based)."""
    return settings.llm_backoff_seconds * (2**attempt)
