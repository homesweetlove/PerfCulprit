"""Which interval should decide?  Simulated coverage and error rates, no real timing involved.

Noise model: paired log ratios = Gaussian jitter plus, with 10 % probability, a one-sided spike on
either arm (a descheduled process).  This is a model of CI noise, not a recording of it; the
end-to-end false positive rate on a real machine is measured by ``run_eval.py``.

    python evaluation/ci_method.py
"""

from __future__ import annotations

import json
import math
import multiprocessing
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from perfculprit.stats import bootstrap_estimates, decide, trimmed_interval, trimmed_mean  # noqa: E402

TRIALS = 1500
ALPHA = 0.05 / 3
SIGMA = 0.06


def draw(rng: random.Random, n: int, shift: float) -> list[float]:
    def arm() -> float:
        return rng.gauss(0, SIGMA / math.sqrt(2)) + (rng.expovariate(1 / 0.25) if rng.random() < 0.1 else 0.0)

    return [shift + arm() - arm() for _ in range(n)]


def boot_interval(values: list[float], seed: int) -> tuple[float, float]:
    boots = sorted(bootstrap_estimates(values, reps=1000, seed=seed))
    k = int(len(boots) * ALPHA / 2)
    return boots[k], boots[len(boots) - 1 - k]


def cell(args: tuple[int, int]) -> list[dict[str, object]]:
    n, shift_pct = args
    rng = random.Random(20261230 + 1000 * n + shift_pct)
    shift = math.log1p(shift_pct / 100)
    tally = {m: {"cover": 0, "regression": 0} for m in ("tukey_mclaughlin", "block_bootstrap")}
    for trial in range(TRIALS):
        values = draw(rng, n, shift)
        est = trimmed_mean(values)
        for name, (lo, hi) in (
            ("tukey_mclaughlin", trimmed_interval(values, ALPHA)),
            ("block_bootstrap", boot_interval(values, trial)),
        ):
            tally[name]["cover"] += lo <= shift <= hi
            tally[name]["regression"] += decide(est, lo, hi, 0.10) == "regression"
    return [
        {
            "n": n,
            "true_change_pct": shift_pct,
            "method": name,
            "coverage": round(t["cover"] / TRIALS, 4),
            "flagged": round(t["regression"] / TRIALS, 4),
        }
        for name, t in tally.items()
    ]


def main() -> None:
    cells = [(n, pct) for n in (40, 20, 10) for pct in (0, 5, 10, 15, 25)]
    with multiprocessing.Pool() as pool:
        rows = sorted((r for rs in pool.imap(cell, cells) for r in rs), key=lambda r: (r["n"], r["true_change_pct"]))
    out = {"trials": TRIALS, "alpha": ALPHA, "sigma": SIGMA, "nominal_coverage": 1 - ALPHA, "rows": rows}
    path = Path(__file__).parent / "results" / "ci_method.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(out, indent=1) + "\n")
    for r in rows:
        print(
            f"n={r['n']:<3} true=+{r['true_change_pct']:<3}% {r['method']:<17} coverage={r['coverage']:.3f} flagged={r['flagged']:.3f}"
        )


if __name__ == "__main__":
    main()
