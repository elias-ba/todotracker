"""GitHub API helpers for todotracker

Why this module matters
-----------------------
This file centralizes every call we make to GitHub so the rest of the codebase
(`cli.py`, etc.) stays clean and testable. By keeping headers, pagination, and
payload shapes here, you can:
- swap auth or API version in one place
- stub or mock these functions in tests
- add rate-limit/backoff or logging uniformly

How to use it
-------------
Typical flow in `cli.py`:
  1) Call `list_existing_issues(owner, repo, label)` to get all open issues the
     tool previously created (identified via the hidden `todo-sync-id` marker).
  2) For each TODO in the repo, build a title/body with `build_issue_title` and
     `build_issue_body`, then either `create_issue(...)` or `patch_issue(...)`.
  3) Optionally close issues that no longer correspond to any TODO using
     `close_issue(...)`.

All functions here are synchronous and raise on HTTP errors so failures are
obvious in CI and can be retried by the workflow runner.
"""

from __future__ import annotations

import os
import re
import time
from typing import Dict, List, Optional

import requests

from .models import Todo

API_VERSION = "2022-11-28"


# ---------------------------------------------------------------------------
# Auth & headers
# ---------------------------------------------------------------------------

def gh_headers() -> Dict[str, str]:
    """Return GitHub REST headers using the env token.

    Requires `GITHUB_TOKEN` to be set in the environment. We keep API version
    explicit for forward-compat.
    """
    tok = os.environ.get("GITHUB_TOKEN")
    if not tok:
        raise SystemExit("Set GITHUB_TOKEN in env.")
    return {
        "Authorization": f"Bearer {tok}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": API_VERSION,
    }


# ---------------------------------------------------------------------------
# Read issues (with pagination) and find ones that contain our hidden marker
# ---------------------------------------------------------------------------

def list_existing_issues(owner: str, repo: str, label: str) -> Dict[str, dict]:
    """Return a map of {todo_id -> issue_obj} for open issues with `label`.

    We parse `<!-- todo-sync-id: <hex> -->` out of the issue body to match
    issues with TODOs deterministically across runs.
    """
    url = f"https://api.github.com/repos/{owner}/{repo}/issues"
    params = {"state": "open", "labels": label, "per_page": 100}
    out: Dict[str, dict] = {}

    while True:
        r = requests.get(url, headers=gh_headers(), params=params, timeout=30)
        r.raise_for_status()
        items = r.json() or []
        for it in items:
            body = it.get("body") or ""
            m = re.search(r"todo-sync-id:\s*([0-9a-f]{7,40})", body)
            if m:
                out[m.group(1)] = it
        # pagination via Link header
        link = r.headers.get("Link", "")
        next_url = None
        for part in link.split(","):
            if 'rel="next"' in part:
                next_url = part[part.find("<") + 1 : part.find(">")]
        if not next_url:
            break
        url, params = next_url, None
        # polite pacing to avoid secondary rate limits
        time.sleep(0.2)

    return out


# ---------------------------------------------------------------------------
# Issue content helpers
# ---------------------------------------------------------------------------

def build_issue_title(todo: Todo) -> str:
    """Create a concise, capitalized title from a TODO's text.

    We cap titles at ~80 chars to keep them readable in lists.
    """
    title = (todo.text or "Refactor/cleanup TODO").strip()
    if len(title) > 80:
        title = title[:77] + "…"
    return title[0:1].upper() + title[1:]


def build_issue_body(todo: Todo, extra_labels: List[str]) -> str:
    """Compose a Markdown body including context and hidden todo ID marker."""
    ctx = "\n".join(
        todo.snippet_before + [f">>> LINE {todo.line} <<<"] + todo.snippet_after
    )
    code = "\n" + ctx + "\n"
    lbls = ", ".join(sorted(set(extra_labels))) or "(none)"
    return (
        f"**Source**\n- File: `{todo.path}`\n- Line: {todo.line}\n\n"
        f"**Original TODO**\n> {todo.text}\n\n"
        f"**Context**\n```\n{code}```\n\n"
        f"**Labels (inferred)**: {lbls}\n\n"
        f"<!-- todo-sync-id: {todo.todo_id} -->"
    )


# ---------------------------------------------------------------------------
# Create / update / close issues
# ---------------------------------------------------------------------------

def create_issue(
    owner: str,
    repo: str,
    title: str,
    body: str,
    labels: List[str],
    assignees: Optional[List[str]] = None,
) -> dict:
    """Create a new GitHub issue and return the created JSON object."""
    url = f"https://api.github.com/repos/{owner}/{repo}/issues"
    payload = {"title": title, "body": body, "labels": labels}
    if assignees:
        payload["assignees"] = assignees
    r = requests.post(url, headers=gh_headers(), json=payload, timeout=30)
    if r.status_code >= 300:
        raise SystemExit(f"Failed to create issue: {r.text}")
    return r.json()


def patch_issue(
    owner: str,
    repo: str,
    number: int,
    title: Optional[str] = None,
    body: Optional[str] = None,
    labels: Optional[List[str]] = None,
    assignees: Optional[List[str]] = None,
) -> dict | None:
    """Patch an existing issue. Returns the updated issue JSON or None if no-op."""
    data: dict = {}
    if title is not None:
        data["title"] = title
    if body is not None:
        data["body"] = body
    if labels is not None:
        data["labels"] = labels
    if assignees is not None:
        data["assignees"] = assignees
    if not data:
        return None
    url = f"https://api.github.com/repos/{owner}/{repo}/issues/{number}"
    r = requests.patch(url, headers=gh_headers(), json=data, timeout=30)
    r.raise_for_status()
    return r.json()


def close_issue(owner: str, repo: str, number: int, comment: Optional[str] = None) -> None:
    """Close an issue, optionally leaving a comment explaining why."""
    if comment:
        requests.post(
            f"https://api.github.com/repos/{owner}/{repo}/issues/{number}/comments",
            headers=gh_headers(),
            json={"body": comment},
            timeout=30,
        ).raise_for_status()
    r = requests.patch(
        f"https://api.github.com/repos/{owner}/{repo}/issues/{number}",
        headers=gh_headers(),
        json={"state": "closed"},
        timeout=30,
    )
    r.raise_for_status()


# ---------------------------------------------------------------------------
# (Optional) PR comment utility
# ---------------------------------------------------------------------------

def pr_comment(owner: str, repo: str, pr_number: int, body: str) -> None:
    """Post a comment to a pull request (issues API is used for PR comments)."""
    url = f"https://api.github.com/repos/{owner}/{repo}/issues/{pr_number}/comments"
    r = requests.post(url, headers=gh_headers(), json={"body": body}, timeout=30)
    r.raise_for_status()
