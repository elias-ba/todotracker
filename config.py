"""Configuration loader for todotracker

Why this module matters
-----------------------
Instead of hardcoding defaults into the CLI, we allow each repo (or CI pipeline)
to specify how todotracker should behave. This way, teams can:
- set a default label for created issues (e.g. `tech-debt` instead of `todo-sync`)
- decide whether AI summarization is used, and which provider/model to call
- auto-assign issues to owners based on file globs
- auto-label issues based on file extensions

Where config comes from
-----------------------
1. **YAML file** — we look for `.todo-sync.yaml` or `.todo-sync.yml` at repo root.
2. **Environment variables** (for CI/CD convenience):
   - `TODO_SYNC_PROVIDER`
   - `TODO_SYNC_MODEL`
   - `TODO_SYNC_LABEL`

How to use it
-------------
In your CLI code:
```python
from todo_sync.config import load_config

cfg = load_config()
print(cfg["provider"], cfg["model"], cfg["label"])
```

You then pass these settings into your sync logic (AI provider, label for issues,
assignment heuristics, etc.).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

import yaml

DEFAULTS: Dict[str, Any] = {
    "label": "todo-sync",
    "provider": "none",  # openai | anthropic | none
    "model": None,
    "owners": [],
    "labels_by_ext": {},
}

# Resolve config file at repo root.
ROOT = Path.cwd()
CFG_PATHS = [ROOT / ".todo-sync.yaml", ROOT / ".todo-sync.yml"]


def load_config() -> Dict[str, Any]:
    """Load configuration from YAML file and environment overrides."""
    cfg: Dict[str, Any] = DEFAULTS.copy()
    for p in CFG_PATHS:
        if p.exists():
            data = yaml.safe_load(p.read_text()) or {}
            # only update keys that are not None
            cfg.update({k: v for k, v in data.items() if v is not None})
            break
    # env overrides (useful in CI/CD)
    if os.getenv("TODO_SYNC_PROVIDER"):
        cfg["provider"] = os.environ["TODO_SYNC_PROVIDER"]
    if os.getenv("TODO_SYNC_MODEL"):
        cfg["model"] = os.environ["TODO_SYNC_MODEL"]
    if os.getenv("TODO_SYNC_LABEL"):
        cfg["label"] = os.environ["TODO_SYNC_LABEL"]
    return cfg