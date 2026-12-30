"""Self-contained HTML report: no network requests, readable without JavaScript, light and dark."""

from __future__ import annotations

import math
from html import escape
from typing import Any

from perfculprit.gitrepo import WORKTREE
from perfculprit.redaction import mask_all
from perfculprit.report import Say, by_urgency, cause_lines, cells, change, code, duration, headline, scope_line, speaker, title

CSS = """
:root{color-scheme:light;--page:#fff;--band:#f6f6f6;--ink:#191919;--ink-2:#5f5f5f;--rule:#e2e2e2;--after:#257de0;--same:#8a8a8a;
--bad:#b3261e;--bad-wash:#fdeceb;--good-wash:#e8f5ea;--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,"D2Coding","Noto Sans Mono CJK KR",monospace}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--page:#191919;--band:#222;--ink:#efefef;--ink-2:#a8a8a8;--rule:#363636;
--after:#338ced;--same:#8f8f8f;--bad:#ff8a80;--bad-wash:#3b2220;--good-wash:#1d3322}}
*{box-sizing:border-box;font-variant-ligatures:no-contextual}
body{margin:0;background:var(--page);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic",sans-serif}
main{max-width:1040px;margin:0 auto;padding:40px 24px 72px;word-break:keep-all;overflow-wrap:break-word}
h1{font-size:30px;line-height:1.25;margin:0 0 6px;letter-spacing:-.01em}
h2{font-size:20px;line-height:1.4;margin:56px 0 4px;overflow-wrap:anywhere}
.meta{color:var(--ink-2);margin:0 0 28px}
code,.code{font-family:var(--mono);font-size:.875em}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th{font-weight:600;text-align:left;color:var(--ink-2);font-size:14px;white-space:nowrap}
th,td{padding:9px 16px 9px 0;border-bottom:1px solid var(--rule);vertical-align:top}
.summary td:first-child{min-width:200px}
.summary td:not(:first-child){white-space:nowrap}
.bad{color:var(--bad);font-weight:600}
.lead{font-size:18px;margin:4px 0 12px}
.cause p{margin:8px 0;max-width:72ch}
ul{padding-left:20px;margin:8px 0;max-width:72ch}
.diff{margin:16px 0;border-top:1px solid var(--rule);border-bottom:1px solid var(--rule)}
.diff table{font-family:var(--mono);font-size:13px;line-height:1.55}
.diff th,.diff td{border:0;padding:1px 12px;white-space:pre}
.diff th{font-family:system-ui,sans-serif;font-size:12px;padding:6px 12px}
.diff td:nth-child(1),.diff td:nth-child(2),.diff th:nth-child(2){text-align:right;color:var(--ink-2);width:1%}
.diff .del{background:var(--bad-wash)}.diff .add{background:var(--good-wash)}
figure{margin:24px 0 8px}
figcaption{font-size:14px;font-weight:600;margin-bottom:4px}
svg{display:block;width:100%;height:auto}.narrow{display:none}
svg text{font:12px system-ui,-apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif;fill:var(--ink-2);font-variant-numeric:tabular-nums}
.dot{stroke:var(--page);stroke-width:2}
.hit{fill:transparent}.hit:hover+.dot,.hit:focus+.dot{stroke:var(--ink)}.hit:focus{outline:none}
details{margin:8px 0}summary{cursor:pointer;color:var(--ink-2);font-size:14px;padding:4px 0}
summary:focus-visible{outline:2px solid var(--after);outline-offset:2px}
.numbers{max-width:560px;font-size:14px}.numbers td,.numbers th{padding:5px 16px 5px 0}
.quiet{color:var(--ink-2);font-size:14px}
#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--page);font-size:13px;padding:5px 9px;border-radius:4px;opacity:0;z-index:2}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:var(--band);padding:12px 16px;font-size:13px;font-family:var(--mono)}
@media (max-width:640px){main{padding:24px 16px 48px}h1{font-size:25px}h2{margin-top:44px}.wide{display:none}.narrow{display:block}}
"""

SCRIPT = """
const tip=document.getElementById('tip');
document.querySelectorAll('.hit').forEach(h=>{
 const show=()=>{const b=h.getBoundingClientRect();tip.textContent=h.getAttribute('aria-label');tip.style.opacity=1;
  const w=tip.offsetWidth;tip.style.left=Math.max(4,Math.min(innerWidth-w-4,b.x+b.width/2-w/2))+'px';tip.style.top=(b.y-tip.offsetHeight-2)+'px'};
 const hide=()=>{tip.style.opacity=0};
 h.addEventListener('pointerenter',show);h.addEventListener('pointerleave',hide);h.addEventListener('focus',show);h.addEventListener('blur',hide)});
"""


def _prose(line: str) -> str:
    """Report sentences mark code with backticks; everything else is escaped."""
    parts = line.replace("\\|", "|").split("`")
    return "".join(f"<code>{escape(p)}</code>" if i % 2 else escape(p) for i, p in enumerate(parts))


def _name(text: str) -> str:
    """Long paths may wrap after a slash or a double colon, not in the middle of a word."""
    return f"<code>{escape(text).replace('/', '/<wbr>').replace('::', '::<wbr>')}</code>"


def _ticks(low: float, high: float) -> list[float]:
    """Round ratios that fit the visible range of a log axis."""
    if high / low > 8:
        steps = [m * 10**e for e in range(-3, 7) for m in ((1,) if high / low > 200 else (1, 3))]
    else:
        span = high - low
        step = next(s for s in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2) if span / s <= 7)
        steps = [round(i * step, 4) for i in range(int(low / step), int(high / step) + 2)]
    return [s for s in steps if low <= s <= high]


def strip_chart(time: dict[str, Any], say: Say, width: int, css: str) -> str:
    """One dot per round.  The A/A row shows what "no change" looks like on this machine."""
    left, right = 120 if width > 600 else 88, 24
    limit = 1 + time["threshold"]
    everything = [*time["points"], *time["null_points"], limit, 1.0]
    low, high = min(everything), max(everything)
    pad = max((high / low) ** 0.06, 1.01)
    low, high = low / pad, high * pad

    def x(value: float) -> float:
        return left + (width - left - right) * math.log(value / low) / math.log(high / low)

    out = [f'<svg class="{css}" viewBox="0 0 {width} 150" role="group" aria-label="{escape(say("chart.title"))}">']
    ticks = _ticks(low, high)
    for tick in ticks[:: 1 if width > 600 else math.ceil(len(ticks) / 4)]:
        label = f"{tick:g}"
        out.append(f'<line x1="{x(tick):.1f}" x2="{x(tick):.1f}" y1="22" y2="118" stroke="var(--rule)"/>')
        out.append(f'<text x="{x(tick):.1f}" y="136" text-anchor="middle">{label}</text>')
    at = x(limit)
    anchor, shift = ("end", -5) if at > width * 0.75 else ("start", 5)
    out.append(
        f'<line x1="{at:.1f}" x2="{at:.1f}" y1="6" y2="118" stroke="var(--ink-2)" stroke-width="1.5" stroke-dasharray="6 4"/>'
    )
    out.append(f'<text x="{at + shift:.1f}" y="14" text-anchor="{anchor}">{escape(say("chart.threshold"))} {limit:.2f}</text>')
    for name, values, y, color in (
        (say("chart.head"), time["points"], 48, "--after"),
        (say("chart.null"), time["null_points"], 92, "--same"),
    ):
        out.append(f'<text x="0" y="{y + 4}">{escape(name)}</text>')
        for i, value in enumerate(values):
            cy = y + ((i * 7) % 5 - 2) * 4  # fixed vertical offsets keep overlapping rounds apart
            label = f"{value:.3f} · {name} · {say('chart.round')} {i + 1}"
            out.append(
                f'<circle class="hit" cx="{x(value):.1f}" cy="{cy}" r="12" tabindex="0" role="img" aria-label="{escape(label)}"/>'
            )
            out.append(f'<circle class="dot" cx="{x(value):.1f}" cy="{cy}" r="5" fill="var({color})" pointer-events="none"/>')
    return "".join(out) + "</svg>"


def _figure(workload: dict[str, Any], say: Say) -> str:
    time = workload["time"]
    rows = "".join(
        f"<tr><td>{i + 1}</td><td>{a:.3f}</td><td>{b:.3f}</td></tr>"
        for i, (a, b) in enumerate(zip(time["points"], time["null_points"]))
    )
    return (
        f"<figure><figcaption>{escape(say('chart.title'))}</figcaption>"
        f"{strip_chart(time, say, 960, 'wide')}{strip_chart(time, say, 360, 'narrow')}</figure>"
        f'<details><summary>{escape(say("table.show"))}</summary><table class="numbers"><tr><th>{escape(say("chart.round"))}</th>'
        f"<th>{escape(say('chart.head'))}</th><th>{escape(say('chart.null'))}</th></tr>{rows}</table></details>"
    )


def _measurements(workload: dict[str, Any], say: Say) -> str:
    t = workload["time"]
    low, high = t["ci"]
    parts = [
        f"{say('d.ratio')} {t['ratio']:.3f} ({t['confidence_level'] * 100:.1f}%: {low:.3f} – {high:.3f})",
        f"{say('d.rounds')} {say('d.rounds_value', n=t['rounds'], r=t['rejected_rounds'])}",
        f"{say('d.cpu')} {t['cpu_ratio']:.3f}",
        f"{say('evidence')} {say('evidence.' + t['evidence'])}",
    ]
    return f'<p class="quiet">{" · ".join(escape(p) for p in parts)}</p>'


def _diff(unit: dict[str, Any], say: Say) -> str:
    if not unit["diff"]:
        return ""
    rows = []
    for row in unit["diff"]:
        count = format(row["count"], ",") if row["count"] else ""
        style = "del" if row["sign"] == "-" else "add"
        rows.append(
            f'<tr class="{style}"><td>{row["line"]}</td><td>{count}</td><td>{escape(row["sign"])} {escape(row["text"])}</td></tr>'
        )
    head = f"<tr><th></th><th>{escape(say('count.column'))}</th><th>{escape(unit['path'])}</th></tr>"
    return f'<div class="diff scroll"><table>{head}{"".join(rows)}</table></div>'


def _commit(sha: str, report: dict[str, Any], say: Say) -> str:
    if sha == WORKTREE:
        return escape(say("uncommitted"))
    known = next((c for c in report["commits"] if c["sha"] == sha), None)
    if known is None:
        return f"<code>{escape(sha[:10])}</code>"
    tool = say("ai", tool=known["ai_tool"]) if known["ai_tool"] else say("no_ai")
    return f"<code>{escape(sha[:10])}</code> {escape(known['subject'][:100])} ({escape(tool)})"


def _causes(workload: dict[str, Any], report: dict[str, Any], say: Say) -> str:
    out, shown = [], set()
    for name in workload["regressed"]:
        cause = workload["causes"].get(name)
        if cause is None:
            out.append(f"<p>{escape(say('cause.skipped'))}</p>")
            continue
        prefix = f"<strong>{escape(say('metric.' + name))}</strong> · " if len(workload["regressed"]) > 1 else ""
        out += [f"<p>{prefix if not i else ''}{_prose(line)}</p>" for i, line in enumerate(cause_lines(cause, say))]
        for unit in (u for item in cause["changes"] for u in item["units"]):
            if unit["label"] in shown:
                continue
            shown.add(unit["label"])
            facts = [say("written_by", what="\0").replace("\0", "") + _commit(s, report, say) for s in unit["commits"][:3]]
            patterns = dict.fromkeys(h["pattern"] for h in unit["hints"])
            first = {h["pattern"]: h["line"] for h in reversed(unit["hints"])}
            facts += [escape(f"{say('line', n=first[p])}: {say('p.' + p)}") for p in patterns]
            if facts:
                out.append("<ul>" + "".join(f"<li>{f}</li>" for f in facts) + "</ul>")
            out.append(_diff(unit, say))
    return f'<div class="cause">{"".join(out)}</div>'


def _workload(workload: dict[str, Any], report: dict[str, Any], say: Say) -> str:
    name = f"<h2>{_name(workload['name'])}</h2>"
    if "error" in workload:
        bad = " bad" if workload["verdict"] == "error" else ""
        return f"{name}<p class='lead{bad}'>{escape(say('error.' + workload['failed_side']))}</p><pre>{escape(workload['error'])}</pre>"
    t = workload["time"]
    if workload["verdict"] == "regression":
        lead = ", ".join(headline(n, workload, say) for n in workload["regressed"])
        body = f'<p class="lead bad">{escape(lead)}</p>'
        if "time" in workload["regressed"] and t["kind"] != "none":
            body += f"<p>{escape(say('kind.' + t['kind']))}</p>"
        body += _causes(workload, report, say)
    else:
        text = f"{duration(t['base_ns'])} → {duration(t['head_ns'])} ({change(t['ratio'], say)})"
        body = f'<p class="lead">{escape(say("verdict." + workload["verdict"]))} · {escape(text)}</p>'
        if workload["verdict"] == "inconclusive" and "memory_error" not in workload:
            body += f"<p>{escape(say('inconclusive'))}</p>"
    if "memory_error" in workload:
        body += f"<p>{_prose(say('memory_error', name=code(workload['name']), error=code(workload['memory_error'])))}</p>"
    if (workload["memory"] or {}).get("leak_verdict") == "not_measured":
        body += f"<p>{escape(say('leak.why_not'))}</p>"
    if t["noisy"]:
        body += f"<p>{escape(say('noisy'))}</p>"
    return f"<section>{name}{body}{_figure(workload, say)}{_measurements(workload, say)}</section>"


def render_html(report: dict[str, Any], lang: str = "ko") -> str:
    say = speaker(lang)
    report = mask_all(report)
    workloads = by_urgency(report)
    sides = [
        escape(say("worktree")) if r == WORKTREE else f"<code>{escape(r[:10])}</code>" for r in (report["base"], report["head"])
    ]
    header = "".join(f"<th>{escape(say('col.' + c))}</th>" for c in ("workload", "verdict", "time", "memory", "leak"))
    rows = []
    for w in workloads:
        css = ' class="bad"' if w["verdict"] in ("regression", "error") else ""
        values = "".join(f"<td>{escape(c)}</td>" for c in cells(w, say))
        rows.append(f"<tr><td>{_name(w['name'])}</td><td{css}>{escape(say('verdict.' + w['verdict']))}</td>{values}</tr>")
    env = report["environment"]
    where = f"{say('d.env')}: {env['cpu']}, {env['cores']} cores, {env['platform']}, Python {env['python']}"
    return (
        f'<!DOCTYPE html>\n<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title(report, say))}</title><style>{CSS}</style></head><body><main>"
        f"<h1>{escape(title(report, say))}</h1>"
        f'<p class="meta">{sides[0]} → {sides[1]} · {escape(" · ".join(scope_line(report, say)))}</p>'
        f'<div class="scroll"><table class="summary"><tr>{header}</tr>{"".join(rows)}</table></div>'
        f"{''.join(_workload(w, report, say) for w in workloads)}"
        f'<p class="quiet" style="margin-top:56px">{escape(where)}<br>{escape(say("footer"))}</p>'
        f'</main><div id="tip" role="presentation"></div><script>{SCRIPT}</script></body></html>\n'
    )
