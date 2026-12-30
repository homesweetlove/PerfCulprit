"""Creates or updates one report comment on a pull request."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from perfculprit.errors import PerfCulpritError
from perfculprit.report import MARKER


class GitHubError(PerfCulpritError):
    pass


def _call(method: str, path: str, token: str, body: Any = None) -> Any:
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    request = urllib.request.Request(
        f"{api}/{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "perfculprit",
            "Content-Type": "application/json",
        },
    )  # fmt: skip
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        hint = " (the job needs 'pull-requests: write')" if exc.code in (401, 403, 404) else ""
        raise GitHubError(f"GitHub API {method} {path.split('?')[0]}: HTTP {exc.code}{hint}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise GitHubError(f"GitHub API {method} {path.split('?')[0]}: {exc}") from exc


def pull_request() -> int | None:
    """Number of the pull request being built, or None when commenting is not possible or not safe:
    other events, and forks, whose jobs only get a read-only token."""
    if os.environ.get("GITHUB_EVENT_NAME") != "pull_request":
        return None
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    pr = event["pull_request"]
    head = (pr["head"].get("repo") or {}).get("full_name")
    return int(pr["number"]) if head == os.environ["GITHUB_REPOSITORY"] else None


def _login(token: str) -> str | None:
    """Account behind a personal token.  The job's own token has none and posts as a bot."""
    try:
        return str(_call("GET", "user", token)["login"])
    except (GitHubError, KeyError, TypeError):
        return None


def upsert_comment(number: int, body: str, token: str) -> str:
    """Edit our earlier comment if there is one, so that a busy PR keeps a single report."""
    repo = os.environ["GITHUB_REPOSITORY"]
    login = _login(token)
    for page in range(1, 31):
        comments = _call("GET", f"repos/{repo}/issues/{number}/comments?per_page=100&page={page}", token)
        for item in comments:
            # only our own comments: anyone can paste the marker into theirs
            author = item.get("user") or {}
            ours = author.get("login") == login if login else author.get("type") == "Bot"
            if ours and (item.get("body") or "").startswith(MARKER):
                _call("PATCH", f"repos/{repo}/issues/comments/{int(item['id'])}", token, {"body": body})
                return "updated"
        if len(comments) < 100:
            break
    _call("POST", f"repos/{repo}/issues/{number}/comments", token, {"body": body})
    return "created"
