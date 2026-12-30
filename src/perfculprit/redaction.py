"""Best-effort masking of credentials before text leaves the machine (reports, PR comments)."""

from __future__ import annotations

import os
import re
from typing import Any

SECRET_NAME = re.compile(r"(?i)(?:^|_)(?:key|token|secret|password|passwd|credentials?)$|_pwd$")  # not PWD
_PRIVATE_KEY = re.compile(r"-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|\Z)", re.S)
_TOKENS = re.compile(
    r"\beyJ[\w-]+\.[\w-]+\.[\w-]+|\b(?:sk-|gh[pousr]_|github_pat_|xox[abprs]-|AIza|AKIA)[\w-]{8,}|(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"
)
_HEADER = re.compile(r"(?i)(\bauthorization[ \t]*[:=][ \t]*)[^\r\n]+")
_LITERAL = re.compile(
    r"""(?i)((?:api[_-]?key|access[_-]?key|token|password|passwd|secret)["']?\s*[:=]\s*)(?:"[^"\n]{6,}"|'[^'\n]{6,}')"""
)


def mask(text: str) -> str:
    values = [v for k, v in os.environ.items() if SECRET_NAME.search(k) and len(v) >= 8]
    for value in sorted(values, key=len, reverse=True):
        text = text.replace(value, "[REDACTED]")
    text = _PRIVATE_KEY.sub("[REDACTED]", text)
    text = _HEADER.sub(r"\1[REDACTED]", text)
    text = _LITERAL.sub(r"\1[REDACTED]", text)
    return _TOKENS.sub("[REDACTED]", text)


def mask_all(value: Any) -> Any:
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, dict):
        return {k: mask_all(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [mask_all(v) for v in value]
    return value
