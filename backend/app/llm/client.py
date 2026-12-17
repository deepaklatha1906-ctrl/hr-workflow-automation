"""Zero-cost LLM gateway.

OpenRouter free models are tried first (primary then ordered fallbacks), with
retry/backoff on transient failures, then an optional local Ollama model. The
gateway returns plain text; structured validation lives in ``structured.py``.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.core.config import Settings, get_settings
from app.llm.fallback import ModelTarget, backoff_delay, model_chain


class LLMError(Exception):
    """Base class for gateway failures."""


class LLMNotConfigured(LLMError):
    """No API key and no Ollama model are configured."""


class LLMRequestError(LLMError):
    """Every configured model failed after retries."""


class _Retryable(Exception):
    """Transient provider failure (rate limit, timeout, 5xx)."""


class _NonRetryable(Exception):
    """Permanent provider failure (bad key, unknown model, 4xx)."""


class HTTPTransport(Protocol):
    def post(self, url: str, *, json: dict[str, Any], headers: dict[str, str]) -> Any: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class LLMResponse:
    content: str
    provider: str
    model: str
    attempts: int


class LLMClient:
    """Synchronous, dependency-light chat client with a model fallback chain."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: HTTPTransport | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._transport = transport

    @property
    def configured(self) -> bool:
        return bool(model_chain(self.settings))

    def _get_transport(self) -> HTTPTransport:
        if self._transport is None:
            self._transport = httpx.Client(timeout=self.settings.llm_timeout_seconds)
        return self._transport

    def _openrouter(
        self,
        target: ModelTarget,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> str:
        transport = self._get_transport()
        payload: dict[str, Any] = {
            "model": target.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        response = transport.post(
            f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions",
            json=payload,
            headers={
                "Authorization": (
                    "Bearer " + self.settings.openrouter_api_key.get_secret_value()
                ),
                "Content-Type": "application/json",
                "HTTP-Referer": self.settings.openrouter_app_url,
                "X-Title": self.settings.openrouter_app_name,
            },
        )
        if response.status_code in (408, 409, 425, 429, 500, 502, 503, 504):
            raise _Retryable(f"HTTP {response.status_code}")
        if response.status_code >= 400:
            raise _NonRetryable(f"HTTP {response.status_code}: {response.text[:200]}")
        data = response.json()
        try:
            return str(data["choices"][0]["message"]["content"])
        except (KeyError, IndexError, TypeError) as exc:
            raise _NonRetryable("Malformed OpenRouter response") from exc

    def _ollama(
        self,
        target: ModelTarget,
        messages: list[dict[str, str]],
        *,
        temperature: float,
        json_mode: bool,
    ) -> str:
        transport = self._get_transport()
        payload: dict[str, Any] = {
            "model": target.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"
        response = transport.post(
            f"{self.settings.ollama_base_url.rstrip('/')}/api/chat",
            json=payload,
            headers={"Content-Type": "application/json"},
        )
        if response.status_code in (408, 409, 425, 429, 500, 502, 503, 504):
            raise _Retryable(f"HTTP {response.status_code}")
        if response.status_code >= 400:
            raise _NonRetryable(f"HTTP {response.status_code}: {response.text[:200]}")
        data = response.json()
        try:
            return str(data["message"]["content"])
        except (KeyError, TypeError) as exc:
            raise _NonRetryable("Malformed Ollama response") from exc

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int = 512,
        json_mode: bool = False,
    ) -> LLMResponse:
        """Return a completion from the first model that succeeds.

        Transient errors are retried with exponential backoff on the same model;
        permanent errors move straight to the next model.
        """
        targets = model_chain(self.settings)
        if not targets:
            raise LLMNotConfigured(
                "No LLM configured. Set OPENROUTER_API_KEY + OPENROUTER_MODEL "
                "or enable Ollama."
            )

        temperature = (
            self.settings.llm_temperature if temperature is None else temperature
        )
        failures: list[str] = []
        attempts_total = 0

        for target in targets:
            for attempt in range(self.settings.llm_max_retries + 1):
                attempts_total += 1
                try:
                    if target.provider == "openrouter":
                        content = self._openrouter(
                            target,
                            messages,
                            temperature=temperature,
                            max_tokens=max_tokens,
                            json_mode=json_mode,
                        )
                    else:
                        content = self._ollama(
                            target,
                            messages,
                            temperature=temperature,
                            json_mode=json_mode,
                        )
                    return LLMResponse(
                        content=content,
                        provider=target.provider,
                        model=target.model,
                        attempts=attempts_total,
                    )
                except _Retryable as exc:
                    failures.append(f"{target.provider}/{target.model}: {exc}")
                    if attempt < self.settings.llm_max_retries:
                        time.sleep(backoff_delay(self.settings, attempt))
                except _NonRetryable as exc:
                    failures.append(f"{target.provider}/{target.model}: {exc}")
                    break

        raise LLMRequestError("All LLM models failed: " + "; ".join(failures))
