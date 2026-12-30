"""Paired statistics for A/B performance comparisons (standard library only).

Every measurement round yields one log ratio ``log(head) - log(base)``.  Rounds are the unit of
replication, because batches inside one process share memory layout and hash seed and are not
independent.  The estimator is a 20 % trimmed mean: CI noise is one-sided and heavy-tailed, so a
plain mean would let one descheduled round move the verdict.

The interval is the Tukey-McLaughlin interval for trimmed means.  ``evaluation/ci_method.py``
compares it with the percentile bootstrap at the small sample sizes used here.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any

TRIM = 0.2
LEVELS = ("insufficient", "weak", "moderate", "strong")


def trimmed_mean(values: Sequence[float], trim: float = TRIM) -> float:
    if not values:
        raise ValueError("trimmed_mean needs at least one value")
    ordered = sorted(values)
    cut = int(trim * len(ordered))
    kept = ordered[cut : len(ordered) - cut]
    return math.fsum(kept) / len(kept)


def _beta_fraction(a: float, b: float, x: float) -> float:
    """Continued fraction for the incomplete beta function (modified Lentz)."""
    tiny = 1e-300
    c, d = 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > tiny else tiny)
    result = d
    for m in range(1, 300):
        for numerator in (
            m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)),
            -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1)),
        ):
            d = 1.0 + numerator * d
            d = 1.0 / (d if abs(d) > tiny else tiny)
            c = 1.0 + numerator / c
            c = c if abs(c) > tiny else tiny
            result *= d * c
        if abs(d * c - 1.0) < 1e-14:
            break
    return result


def _t_two_sided_p(t: float, df: float) -> float:
    a, b, x = df / 2.0, 0.5, df / (df + t * t)
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _beta_fraction(a, b, x) / a
    return 1.0 - front * _beta_fraction(b, a, 1.0 - x) / b


@lru_cache(maxsize=512)
def t_quantile(alpha: float, df: int) -> float:
    """Two-sided critical value: P(|T| > t) = alpha."""
    if not 0 < alpha < 1 or df < 1:
        raise ValueError("t_quantile needs 0 < alpha < 1 and df >= 1")
    low, high = 0.0, 1.0
    while _t_two_sided_p(high, df) > alpha:
        high *= 2.0
        if high > 1e12:
            return math.inf
    for _ in range(200):
        mid = (low + high) / 2.0
        if _t_two_sided_p(mid, df) > alpha:
            low = mid
        else:
            high = mid
    return high


def trimmed_interval(values: Sequence[float], alpha: float, trim: float = TRIM) -> tuple[float, float]:
    """Tukey-McLaughlin confidence interval of the trimmed mean."""
    n = len(values)
    cut = int(trim * n)
    kept = n - 2 * cut
    if kept < 2:
        return -math.inf, math.inf
    ordered = sorted(values)
    low, high = ordered[cut], ordered[n - cut - 1]
    wins = [min(max(v, low), high) for v in ordered]
    mean = math.fsum(wins) / n
    variance = math.fsum((v - mean) ** 2 for v in wins) / (n - 1)
    half = t_quantile(alpha, kept - 1) * math.sqrt(variance) / ((kept / n) * math.sqrt(n))
    centre = trimmed_mean(values, trim)
    return centre - half, centre + half


def bootstrap_estimates(values: Sequence[float], reps: int = 1000, seed: int = 0) -> list[float]:
    """Moving-block bootstrap of the trimmed mean, block = round(n^(1/3)) (as in TorchClinic's DCE)."""
    n = len(values)
    if n == 0:
        return []
    rng = random.Random(seed)
    block = max(1, round(n ** (1 / 3)))
    blocks = math.ceil(n / block)
    out = []
    for _ in range(reps):
        sample: list[float] = []
        for _ in range(blocks):
            start = rng.randrange(n - block + 1)
            sample.extend(values[start : start + block])
        out.append(trimmed_mean(sample[:n]))
    return out


@dataclass(frozen=True)
class Comparison:
    """One metric, head against base.  ``ratio`` 1.25 means head costs 25 % more."""

    verdict: str  # regression | improvement | no_change | inconclusive
    ratio: float
    ci: tuple[float, float]
    n: int
    alpha: float
    stability: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def decide(estimate: float, low: float, high: float, threshold: float, band: float | None = None) -> str:
    """``estimate``, ``low`` and ``high`` are log ratios.

    A change needs both size (the estimate reaches the threshold) and certainty (the interval
    excludes zero).  "No change" is a positive claim as well: the whole interval has to lie inside
    the threshold band.  Everything else is reported as inconclusive instead of being rounded to
    a pass.  ``band`` is that band when a drifting machine has raised ``threshold``: drift makes a
    regression harder to prove, but it must not make a pass easier.
    """
    limit = math.log1p(threshold)
    if estimate >= limit and low > 0:
        return "regression"
    if estimate <= -limit and high < 0:
        return "improvement"
    inner = math.log1p(threshold if band is None else band)
    if low > -inner and high < inner:
        return "no_change"
    return "inconclusive"


def compare_paired(log_ratios: Sequence[float], threshold: float, alpha: float, band: float | None = None) -> Comparison:
    if not log_ratios:
        return Comparison("inconclusive", math.nan, (math.nan, math.nan), 0, alpha, 0.0)
    estimate = trimmed_mean(log_ratios)
    low, high = trimmed_interval(log_ratios, alpha)
    verdict = decide(estimate, low, high, threshold, band)
    boots = bootstrap_estimates(log_ratios)
    half = math.log1p(threshold) / 2
    if verdict == "regression":
        hits = sum(b >= half for b in boots)
    elif verdict == "improvement":
        hits = sum(b <= -half for b in boots)
    else:
        hits = sum(abs(b) < 2 * half for b in boots)
    return Comparison(verdict, _exp(estimate), (_exp(low), _exp(high)), len(log_ratios), alpha, hits / len(boots))


def _exp(value: float) -> float:
    return math.inf if value > 700 else math.exp(value)


def evidence_level(stability: float, n: int, *, agrees: bool | None, noisy: bool = False) -> str:
    """Ordinal evidence, not a probability.

    Follows TorchClinic's DCE table.  One rule differs: ``strong`` asks for 30 rounds there; here an
    independent metric that agrees (CPU time, or an exact execution count) can stand in for the
    missing rounds.  A noisy machine or a disagreeing metric caps the level at ``weak``.
    """
    if not math.isfinite(stability) or n < 3 or stability < 0.5:
        return "insufficient"
    if noisy or agrees is False:
        return "weak"
    if stability >= 0.95 and (n >= 30 or (agrees and n >= 8)):
        return "strong"
    if stability >= 0.80 and n >= 8:
        return "moderate"
    return "weak"
