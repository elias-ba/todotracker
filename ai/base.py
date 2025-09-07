"""Base summarizer interface for todotracker

Why this module matters
-----------------------
This defines a tiny, dependency‑free abstraction so the rest of the codebase can
call `summarize(title, body, path=..., snippet=...)` without caring which AI
provider (if any) is in use. The default implementation is a **no‑op**, which
keeps the CLI working even when no API keys are configured.

How to extend
-------------
Create a subclass (e.g., `OpenAISummarizer`, `AnthropicSummarizer`) that
implements `summarize(...)` and return the rewritten `(title, body)` pair.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple

__all__ = [
    "Summarizer",
    "PROMPT",
    "SYSTEM_HINT",
]


@dataclass
class Summarizer:
    """Base no‑op summarizer so the app runs without AI deps."""

    model: str | None = None

    def summarize(self, title: str, body: str, *, path: str, snippet: str) -> Tuple[str, str]:
        """Return `(title, body)` unchanged by default.

        Subclasses should override this to call an AI provider and return
        improved text. Implementations must be **pure** (no file I/O) and
        resilient to provider/network failures, returning the inputs on error.
        """
        return title, body


PROMPT = (
    "You are an engineering aide. Rewrite the TITLE (≤80 chars, imperative) and BODY "
    "to be clear, specific, and actionable. Preserve code/path facts. Return Markdown."
)

SYSTEM_HINT = (
    "When in doubt, prefer concise, technical phrasing. Do not invent requirements."
)
