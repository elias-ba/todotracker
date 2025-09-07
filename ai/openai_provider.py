"""OpenAI-based summarizer for todotracker

Why this module matters
-----------------------
This provider turns raw TODO text into cleaner issue **titles** and **bodies**
using OpenAI. It implements the common `Summarizer` interface so you can swap
providers (e.g., Anthropic) without changing the rest of the app.

How it works
------------
- If `OPENAI_API_KEY` is missing or the SDK is unavailable, it gracefully
  no-ops and returns the original title/body.
- Uses `chat.completions.create` to rewrite content. The **first non-empty line**
  of the model output is treated as the title (≤80 chars), the rest as the body.

Usage
-----
```python
from todo_sync.ai.openai_provider import OpenAISummarizer

summ = OpenAISummarizer(model="gpt-4o-mini")
new_title, new_body = summ.summarize(title, body, path=t.path, snippet=ctx)
```
"""

from __future__ import annotations

import os
from typing import Tuple

try:
    from openai import OpenAI  # type: ignore
except Exception:  # pragma: no cover
    OpenAI = None  # type: ignore

from .base import Summarizer, PROMPT, SYSTEM_HINT

__all__ = ["OpenAISummarizer"]


class OpenAISummarizer(Summarizer):
    def summarize(self, title: str, body: str, *, path: str, snippet: str) -> Tuple[str, str]:
        """Return (title, body) possibly rewritten by an OpenAI model.

        Falls back to the original inputs if the SDK/key are missing or if the
        API call fails for any reason.
        """
        if OpenAI is None or not os.getenv("OPENAI_API_KEY"):
            return title, body

        try:
            client = OpenAI()
            content = [
                {"role": "system", "content": SYSTEM_HINT},
                {
                    "role": "user",
                    "content": (
                        f"{PROMPT}\n\n"
                        f"Current TITLE:\n{title}\n\n"
                        f"Current BODY (Markdown):\n{body}\n\n"
                        f"Context:\n- File: {path}\n- Snippet:\n```\n{snippet}\n```\n"
                    ),
                },
            ]
            resp = client.chat.completions.create(
                model=self.model or "gpt-4o-mini",
                messages=content,
            )
            md = resp.choices[0].message.content or ""
        except Exception:
            # Be resilient to network/rate-limit issues
            return title, body

        # Heuristic: first non-empty line → title, rest → body
        lines = [line.strip() for line in md.splitlines() if line.strip()]
        if not lines:
            return title, body

        new_title = lines[0][:80]
        new_body = "\n".join(lines[1:]) or body
        return new_title, new_body
