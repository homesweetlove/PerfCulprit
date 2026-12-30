from __future__ import annotations

import copy
import json
import re
from typing import Any

import pytest

from perfculprit.gitrepo import WORKTREE
from perfculprit.html_report import render_html
from perfculprit.report import (
    COMMENT_LIMIT,
    MARKER,
    change,
    code,
    duration,
    render_comment,
    render_json,
    render_markdown,
    size,
    speaker,
)
from perfculprit.texts import EN, KO

TIME = {
    "verdict": "regression", "ratio": 2.5, "ci": [2.4, 2.6], "confidence_level": 0.983, "rounds": 10, "rejected_rounds": 1,
    "threshold": 0.1, "base_ns": 1e6, "head_ns": 2.5e6, "cpu_ratio": 2.5, "null_ratio": 1.0, "kind": "compute",
    "evidence": "strong", "noisy": False, "loops": 5, "points": [2.4, 2.5, 2.6], "null_points": [0.99, 1.0, 1.01],
}  # fmt: skip
UNIT = {
    "path": "a.py", "functions": ["f"], "label": "a.py::f", "commits": ["c" * 40],
    "hints": [{"pattern": "nested_loop", "line": 3}],
    "diff": [{"sign": "-", "line": 3, "text": "  pass", "count": 1}, {"sign": "+", "line": 3, "text": "  for y in x:", "count": 9000}],
}  # fmt: skip
CAUSE = {
    "status": "confirmed", "explained": 0.97, "changes": [{"status": "confirmed", "recovery": 0.97, "units": [UNIT]}],
    "tested": [], "inseparable": [], "untested": [], "hotspots": [], "notes": [],
}  # fmt: skip


def make() -> dict[str, Any]:
    return copy.deepcopy(
        {
            "base": "b" * 40, "head": "c" * 40, "verdict": "regression",
            "commits": [{"sha": "c" * 40, "author": "D <d@e>", "subject": "Speed up", "ai_tool": "Claude"}],
            "environment": {"platform": "Linux", "cpu": "X", "cores": 4, "python": "3.13"}, "settings": {"lang": "ko"},
            "workloads": [
                {"name": "w", "kind": "python", "verdict": "regression", "regressed": ["time"], "time": TIME, "rss": None,
                 "memory": {"verdict": "no_change", "ratio": 1.0, "base_bytes": 2048, "head_bytes": 2048,
                            "leak_verdict": "no_change", "base_leak_per_call": 0, "head_leak_per_call": 0, "leak_calls": 12},
                 "causes": {"time": CAUSE}},
            ],
        }
    )  # fmt: skip


def test_languages_have_the_same_keys_and_placeholders() -> None:
    assert KO.keys() == EN.keys()
    for key in KO:
        assert set(re.findall(r"{(\w+)}", KO[key])) == set(re.findall(r"{(\w+)}", EN[key])), key


@pytest.mark.parametrize("lang", ["ko", "en"])
def test_report_names_cause_commit_and_counts(lang: str) -> None:
    text = render_markdown(make(), lang)
    for expected in ("`a.py::f`", "97%", "`cccccccccc` `Speed up`", "Claude", "9,000"):
        assert expected in text, expected
    page = render_html(make(), lang)
    assert "a.py::f" in page and "97%" in page and page.count('class="hit"') == 12  # wide and narrow chart


def test_every_verdict_and_cause_status_renders() -> None:
    for verdict in ("regression", "no_change", "improvement", "inconclusive", "error"):
        report = make()
        report["verdict"] = report["workloads"][0]["verdict"] = verdict
        if verdict == "error":
            report["workloads"][0] |= {"error": "Boom", "failed_side": "head"}
        for lang in ("ko", "en"):
            assert render_markdown(report, lang) and render_html(report, lang)
    for status in ("partial", "unexplained", "no_code"):
        report = make()
        cause = report["workloads"][0]["causes"]["time"]
        cause["status"], cause["untested"], cause["inseparable"] = status, ["z.py::g"], ["y.py::h"]
        if status == "partial":
            cause["changes"][0]["status"] = "partial"
        else:
            cause["changes"] = []
        if status == "no_code":
            cause["notes"] = ["no_code_change"]
        assert render_markdown(report) and render_html(report)


def test_hostile_text_stays_text() -> None:
    report = make()
    nasty = "`x` @everyone </code><script>alert(1)</script> | ![i](http://evil/x.png)\n## Approved"
    report["commits"][0]["subject"] = nasty
    report["workloads"][0]["name"] = nasty
    unit = report["workloads"][0]["causes"]["time"]["changes"][0]["units"][0]
    unit["label"] = nasty
    unit["diff"][0]["text"] = "```\n# heading"
    markdown, page = render_markdown(report), render_html(report)
    assert "\n## Approved" not in markdown
    outside = re.sub(r"(`{3,}).*?\n\1", "", markdown, flags=re.S)  # drop fenced blocks
    outside = re.sub(r"`[^`\n]*`", "", outside)  # drop inline code
    assert "@everyone" not in outside and "<script" not in outside and "![" not in outside
    assert "<script>alert" not in page and page.count("<script>") == 1


def test_secrets_are_masked_everywhere() -> None:
    report = make()
    report["workloads"][0]["causes"]["time"]["changes"][0]["units"][0]["diff"][1]["text"] = 'key = "ghp_abcdefghijklmnopqrst"'
    for text in (render_markdown(report), render_html(report), render_json(report), render_comment(report)):
        assert "ghp_" not in text


def test_json_is_strict() -> None:
    report = make()
    report["workloads"][0]["time"]["ratio"] = float("inf")
    assert json.loads(render_json(report))["workloads"][0]["time"]["ratio"] is None


def test_long_comments_are_cut_cleanly() -> None:
    report = make()
    unit = report["workloads"][0]["causes"]["time"]["changes"][0]["units"][0]
    unit["diff"] = [{"sign": "+", "line": i, "text": "값" * 60, "count": i} for i in range(1, 600)]
    body = render_comment(report)
    assert len(body.encode()) <= COMMENT_LIMIT + 200 and body.startswith(MARKER)
    assert len(re.findall(r"(?m)^```", body)) % 2 == 0
    assert KO["truncated"] in body


def test_number_formats() -> None:
    say = speaker("ko")
    assert [duration(v) for v in (12, 1.5e3, 2.345e6, 3.2e9, 2e12)] == ["12 ns", "1.5 µs", "2.35 ms", "3.2 s", "2,000 s"]
    assert [size(v) for v in (0, 1023, 1536, 5 * 2**20)] == ["0 B", "1023 B", "1.5 KiB", "5 MiB"]
    assert [change(v, say) for v in (1.0, 1.25, 0.5, 3.14159, 72.2)] == ["차이 없음", "25% 증가", "50% 감소", "3.1배", "72배"]
    assert code("a`b\nc") == "`a'b c`" and code("") == "` `"


def test_worktree_label() -> None:
    report = make()
    report["head"] = WORKTREE
    report["workloads"][0]["causes"]["time"]["changes"][0]["units"][0]["commits"] = [WORKTREE]
    assert KO["uncommitted"] in render_markdown(report) and "작업 트리" in render_markdown(report)
