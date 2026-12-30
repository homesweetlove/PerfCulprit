from __future__ import annotations

import math
import random

import pytest

from perfculprit.compare import penalised_threshold
from perfculprit.stats import compare_paired, decide, evidence_level, t_quantile, trimmed_interval, trimmed_mean


# Critical values from standard t tables.
@pytest.mark.parametrize(
    ("alpha", "df", "expected"),
    [(0.05, 1, 12.7062), (0.05, 5, 2.5706), (0.01, 3, 5.8409), (0.05, 29, 2.0452), (0.10, 10, 1.8125), (0.001, 20, 3.8495)],
)
def test_t_quantile_matches_published_tables(alpha: float, df: int, expected: float) -> None:
    assert t_quantile(alpha, df) == pytest.approx(expected, abs=1e-4)


def test_trimmed_mean_ignores_extreme_rounds() -> None:
    assert trimmed_mean([1.0] * 8 + [1000.0, -1000.0]) == 1.0
    assert trimmed_mean([3.0]) == 3.0
    with pytest.raises(ValueError):
        trimmed_mean([])


def test_interval_is_unbounded_without_enough_data() -> None:
    assert trimmed_interval([0.1], 0.05) == (-math.inf, math.inf)


def test_interval_shrinks_with_alpha_and_contains_the_estimate() -> None:
    rng = random.Random(1)
    values = [rng.gauss(0.2, 0.05) for _ in range(20)]
    wide, narrow = trimmed_interval(values, 0.01), trimmed_interval(values, 0.10)
    assert wide[0] < narrow[0] < trimmed_mean(values) < narrow[1] < wide[1]


@pytest.mark.parametrize(
    ("estimate", "low", "high", "verdict"),
    [
        (0.20, 0.10, 0.30, "regression"),
        (0.20, -0.01, 0.41, "inconclusive"),  # large but uncertain
        (0.05, 0.03, 0.07, "no_change"),  # certain but below the threshold
        (0.09, 0.06, 0.12, "inconclusive"),  # the interval reaches the threshold
        (0.0, -0.02, 0.02, "no_change"),
        (0.0, -0.30, 0.30, "inconclusive"),  # noise is not evidence of "no change"
        (-0.30, -0.40, -0.20, "improvement"),
    ],
)
def test_decision_table(estimate: float, low: float, high: float, verdict: str) -> None:
    assert decide(estimate, low, high, 0.10) == verdict


def test_drift_does_not_make_a_pass_easier() -> None:
    raised = penalised_threshold(0.10, math.log(1.12))
    assert decide(0.14, 0.139, 0.145, raised, 0.10) == "inconclusive"
    assert decide(0.01, 0.0, 0.02, raised, 0.10) == "no_change"


def test_infinite_and_empty_input() -> None:
    assert compare_paired([], 0.1, 0.05).verdict == "inconclusive"
    big = compare_paired([800.0 + i * 0.001 for i in range(10)], 0.1, 0.05)
    assert big.verdict == "regression" and big.ratio == math.inf


def test_false_alarm_rate_without_change() -> None:
    rng = random.Random(7)
    alarms = sum(
        compare_paired([rng.gauss(0, 0.15) for _ in range(10)], 0.10, 0.05 / 3).verdict == "regression" for _ in range(300)
    )
    assert alarms <= 9  # nominal one-sided rate is 0.8 %


@pytest.mark.parametrize(
    ("stability", "n", "agrees", "noisy", "level"),
    [
        (0.99, 30, None, False, "strong"),
        (0.99, 10, True, False, "strong"),
        (0.99, 10, None, False, "moderate"),
        (0.99, 30, False, False, "weak"),
        (0.99, 30, True, True, "weak"),
        (0.60, 30, True, False, "weak"),
        (0.40, 30, True, False, "insufficient"),
        (float("nan"), 30, True, False, "insufficient"),
        (0.99, 2, True, False, "insufficient"),
    ],
)
def test_evidence_levels(stability: float, n: int, agrees: bool | None, noisy: bool, level: str) -> None:
    assert evidence_level(stability, n, agrees=agrees, noisy=noisy) == level
