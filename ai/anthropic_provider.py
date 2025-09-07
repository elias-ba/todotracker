"""Anthropic-based summarizer for todotracker

Why this module matters
-----------------------
This provider rewrites issue **titles** and **bodies** using Anthropic models
(Claude family). It implements the same `Summarizer` interface as the OpenAI
provider so you can switch via config or env without changing app code.

Behavior
--------
- If the SDK or `ANTHROPIC_API_KEY` is missing, it **no-ops** and returns the
  original `(title, body)` unchanged.
- On any API error, it also falls back to the inputs (resilient in CI).
- The first non-empty line of the model output becomes the **title** (≤80 chars);
  the remaining lines form the **body**.
"""

from __future__ import annotations

import os
from typing import Tuple

try:
    import anthropic  # type: ignore
except Exception:  # pragma: no cover
    anthropic = None  # type: ignore

from .base import Summarizer, PROMPT, SYSTEM_HINT

__all__ = ["AnthropicSummarizer"]


class AnthropicSummarizer(Summarizer):
    def summarize(self, title: str, body: str, *, path: str, snippet: str) -> Tuple[str, str]:
        """Return (title, body) possibly rewritten by an Anthropic model.

        Falls back to the original inputs if the SDK/key are missing or if the
        API call fails for any reason.
        """
        if anthropic is None or not os.getenv("ANTHROPIC_API_KEY"):
            return title, body

        try:
            client = anthropic.Anthropic()
            msg = client.messages.create(
                model=self.model or "claude-3-5-haiku-latest",
                max_tokens=600,
                system=SYSTEM_HINT,
                messages=[
                    {
                        "role": "user",
                        "content": (
                            f"{PROMPT}\n\n"
                            f"Current TITLE:\n{title}\n\n"
                            f"Current BODY (Markdown):\n{body}\n\n"
                            f"Context:\n- File: {path}\n- Snippet:\n```\n{snippet}\n```\n"
                        ),
                    }
                ],
            )
            # Extract text robustly across SDK versions
            md = ""
            try:
                for block in getattr(msg, "content", []) or []:
                    if hasattr(block, "text"):
                        md += getattr(block, "text") or ""
                    elif isinstance(block, dict):
                        md += block.get("text", "")
            except Exception:
                md = ""
        except Exception:
            return title, body

        lines = [l.strip() for l in (md or "").splitlines() if l.strip()]
        if not lines:
            return title, body
        new_title = lines[0][:80]
        new_body = "\n".join(lines[1:]) or body
        return new_title, new_body
