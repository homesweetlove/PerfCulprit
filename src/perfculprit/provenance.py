"""Which commits say they were written with an AI tool?

Only declared provenance counts: trailers, bot accounts and the footers these tools add.  Nothing
is inferred from code style, because such guesses are unreliable and accuse people.  A commit
without a marker is therefore "undeclared", not "human".
"""

from __future__ import annotations

import re

_TOOLS: tuple[tuple[str, str], ...] = (
    ("Claude", r"\bclaude(?:[ -](?:code|opus|sonnet|haiku|fable|ai|\d)|\.ai|\.com|\[bot\])|@anthropic\.com|^\W*claude\W*$"),
    ("GitHub Copilot", r"copilot"),
    ("Cursor", r"cursor(?:agent|\s+agent|\s*<)|@cursor\.com"),
    ("Devin", r"devin-ai|devin\.ai|\bdevin\b.*\[bot\]"),
    ("Codex", r"\bcodex\b|@openai\.com"),
    ("Gemini", r"gemini-code-assist|gemini-cli|google-labs-jules|\bjules\b.*\[bot\]|\bgemini\b"),
    ("Aider", r"\baider\b"),
    ("Windsurf", r"windsurf|codeium"),
    ("Amazon Q", r"amazon-q|amazon q developer"),
)
_TRAILER = re.compile(r"(?im)^co-authored-by\s*:\s*(.+)$")
_ASSISTED = re.compile(r"(?im)^(?:assisted-by|generated-by|ai-assistant)\s*:\s*(.+)$")
_FOOTER = re.compile(r"(?im)^\W*(?:generated|created|written) (?:with|by)\s+(.+)$")


def _match(text: str) -> str | None:
    for name, pattern in _TOOLS:
        if re.search(pattern, text, re.I):
            return name
    return None


def declared_tool(author: str, message: str) -> str | None:
    """Name of the AI tool a commit declares, or None when it declares nothing.

    ``author`` is "Name <email>".  Author names only count for bot accounts and tool-owned
    addresses, so that a person called Claude or Devin is not labelled as a tool.
    """
    if re.search(r"\[bot\]|@anthropic\.com|@cursor\.com|\(aider\)|@openai\.com", author, re.I):
        found = _match(author)
        if found:
            return found
    for line in _TRAILER.findall(message):
        # a trailer needs a tool address or product name; "Claude Monet <c@monet.fr>" is a person
        if re.search(r"\[bot\]|noreply@|@cursor\.com|@openai\.com|copilot|aider|codex|windsurf|gemini", line, re.I):
            found = _match(line)
            if found:
                return found
    for line in _ASSISTED.findall(message) + _FOOTER.findall(message):
        found = _match(line)
        if found:
            return found
    return None
