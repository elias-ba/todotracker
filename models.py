from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import List


@dataclass
class Todo:
    path: str
    line: int
    text: str
    snippet_before: List[str]
    snippet_after: List[str]
    todo_id: str