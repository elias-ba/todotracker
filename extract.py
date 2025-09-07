"""TODO extraction utilities for todotracker

Why this module matters
-----------------------
This module does one thing well: **find TODOs in your repository** in a
language-agnostic way. Keeping this separate from the CLI/GitHub logic makes it
simple to test and evolve (e.g., swapping in a parser like Tree‑sitter later).

What it extracts
----------------
- Line comments that contain the word `TODO` in many styles: `//`, `#`, `--`,
  `;`, `%`, `REM`, etc.
- Basic block comments that contain `TODO`: `/* ... */`, `<!-- ... -->`,
  `{- ... -}`.

Each TODO becomes a `Todo` dataclass with:
- `path` (repo‑relative)
- `line` number
- `text` (the content after `TODO:`)
- `snippet_before` / `snippet_after` (a few lines of context)
- `todo_id` — a stable hash based on path + normalized text + local snippet.

How to use it
-------------
Typical use in `cli.py`:

```python
from todo_sync.extract import extract_todos

todos = extract_todos(include=["**/*.py"], exclude=["vendor/**"])  # optional filters
for t in todos:
    print(t.path, t.line, t.text, t.todo_id)
```

Limitations
-----------
- The block comment detection is heuristic and not a full parser.
- Only the **first line** of a TODO is captured; multi‑line TODOs are truncated.
- If two TODOs are extremely similar and near each other, their `todo_id`s may
  collide after normalization (rare, but possible). The snippet helps reduce it.
"""

from __future__ import annotations

import hashlib
import re
import shlex
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from .models import Todo

# Resolve the repository root once so all paths are relative/consistent.
ROOT = Path(
    subprocess.check_output(shlex.split("git rev-parse --show-toplevel")).decode().strip()
)

# Match common line-comment styles and capture the text following TODO.
LINE_TODO_RE = re.compile(
    r"""(?ix)
    ^\s*(?://|#|--|;|%|REM\b)    # common line comment prefixes
    [^\n]*?\bTODO\b[:\-\s]*      # the word TODO and optional punctuation
    (.*)$                        # capture the remainder of the line
    """
)

# Very lightweight block comment delimiters for a few ecosystems.
BLOCK_PATTERNS = [
    (re.compile(r"/\*"), re.compile(r"\*/")),   # C/Java/JS
    (re.compile(r"<!--"), re.compile(r"-->")),   # HTML/XML/MD
    (re.compile(r"\{\-"), re.compile(r"\-\}")),  # Haskell
]
BLOCK_TODO_RE = re.compile(r"(?i)TODO\b[:\-\s]*(.*)")


def run(cmd: List[str], cwd: Optional[Path] = None) -> str:
    """Run a subprocess and return stdout as text."""
    return subprocess.check_output(cmd, cwd=cwd or ROOT).decode()


def git_ls_files() -> List[Path]:
    """Return the list of tracked files, respecting .gitignore via git."""
    out = run(["git", "ls-files"])
    return [ROOT / p for p in out.strip().splitlines() if p]


def compute_id(path: str, text: str, before: List[str], after: List[str]) -> str:
    """Compute a stable ID for a TODO based on path, normalized text, and context."""
    norm = " ".join(text.split()).lower()
    snippet = "\n".join([l.strip() for l in (before + after)])
    return hashlib.sha1(f"{path}\n{norm}\n{snippet}".encode()).hexdigest()


def extract_line_todos(file: Path, lines: List[str]) -> List[Todo]:
    """Extract TODOs from single-line comments in a file's `lines`."""
    todos: List[Todo] = []
    for i, line in enumerate(lines, start=1):
        m = LINE_TODO_RE.search(line)
        if not m:
            continue
        text = (m.group(1) or "").strip() or "(no detail provided)"
        before = lines[max(0, i - 3) : i - 1]
        after = lines[i : min(len(lines), i + 2)]
        rel = str(file.relative_to(ROOT))
        tid = compute_id(rel, text, before[-2:], after[:2])
        todos.append(Todo(rel, i, text, before[-2:], after[:2], tid))
    return todos


def extract_block_todos(file: Path, content: str) -> List[Todo]:
    """Extract TODOs that appear inside block comments in `content`."""
    todos: List[Todo] = []
    for start_re, end_re in BLOCK_PATTERNS:
        pos = 0
        while True:
            mstart = start_re.search(content, pos)
            if not mstart:
                break
            mend = end_re.search(content, mstart.end())
            if not mend:
                break
            block = content[mstart.end() : mend.start()]
            for tmatch in BLOCK_TODO_RE.finditer(block):
                # Approximate line number by counting newlines up to the TODO start
                prefix = content[: mstart.end() + tmatch.start()]
                line_no = prefix.count("\n") + 1
                lines = content.splitlines()
                before = lines[max(0, line_no - 3) : line_no - 1]
                after = lines[line_no : min(len(lines), line_no + 2)]
                text = (tmatch.group(1) or "").strip() or "(no detail provided)"
                rel = str(file.relative_to(ROOT))
                tid = compute_id(rel, text, before[-2:], after[:2])
                todos.append(Todo(rel, line_no, text, before[-2:], after[:2], tid))
            pos = mend.end()
    return todos


def extract_todos(include: Optional[List[str]] = None, exclude: Optional[List[str]] = None) -> List[Todo]:
    """Scan all tracked files and return a de-duplicated list of TODOs.

    - `include`: optional list of glob patterns to **allow** (e.g. `"**/*.py"`).
    - `exclude`: optional list of glob patterns to **skip** (e.g. `"vendor/**"`).
    """
    from fnmatch import fnmatch

    def allowed(p: Path) -> bool:
        rp = str(p.relative_to(ROOT))
        if exclude and any(fnmatch(rp, pat) for pat in exclude):
            return False
        if include and not any(fnmatch(rp, pat) for pat in include):
            return False
        return True

    todos: List[Todo] = []
    for file in git_ls_files():
        if not allowed(file):
            continue
        try:
            content = file.read_text(errors="ignore")
        except Exception:
            continue
        lines = content.splitlines()
        todos.extend(extract_line_todos(file, lines))
        if any(tok in content for tok in ("/*", "<!--", "{-")):
            todos.extend(extract_block_todos(file, content))

    # Deduplicate by ID to avoid duplicates from overlapping heuristics
    unique: Dict[str, Todo] = {t.todo_id: t for t in todos}
    return list(unique.values())
