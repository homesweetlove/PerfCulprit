"""Runs perfculprit on cases with known answers and scores it.

    python evaluation/run_eval.py dev
    python evaluation/run_eval.py holdout
    python evaluation/run_eval.py aa --repeat 3            # identical code on both sides
    python evaluation/run_eval.py aa --repeat 3 --burners 6  # the same on an overloaded machine

Every case becomes a two-commit repository.  The tool sees only the repository, never case.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from perfculprit.config import load  # noqa: E402
from perfculprit.gitrepo import Repo  # noqa: E402
from perfculprit.hunt import hunt  # noqa: E402
from perfculprit.report import render_json  # noqa: E402


def fingerprint() -> str:
    """Identifies the tool version a result belongs to, also between releases."""
    digest = hashlib.sha256()
    for path in sorted((HERE.parent / "src" / "perfculprit").glob("*.py")):
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return digest.hexdigest()[:16]


def git(root: Path, *args: str) -> None:
    identity = ["-c", "user.name=eval", "-c", "user.email=eval@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *identity, *args], cwd=root, check=True, capture_output=True)


def fill(root: Path, source: Path) -> None:
    for item in root.iterdir():
        if item.name != ".git":
            shutil.rmtree(item) if item.is_dir() else item.unlink()
    shutil.copytree(source, root, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))


def run_case(case: Path, identical: bool = False) -> tuple[dict[str, Any], float]:
    with tempfile.TemporaryDirectory(prefix="perfculprit-eval-") as tmp:
        root = Path(tmp) / "repo"
        root.mkdir()
        git(root, "init", "-q")
        fill(root, case / "base")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "base")
        if identical:
            (root / "NOTES.md").write_text("no code change\n")
        else:
            fill(root, case / "head")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "head")
        started = time.monotonic()
        repo = Repo(root)
        report = hunt(
            repo,
            load(root, benchmarks=lambda: repo.sources("HEAD", "bench_*.py")),
            "HEAD~1",
            "HEAD",
            explain_causes=not identical,
        )
        return report, time.monotonic() - started


def score(truth: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    (w,) = report["workloads"]
    found: list[str] = []
    for cause in w.get("causes", {}).values():
        if cause["status"] == "confirmed":
            for change in cause["changes"]:
                found += [f"{u['path']}::{f}" for u in change["units"] for f in u["functions"]]
    found = list(dict.fromkeys(found))
    expected = truth["causes"]
    flagged = w["verdict"] == "regression"
    time_data = w.get("time", {})
    return {
        "id": truth["id"], "expected": truth["expected"], "verdict": w["verdict"], "flagged": flagged,
        "expected_metrics": truth["metrics"], "metrics": w.get("regressed", []),
        "expected_causes": expected, "causes": found,
        # the first expected cause has to be named; extra names count against precision
        "cause_hit": bool(expected) and expected[0] in found,
        "cause_exact": bool(expected) and bool(found) and set(found) <= set(expected),
        "ratio": time_data.get("ratio"), "null_ratio": time_data.get("null_ratio"), "rounds": time_data.get("rounds"),
        "rejected": time_data.get("rejected_rounds"), "noisy": time_data.get("noisy"),
        "null_points": time_data.get("null_points"), "error": w.get("error"),
    }  # fmt: skip


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    bad = [r for r in rows if r["expected"] == "regression"]
    good = [r for r in rows if r["expected"] == "none"]
    nulls = [p for r in rows for p in r["null_points"] or []]
    return {
        "regressions": len(bad),
        "detected": sum(r["flagged"] for r in bad),
        "metrics_exact": sum(r["flagged"] and set(r["metrics"]) == set(r["expected_metrics"]) for r in bad),
        "cause_named": sum(r["cause_hit"] for r in bad),
        "cause_only_true": sum(r["cause_exact"] for r in bad),
        "harmless": len(good),
        "false_alarms": sum(r["flagged"] for r in good),
        "inconclusive": sum(r["verdict"] == "inconclusive" for r in rows),
        "errors": sum(r["verdict"] == "error" for r in rows),
        # what "run it once before and once after" would have reported on identical code
        "single_run_false_alarms": sum(p >= 1.1 for p in nulls),
        "single_run_pairs": len(nulls),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=("dev", "holdout", "aa"))
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--burners", type=int, default=0, help="busy background processes")
    parser.add_argument("--only")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    identical = args.split == "aa"
    folders = ["dev", "holdout"] if identical else [args.split]
    cases = [c for f in folders for c in sorted((HERE / "cases" / f).iterdir()) if (c / "case.json").is_file()]
    if args.only:
        cases = [c for c in cases if args.only in c.name]
    out = args.out or HERE / "results" / f"{args.split}{'-loaded' if args.burners else ''}.json"
    out.parent.mkdir(exist_ok=True)
    busy = [subprocess.Popen([sys.executable, "-c", "while True: pass"]) for _ in range(args.burners)]
    rows, environment, version = [], None, fingerprint()
    try:
        for repeat in range(args.repeat):
            for case in cases:
                truth = json.loads((case / "case.json").read_text())
                if identical:
                    truth |= {"expected": "none", "metrics": [], "causes": []}
                report, seconds = run_case(case, identical)
                environment = report["environment"]
                row = score(truth, report) | {"repeat": repeat, "seconds": round(seconds, 1)}
                rows.append(row)
                ok = row["flagged"] == (row["expected"] == "regression") and (not row["expected_causes"] or row["cause_hit"])
                ratio = f"x{row['ratio']:.3f}" if row["ratio"] else "-"
                print(
                    f"{'ok  ' if ok else 'MISS'} {row['id']:<32} {row['verdict']:<12} {ratio:<9} n={row['rounds']} "
                    f"{','.join(row['metrics'])} {row['causes']} {seconds:.0f}s",
                    flush=True,
                )
                if not ok:
                    folder = out.parent / "misses"
                    folder.mkdir(exist_ok=True)
                    (folder / f"{args.split}-{row['id']}.json").write_text(render_json(report))
                data = {
                    "split": args.split,
                    "burners": args.burners,
                    "tool": version,
                    "environment": environment,
                    "summary": summarise(rows),
                }
                out.write_text(json.dumps(data | {"cases": rows}, indent=1, ensure_ascii=False) + "\n")
    finally:
        for p in busy:
            p.kill()
            p.wait()
    print(json.dumps(summarise(rows), indent=1))


if __name__ == "__main__":
    main()
