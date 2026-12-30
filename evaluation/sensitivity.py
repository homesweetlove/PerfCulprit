"""How often is a slowdown of known size found?

    python evaluation/sensitivity.py --repeat 10

The benchmark runs the same loop a fixed number of times; the change only raises that number, so
the true slowdown is known (less a constant cost per call far below 1 %).
"""

from __future__ import annotations

import argparse
import json
import tempfile
from collections import Counter
from pathlib import Path

from run_eval import HERE, fingerprint

from perfculprit.compare import compare_time
from perfculprit.config import Settings, Workload
from perfculprit.runner import Runner

STEPS = 2000
CODE = "def work():\n    total = 0\n    for i in range({n}):\n        total += (i * 7) % 13\n    return total\n"
BENCH = "from work import work\n\n\ndef bench_work():\n    return work()\n"


def measure(slowdown_pct: int) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="perfculprit-sens-") as tmp:
        arms = {name: Path(tmp) / name for name in ("base", "null", "head")}
        for name, folder in arms.items():
            folder.mkdir()
            n = STEPS * (100 + (slowdown_pct if name == "head" else 0)) // 100
            (folder / "work.py").write_text(CODE.format(n=n))
            (folder / "bench_work.py").write_text(BENCH)
        settings = Settings()
        workload = Workload("work", "bench_work.py", "bench_work")
        result = compare_time(Runner(settings, HERE), workload, arms, settings)
        return {"verdict": result.comparison.verdict, "ratio": result.comparison.ratio, "rounds": result.comparison.n}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=10)
    parser.add_argument("--slowdowns", type=int, nargs="+", default=[5, 15, 20, 30])
    args = parser.parse_args()
    rows = []
    for pct in args.slowdowns:
        runs = [measure(pct) for _ in range(args.repeat)]
        rows.append({"slowdown_pct": pct, "verdicts": Counter(r["verdict"] for r in runs), "runs": runs})
        print(pct, dict(rows[-1]["verdicts"]), [round(r["ratio"], 3) for r in runs], flush=True)
        out = {"tool": fingerprint(), "threshold_pct": 10, "rows": rows}
        (HERE / "results" / "sensitivity.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
