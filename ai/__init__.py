"""AI summarizer factory for todotracker

Why this module matters
-----------------------
The rest of the codebase shouldn’t care which AI provider is active. By exposing
`make_summarizer()`, we give the CLI a single entrypoint that:
- Reads config (`provider`, `model`)
- Instantiates the right provider class (OpenAI, Anthropic, or no-op)
- Returns a uniform `Summarizer` interface

This keeps the CLI logic clean and makes it trivial to extend with new providers
later.
"""

from __future__ import annotations

from typing import Optional

from ..config import load_config
from .base import Summarizer
from .openai_provider import OpenAISummarizer
from .anthropic_provider import AnthropicSummarizer

__all__ = ["make_summarizer"]


def make_summarizer(provider: Optional[str] = None, model: Optional[str] = None) -> Summarizer:
    """Return a summarizer instance based on config/env overrides."""
    cfg = load_config()
    provider = provider or cfg.get("provider", "none")
    model = model or cfg.get("model")

    if provider == "openai":
        return OpenAISummarizer(model=model)
    if provider == "anthropic":
        return AnthropicSummarizer(model=model)
    return Summarizer()  # no-op fallback
