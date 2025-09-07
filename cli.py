"""todotracker CLI

This command-line entrypoint wires together:
- TODO extraction (from `extract.py`)
- GitHub issue sync (from `github_api.py`)
- Optional AI summarization (via `ai.make_summarizer`)
- Config loading (from `config.py`)

Run `todotracker scan` to list detected TODOs.
Run `todotracker sync` to create/update/close GitHub issues.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

from .config import load_config
from .extract import ROOT, extract_todos
from .github_api import (
    build_issue_body,
    build_issue_title,
    close_issue,
    create_issue,
    list_existing_issues,
    patch_issue,
)
from .ai import make_summarizer


CACHE = ROOT / ".todo-sync.json"


# ------------------------------------------------------------
# Cache helpers
# ------------------------------------------------------------

def load_cache() -> Dict[str, dict]:
    if CACHE.exists():
        try:
            return json.loads(CACHE.read_text())
        except Exception:
            return {}
    return {}


def save_cache(c: Dict[str, dict]) -> None:
    CACHE.write_text(json.dumps(c, indent=2, ensure_ascii=False))


# ------------------------------------------------------------
# Repo detection
# ------------------------------------------------------------

def detect_repo_from_origin() -> tuple[str, str]:
    origin = os.popen("git remote get-url origin").read().strip()
    m = re.search(r"github\\.com[:/]([^/]+)/([^/.]+)", origin)
    if not m:
        raise SystemExit("Cannot determine GitHub repo from origin. Use --repo owner/name")
    return m.group(1), m.group(2)


# ------------------------------------------------------------
# CLI
# ------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Sync TODOs to GitHub with optional AI summarization.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    # scan
    sc = sub.add_parser("scan", help="List detected TODOs")
    sc.add_argument("--include", action="append", help="Glob(s) to include")
    sc.add_argument("--exclude", action="append", help="Glob(s) to exclude")

    # sync
    sy = sub.add_parser("sync", help="Create/update/close issues on GitHub")
    sy.add_argument("--repo", help="owner/name override (defaults to origin)")
    sy.add_argument("--label", help="Label for synced issues (default from config)")
    sy.add_argument("--no-close", action="store_true",
                    help="Do not close issues when corresponding TODO disappears")
    sy.add_argument("--no-ai", action="store_true", help="Skip AI polishing of title/body")
    sy.add_argument("--include", action="append", help="Glob(s) to include")
    sy.add_argument("--exclude", action="append", help="Glob(s) to exclude")
    sy.add_argument("--dry-run", action="store_true", help="Print actions without calling GitHub")

    args = ap.parse_args()
    cfg = load_config()

    include = getattr(args, "include", None)
    exclude = getattr(args, "exclude", None)

    todos = extract_todos(include=include, exclude=exclude)
    todos.sort(key=lambda t: (t.path, t.line))

    if args.cmd == "scan":
        for t in todos:
            print(f"{t.todo_id[:8]}  {t.path}:{t.line}  {t.text}")
        print(f"\nFound {len(todos)} TODO(s).")
        return

    # sync flow
    label = (getattr(args, "label", None)
             or cfg.get("label")
             or "todo-sync")

    if getattr(args, "repo", None):
        try:
            owner, repo = args.repo.split("/", 1)
        except ValueError:
            raise SystemExit("--repo must be owner/name")
    else:
        owner, repo = detect_repo_from_origin()

    cache = load_cache()
    existing = list_existing_issues(owner, repo, label)

    summarizer = make_summarizer() if not getattr(args, "no_ai", False) else None

    created: List[dict] = []
    matched: List[dict] = []
    closed: List[dict] = []
    seen_ids: set[str] = set()

    for t in todos:
        seen_ids.add(t.todo_id)

        # Base content
        title = build_issue_title(t)
        body = build_issue_body(t, [label])

        # Optional AI rewrite
        if summarizer is not None:
            snippet = "\n".join(t.snippet_before + t.snippet_after)
            try:
                title, body = summarizer.summarize(title, body, path=t.path, snippet=snippet)
            except Exception:
                # Be resilient: fall back silently if the provider fails
                pass

        if t.todo_id in existing:
            issue = existing[t.todo_id]
            old_title = issue.get("title") or ""
            old_body = (issue.get("body") or "").strip()
            # Ignore hidden markers when comparing bodies
            new_body_cmp = re.sub(r"<!--.*?-->", "", body, flags=re.S).strip()
            old_body_cmp = re.sub(r"<!--.*?-->", "", old_body, flags=re.S).strip()
            if (title != old_title) or (new_body_cmp != old_body_cmp):
                if args.dry_run:
                    print(f"DRY-RUN would patch issue #{issue['number']} -> title/body updated")
                else:
                    patch_issue(owner, repo, issue["number"], title=title, body=body, labels=[label])
            cache[t.todo_id] = {"issue_number": issue["number"], "path": t.path, "line": t.line}
            matched.append({"number": issue["number"], "title": title})
            continue

        # Not seen before → create
        if args.dry_run:
            print(f"DRY-RUN would create issue: {title} [{t.path}:{t.line}] labels={[label]}")
        else:
            issue = create_issue(owner, repo, title, body, [label])
            cache[t.todo_id] = {"issue_number": issue["number"], "path": t.path, "line": t.line}
            created.append({"number": issue["number"], "title": issue["title"]})
            # Gentle pacing for API limits
            time.sleep(0.3)

    # Close issues for TODOs that disappeared
    if not getattr(args, "no_close", False):
        for tid, issue in existing.items():
            if tid not in seen_ids:
                if args.dry_run:
                    print(f"DRY-RUN would close issue #{issue['number']} (id {tid[:8]})")
                else:
                    close_issue(owner, repo, issue["number"], comment="Closing: TODO no longer found in the codebase.")
                    cache.pop(tid, None)
                    closed.append({"number": issue["number"], "title": issue.get("title", "")})

    save_cache(cache)

    print(
        f"Created: {len(created)} | Matched: {len(matched)} | Closed: {len(closed)} | Tracked open: {len(cache)}"
    )


if __name__ == "__main__":
    main()
