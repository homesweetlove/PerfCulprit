"""Markdown and JSON reports.  Code, paths and commit messages come from the pull request and are
treated as untrusted text."""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable
from typing import Any

from reghunt.gitrepo import WORKTREE
from reghunt.redaction import mask_all
from reghunt.texts import TEXTS

MARKER = "<!-- ai-code-regression-hunter -->"
COMMENT_LIMIT = 60_000  # GitHub rejects comments above 65,536 characters
Say = Callable[..., str]


def speaker(lang: str) -> Say:
    table = TEXTS[lang]
    return lambda key, **values: table[key].format(**values)


def _finite(value: Any) -> Any:
    """JSON has no infinity; unbounded values become null."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    return value


def render_json(report: dict[str, Any]) -> str:
    return json.dumps(_finite(mask_all(report)), indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def duration(ns: float) -> str:
    for unit, size in (("s", 1e9), ("ms", 1e6), ("µs", 1e3)):
        if ns >= size:
            return f"{ns / size:.3g} {unit}" if ns / size < 1000 else f"{ns / size:,.0f} {unit}"
    return f"{ns:.3g} ns"


def size(value: float) -> str:
    for unit, scale in (("GiB", 2**30), ("MiB", 2**20), ("KiB", 2**10)):
        if value >= scale:
            return f"{value / scale:.3g} {unit}" if value / scale < 1000 else f"{value / scale:,.0f} {unit}"
    return f"{value:.0f} B"


def change(ratio: float | None, say: Say) -> str:
    """2.4x for large changes, percent for small ones."""
    if ratio is None or not math.isfinite(ratio):
        return ""
    if ratio >= 2:
        return say("times", v=f"{ratio:.1f}" if ratio < 10 else f"{ratio:,.0f}")
    percent = (ratio - 1) * 100
    if abs(percent) < 0.95:
        return say("same")
    return say("slower" if percent > 0 else "faster", v=f"{abs(percent):.0f}%")


def percent(value: float | None) -> str:
    return "–" if value is None else f"{max(0.0, min(1.0, value)) * 100:.0f}%"


def code(text: str) -> str:
    """Inline code that cannot be broken out of; also stops @mentions and links from firing."""
    clean = re.sub(r"\s+", " ", text).replace("`", "'").replace("|", "\\|").strip()
    return f"`{clean or ' '}`"


def fence(lines: list[str], language: str = "") -> list[str]:
    longest = max([len(m) for line in lines for m in re.findall(r"`{3,}", line)], default=2)
    ticks = "`" * max(3, longest + 1)
    return [f"{ticks}{language}", *lines, ticks]


def revision(value: str, say: Say) -> str:
    return say("worktree") if value == WORKTREE else code(value[:10])


def commit_label(sha: str, report: dict[str, Any], say: Say) -> str:
    if sha == WORKTREE:
        return say("uncommitted")
    known = next((c for c in report["commits"] if c["sha"] == sha), None)
    if known is None:
        return code(sha[:10])
    tool = known["ai_tool"]
    return f"{code(sha[:10])} {code(known['subject'][:80])} ({say('ai', tool=tool) if tool else say('no_ai')})"


def title(report: dict[str, Any], say: Say) -> str:
    verdict = report["verdict"]
    return say(f"title.{verdict}", n=sum(w["verdict"] == verdict for w in report["workloads"]))


def scope_line(report: dict[str, Any], say: Say) -> list[str]:
    commits = report["commits"]
    declared = [c["ai_tool"] for c in commits if c["ai_tool"]]
    text = (
        say("commits_ai", n=len(commits), ai=len(declared), tools=", ".join(sorted(set(declared))))
        if declared
        else say("commits", n=len(commits))
    )
    return [text, say("workloads", n=len(report["workloads"]))]


def by_urgency(report: dict[str, Any]) -> list[dict[str, Any]]:
    order = ("regression", "error", "inconclusive", "not_comparable", "improvement", "no_change")
    return sorted(report["workloads"], key=lambda w: order.index(w["verdict"]))


def cells(workload: dict[str, Any], say: Say) -> tuple[str, str, str]:
    """Time, memory and leak columns."""
    if "error" in workload:
        return "–", "–", "–"
    t, m, r = workload["time"], workload["memory"], workload["rss"]

    def pair(before: str, after: str, ratio: float | None) -> str:
        return f"{before} → {after} ({change(ratio, say) or '∞'})"

    time_cell = pair(duration(t["base_ns"]), duration(t["head_ns"]), t["ratio"])
    memory, leak = "–", "–"
    if m:
        memory = pair(size(m["base_bytes"]), size(m["head_bytes"]), m["ratio"])
        if m["leak_verdict"] == "not_measured":
            leak = say("leak.not_measured")
        elif m["leak_verdict"] != "no_change":
            leak = f"{size(m['base_leak_per_call'])} → {size(m['head_leak_per_call'])}"
    elif r:
        memory = pair(size(r["base_bytes"]), size(r["head_bytes"]), r["ratio"])
    return time_cell, memory, leak


def headline(name: str, workload: dict[str, Any], say: Say) -> str:
    if name == "leak":
        m = workload["memory"]
        return say("leak.per_call", v=size(m["head_leak_per_call"]), b=size(m["base_leak_per_call"]), n=m["leak_calls"])
    source = {"time": "time", "memory": "memory", "rss": "rss"}[name]
    return f"{say(f'metric.{name}')} {change(workload[source]['ratio'], say)}".strip()


def cause_lines(cause: dict[str, Any], say: Say) -> list[str]:
    """The conclusion of the revert experiments, one sentence per finding."""
    if "no_code_change" in cause["notes"]:
        return [say("cause.no_code")]
    out = []
    for item in cause["changes"]:
        what = ", ".join(code(u["label"]) for u in item["units"])
        if len(item["units"]) > 1:
            out.append(say("cause.joint", n=len(item["units"]), r=percent(item["recovery"])))
        else:
            out.append(say(f"cause.{item['status']}", what=what, r=percent(item["recovery"])))
    if not out:
        out.append(say("cause.unexplained"))
    if cause["status"] != "confirmed" and cause["untested"]:
        out.append(say("cause.untested", what=", ".join(code(u) for u in cause["untested"][:5])))
    if cause["inseparable"]:
        out.append(say("cause.inseparable", what=", ".join(code(u) for u in cause["inseparable"][:5])))
    blamed = {(u["path"], f) for i in cause["changes"] for u in i["units"] for f in u["functions"]}
    hot = [h for h in cause["hotspots"] if (h["path"], h["function"]) not in blamed and h["share"] >= 0.2]
    if hot and cause["changes"]:
        out.append(
            say("hotspot", what=", ".join(f"{code(h['path'] + '::' + h['function'])} {percent(h['share'])}" for h in hot[:3]))
        )
    return out


def _unit(unit: dict[str, Any], report: dict[str, Any], say: Say) -> list[str]:
    out = []
    if unit["commits"]:
        out.append(f"- {say('written_by', what=', '.join(commit_label(s, report, say) for s in unit['commits'][:3]))}")
    seen = set()
    for hint in unit["hints"]:
        if hint["pattern"] not in seen:
            seen.add(hint["pattern"])
            out.append(f"- {say('line', n=hint['line'])}: {say('p.' + hint['pattern'])}")
    rows = unit["diff"]
    if rows:
        width = min(88, max(len(r["text"]) for r in rows) + 2)
        body = []
        for row in rows:
            count = f"# {say('runs', n=format(row['count'], ','))}" if row["count"] else ""
            body.append(f"{row['sign']}{row['text']:<{width}}{count}".rstrip())
        out += ["", *fence(body, "diff")]
    return out


def _regression(workload: dict[str, Any], report: dict[str, Any], say: Say) -> list[str]:
    heads = ", ".join(headline(n, workload, say) for n in workload["regressed"])
    out = [f"### {code(workload['name'])}: {heads}", ""]
    if "time" in workload["regressed"] and workload["time"]["kind"] != "none":
        out += [say(f"kind.{workload['time']['kind']}"), ""]
    shown: set[tuple[str, ...]] = set()
    for name in workload["regressed"]:
        cause = workload["causes"].get(name)
        if cause is None:
            out += [say("cause.skipped"), ""]
            continue
        prefix = f"**{say(f'metric.{name}')}** · " if len(workload["regressed"]) > 1 else ""
        lines = cause_lines(cause, say)
        out += [prefix + "\n\n".join(lines), ""]
        for item in cause["changes"]:
            for unit in item["units"]:
                key = (unit["label"],)
                if key in shown:
                    continue
                shown.add(key)
                if len(item["units"]) > 1:
                    out += [f"**{code(unit['label'])}**", ""]
                out += [*_unit(unit, report, say), ""]
    return out


def _details(workload: dict[str, Any], say: Say) -> list[str]:
    t = workload["time"]
    low, high = t["ci"]
    level = f"{t['confidence_level'] * 100:.1f}%"
    rows = [
        (say("d.ratio"), f"{t['ratio']:.3f} ({level}: {low:.3f} – {high:.3f})"),
        (say("d.rounds"), say("d.rounds_value", n=t["rounds"], r=t["rejected_rounds"])),
        (say("d.null"), f"{t['null_ratio']:.3f}"),
        (say("d.cpu"), f"{t['cpu_ratio']:.3f}"),
        (say("d.threshold"), f"+{t['threshold'] * 100:.1f}%"),
        (say("evidence"), say(f"evidence.{t['evidence']}")),
    ]
    return [f"**{code(workload['name'])}**", "", "| | |", "|---|---|", *(f"| {a} | {b} |" for a, b in rows), ""]


def render_markdown(report: dict[str, Any], lang: str = "ko") -> str:
    say = speaker(lang)
    report = mask_all(report)
    out = [f"## {title(report, say)}", ""]
    out += [f"{revision(report['base'], say)} → {revision(report['head'], say)} · " + " · ".join(scope_line(report, say)), ""]
    out.append("| " + " | ".join(say(f"col.{c}") for c in ("workload", "verdict", "time", "memory", "leak")) + " |")
    out.append("|---|---|---:|---:|---:|")
    workloads = by_urgency(report)
    for w in workloads:
        verdict = say(f"verdict.{w['verdict']}")
        verdict = f"**{verdict}**" if w["verdict"] in ("regression", "error") else verdict
        out.append("| " + " | ".join([code(w["name"]), verdict, *cells(w, say)]) + " |")
    out.append("")
    for w in workloads:
        if w["verdict"] == "regression":
            out += _regression(w, report, say)
        elif "error" in w:
            tail = w["error"].splitlines()[-12:]
            out += [
                f"### {code(w['name'])}: {say('verdict.' + w['verdict'])}",
                "",
                say(f"error.{w['failed_side']}"),
                "",
                *fence(tail),
                "",
            ]
    notes = []
    if any(w["verdict"] == "inconclusive" and "memory_error" not in w for w in workloads):
        notes.append(say("inconclusive"))
    if any(w.get("time", {}).get("noisy") for w in workloads):
        notes.append(say("noisy"))
    if any((w.get("memory") or {}).get("leak_verdict") == "not_measured" for w in workloads):
        notes.append(say("leak.why_not"))
    notes += [say("memory_error", name=code(w["name"]), error=code(w["memory_error"])) for w in workloads if "memory_error" in w]
    for note in notes:
        out += [f"> {note}", ""]
    measured = [w for w in workloads if "error" not in w]
    if measured:
        env = report["environment"]
        out += [f"<details><summary>{say('details')}</summary>", ""]
        for w in measured:
            out += _details(w, say)
        out += [
            f"{say('d.env')}: {code(env['cpu'])}, {env['cores']} cores, {code(env['platform'])}, Python {code(str(env['python']))}",
            "",
        ]
        out += ["</details>", ""]
    out.append(f"<sub>{say('footer')}</sub>")
    return "\n".join(out) + "\n"


def render_comment(report: dict[str, Any], lang: str = "ko") -> str:
    """Markdown for a PR comment, within GitHub's size limit and with every open block closed."""
    body = f"{MARKER}\n{render_markdown(report, lang)}"
    if len(body.encode()) <= COMMENT_LIMIT:
        return body
    note = f"\n> {speaker(lang)('truncated')}\n"
    lines: list[str] = []
    used, opened = len(note.encode()) + 16, ""
    for line in body.split("\n"):
        used += len(line.encode()) + 1
        if used > COMMENT_LIMIT:
            break
        tick = re.match(r"(`{3,})", line)
        if tick and not opened:
            opened = tick[1]
        elif opened and line == opened:
            opened = ""
        lines.append(line)
    if opened:
        lines.append(opened)
    if "<details>" in "\n".join(lines) and "</details>" not in "\n".join(lines):
        lines += ["", "</details>"]
    return "\n".join(lines) + "\n" + note
