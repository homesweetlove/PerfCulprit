"""Command line interface."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import signal
import sys
import time
import traceback
from dataclasses import replace
from pathlib import Path

from perfculprit import __version__
from perfculprit.config import CONFIG_NAME, load
from perfculprit.errors import ConfigError, PerfCulpritError
from perfculprit.github import pull_request, upsert_comment
from perfculprit.gitrepo import WORKTREE, Repo
from perfculprit.html_report import render_html
from perfculprit.hunt import hunt
from perfculprit.report import render_comment, render_json, render_markdown

# 3: a workload or the tool itself failed; never to be mistaken for a pass or a regression
EXIT_OK, EXIT_REGRESSION, EXIT_USAGE, EXIT_MEASUREMENT = 0, 1, 2, 3

CONFIG_TEMPLATE = """\
# https://github.com/homesweetlove/PerfCulprit  (all keys: docs/configuration.md)
[settings]
time_threshold = 0.10     # 10 % slower counts as a regression
memory_threshold = 0.10
lang = "ko"               # report language: ko or en

# Without [[workload]] entries, every bench_* function in bench_*.py files is measured.
#
# [[workload]]
# name = "search"
# file = "benchmarks/bench_search.py"
# function = "bench_search"
#
# [[workload]]            # any language; {python} is the configured interpreter
# name = "cli start"
# command = ["{python}", "-m", "mypackage", "--version"]
"""

BENCH_TEMPLATE = '''\
"""Benchmarks for perfculprit.  Each bench_* function is one workload.

Use inputs as large as in production: a slow algorithm looks harmless on ten items.
"""


def setup_example():
    """Optional: fresh input for every call of bench_example, not timed."""
    return list(range(20_000, 0, -1))


def bench_example(data):
    data.sort()
'''


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="perfculprit", description=__doc__ and "Find performance regressions between two Git revisions."
    )
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    compare = commands.add_parser("compare", help="measure two revisions and explain regressions")
    compare.add_argument("--base", help="revision before the change (default: the parent of head)")
    compare.add_argument(
        "--head",
        help=f"revision after the change, or {WORKTREE} (default: {WORKTREE} if tracked files have changes, else HEAD)",
    )
    compare.add_argument(
        "--exact", action="store_true", help="compare diverged branches directly instead of from their merge base"
    )
    compare.add_argument("--repo", type=Path, default=Path(), help="path inside the repository")
    compare.add_argument("--config", type=Path, help=f"configuration file (default: {CONFIG_NAME})")
    compare.add_argument("--only", action="append", metavar="TEXT", help="measure only workloads whose name contains TEXT")
    compare.add_argument("--no-causes", action="store_true", help="skip the search for causes")
    compare.add_argument("--fail-on", choices=("regression", "none"), help="when to exit with code 1")
    compare.add_argument("--lang", choices=("ko", "en"), help="report language")
    compare.add_argument("--json", type=Path, metavar="FILE", help="write the JSON report")
    compare.add_argument("--markdown", type=Path, metavar="FILE", help="write the Markdown report")
    compare.add_argument("--html", type=Path, metavar="FILE", help="write the HTML report")
    compare.add_argument("--quiet", action="store_true", help="no progress messages")

    comment = commands.add_parser("comment", help="post a JSON report to the pull request (GitHub Actions)")
    comment.add_argument("report", type=Path)
    comment.add_argument("--lang", choices=("ko", "en"))

    init = commands.add_parser("init", help="create a configuration and an example benchmark")
    init.add_argument("--repo", type=Path, default=Path())
    return parser


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", errors="backslashreplace")  # file names need not be UTF-8


def _log(message: str, prefix: str) -> None:
    """Messages can quote file names and program output from the pull request.  Every line gets a
    prefix and no control characters, so none of it can act as a command to the CI log."""
    for line in message.splitlines() or [""]:
        print(prefix + _inert("".join(c if c.isprintable() else " " for c in line)), file=sys.stderr, flush=True)


def _inert(text: str) -> str:
    """Break GitHub's workflow command markers, ``::name::`` at the start of a line and ``##[name]``."""
    return re.sub(r"(?m)^(\s*:)(?=:)", "\\1\u200b", text).replace("##[", "#\u200b#[")


def _revisions(repo: Repo, base: str | None, head: str | None, exact: bool) -> tuple[str, str, str | None]:
    head = head or (WORKTREE if repo.is_dirty() else "HEAD")
    if base is None:
        return ("HEAD" if head == WORKTREE else f"{head}^1"), head, None
    if exact:
        return base, head, None
    start, end = repo.resolve(base), repo.resolve("HEAD" if head == WORKTREE else head)
    fork = repo.merge_base(start, end)
    if fork in (start, end):
        return base, head, None
    return fork, head, f"{base} has moved on; comparing from the merge base {fork[:10]} (use --exact to compare directly)"


def _compare(args: argparse.Namespace) -> int:
    repo = Repo(args.repo)
    base, head, notice = _revisions(repo, args.base, args.head, args.exact)
    try:
        config = load(repo.root, args.config, lambda: repo.sources(head, "bench_*.py"))
    except ConfigError as exc:
        if "no workloads" in str(exc) and head != WORKTREE and repo.sources(WORKTREE, "bench_*.py"):
            raise ConfigError(
                f"{exc}\nuncommitted benchmarks exist: commit them, or add --base HEAD~1 --head {WORKTREE}"
            ) from exc
        raise
    if args.only:
        chosen = tuple(w for w in config.workloads if any(text in w.name for text in args.only))
        if not chosen:
            raise PerfCulpritError("--only matches no workload; available: " + ", ".join(w.name for w in config.workloads))
        config = replace(config, workloads=chosen)
    started = time.monotonic()

    def progress(message: str) -> None:
        if not args.quiet:
            _log(" ".join(message.splitlines()), f"[{time.monotonic() - started:6.1f}s] ")

    if notice:
        progress(notice)
    progress(f"comparing {base} -> {head}")
    report = hunt(repo, config, base, head, progress, explain_causes=not args.no_causes)
    lang = args.lang or config.settings.lang
    if args.json:
        _write(args.json, render_json(report))
    markdown = render_markdown(report, lang)
    if args.markdown:
        _write(args.markdown, markdown)
    if args.html:
        _write(args.html, render_html(report, lang))
    print(_inert(markdown) if os.environ.get("GITHUB_ACTIONS") == "true" else markdown, end="")
    if any(w["verdict"] == "error" for w in report["workloads"]):
        return EXIT_MEASUREMENT
    failing = (args.fail_on or config.settings.fail_on) == "regression"
    return EXIT_REGRESSION if failing and report["verdict"] == "regression" else EXIT_OK


def _comment(args: argparse.Namespace) -> int:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    number = pull_request()
    if number is None:
        print("no comment: not a pull request from this repository")
        return EXIT_OK
    if not token:
        raise PerfCulpritError("GH_TOKEN is not set")
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        lang = args.lang or report["settings"]["lang"]
        body = render_comment(report, lang)
    except (OSError, ValueError, KeyError) as exc:
        raise PerfCulpritError(f"{args.report}: not a perfculprit report ({exc})") from exc
    print(f"comment {upsert_comment(number, body, token)} on #{number}")
    return EXIT_OK


def _init(args: argparse.Namespace) -> int:
    root = Repo(args.repo).root
    for path, text in ((root / CONFIG_NAME, CONFIG_TEMPLATE), (root / "benchmarks" / "bench_example.py", BENCH_TEMPLATE)):
        if path.exists():
            print(f"kept    {path.relative_to(root)}")
        else:
            _write(path, text)
            print(f"created {path.relative_to(root)}")
    return EXIT_OK


def _terminate(*_: object) -> None:
    sys.exit(143)  # as an exception, so that running benchmarks are killed and snapshots removed


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    with contextlib.suppress(ValueError):  # not in the main thread
        signal.signal(signal.SIGTERM, _terminate)
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")
    try:
        return {"compare": _compare, "comment": _comment, "init": _init}[args.command](args)
    except PerfCulpritError as exc:
        _log(str(exc), "perfculprit: ")
        return EXIT_USAGE
    except Exception:
        _log(f"internal error\n{traceback.format_exc()}", "perfculprit: ")
        return EXIT_MEASUREMENT
    except KeyboardInterrupt:
        return 130
