from __future__ import annotations

import pytest

from perfculprit.provenance import declared_tool
from perfculprit.redaction import mask

DEV = "Dev <dev@example.com>"


@pytest.mark.parametrize(
    ("author", "message", "tool"),
    [
        (DEV, "x\n\nCo-Authored-By: Claude Opus <noreply@anthropic.com>", "Claude"),
        (DEV, "x\n\n🤖 Generated with [Claude Code](https://claude.com/claude-code)", "Claude"),
        (DEV, "x\n\nCo-authored-by: Copilot <198982749+Copilot@users.noreply.github.com>", "GitHub Copilot"),
        (DEV, "x\n\nCo-authored-by: Cursor <cursoragent@cursor.com>", "Cursor"),
        ("devin-ai-integration[bot] <158243242+devin-ai-integration[bot]@users.noreply.github.com>", "x", "Devin"),
        ("Dev (aider) <dev@example.com>", "x", "Aider"),
        (DEV, "x\n\nAssisted-by: Claude Code", "Claude"),
        (DEV, "x\n\nGenerated-by: claude", "Claude"),
        ("claude[bot] <209825114+claude[bot]@users.noreply.github.com>", "x", "Claude"),
        (DEV, "Add parser\n\nWritten by Claude Dupont", None),
        (DEV, "Fix cursor position in editor", None),
        (DEV, "Remove claude integration", None),
        ("Claude Monet <claude@example.fr>", "Paint", None),
        (DEV, "x\n\nCo-authored-by: Claude Monet <claude@example.fr>", None),
        (DEV, "x\n\nCo-authored-by: Devin Smith <devin@example.com>", None),
        ("dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>", "Bump x", None),
    ],
)
def test_only_declared_tools_count(author: str, message: str, tool: str | None) -> None:
    assert declared_tool(author, message) == tool


def test_masking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEPLOY_TOKEN", "hunter2-hunter2")
    text = mask(
        "a hunter2-hunter2 b ghp_abcdefghijklmnop https://user:pa55word@host/x\n"
        'API_KEY = "sup3rs3cret"\nAuthorization: Bearer abc\nkeyboard = "qwertyuiop"'
    )
    for secret in ("hunter2", "ghp_", "pa55word", "sup3rs3cret", "Bearer abc"):
        assert secret not in text
    assert 'keyboard = "qwertyuiop"' in text


def test_the_working_directory_is_not_a_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PWD", "/home/someone/project")
    monkeypatch.setenv("OLDPWD", "/home/someone/project")
    monkeypatch.setenv("DB_PWD", "hunter2-hunter2")
    assert mask("/home/someone/project/a.py hunter2-hunter2") == "/home/someone/project/a.py [REDACTED]"
