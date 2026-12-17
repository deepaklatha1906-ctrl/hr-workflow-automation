"""System prompt templates for the specialist agents.

The LLM is optional in this project: every agent has a deterministic path and
these prompts are used only to draft human-readable explanations that must stay
consistent with the rule-based decision. Keeping them in files (instead of
inline strings) makes the prompt text easy to review and version.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

_PROMPT_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=None)
def load_prompt(name: str) -> str:
    """Return the stripped contents of ``<name>.txt`` in this directory."""
    path = _PROMPT_DIR / f"{name}.txt"
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as exc:  # pragma: no cover - packaging error
        raise FileNotFoundError(f"Agent prompt not found: {path}") from exc
