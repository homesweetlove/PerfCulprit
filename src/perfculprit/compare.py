"""Measures one workload on both revisions and decides whether it became more expensive."""

from __future__ import annotations

import math
import random
import statistics
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from perfculprit.config import Settings, Workload
from perfculprit.runner import Runner, Sample
from perfculprit.stats import Comparison, compare_paired, evidence_level, trimmed_mean

RSS_MIN_BYTES = 8 * 1024 * 1024
SLOW_CALL_NS = 0.5e9
LEAK_BUDGET_NS = 2e9
LEAK_STEPS = 12


@dataclass
class TimeResult:
    comparison: Comparison
    cpu: Comparison
    rss: Comparison | None
    null_ratio: float
    threshold: float
    kind: str
    evidence: str
    noisy: bool
    rejected_rounds: int
    plan: Plan
    base_ns: float
    head_ns: float
    base_rss: float | None
    head_rss: float | None
    points: list[float] = field(default_factory=list)
    null_points: list[float] = field(default_factory=list)


@dataclass
class MemoryResult:
    verdict: str
    base_bytes: float
    head_bytes: float
    leak_verdict: str
    base_leak: float
    head_leak: float
    plan: MemoryPlan
    samples: dict[str, list[dict[str, Any]]]

    @property
    def ratio(self) -> float:
        return self.head_bytes / self.base_bytes if self.base_bytes else math.inf if self.head_bytes else 1.0


@dataclass(frozen=True)
class Plan:
    loops: int = 1
    quick: bool = False


def calibrate(runner: Runner, workload: Workload, roots: list[Path]) -> Plan:
    """One loop count for every arm.  The slower side sets it, so the slow side alone fills the
    minimum batch time and a large regression cannot multiply the run time."""
    if not workload.is_python:
        for root in roots:  # one unrecorded run each, so file caches and .pyc files are warm
            runner.sample(workload, root, seed=0, loops=1)
        return Plan()
    results = [runner.worker("calibrate", workload, root) for root in roots]
    return Plan(min(int(r["loops"]) for r in results), max(r["per_call_ns"] for r in results) >= SLOW_CALL_NS)


def measure_round(runner: Runner, workload: Workload, arms: Mapping[str, Path], plan: Plan, seed: int) -> dict[str, Sample]:
    """Every arm once, in random order, back to back: slow drift hits all arms alike."""
    order = list(arms)
    random.Random(seed).shuffle(order)
    return {name: runner.sample(workload, arms[name], seed=seed, loops=plan.loops, quick=plan.quick) for name in order}


def contaminated(samples: Mapping[str, Sample], limit: float) -> bool:
    """Judged by run-queue waiting only, never by the measured time itself; dropping slow rounds
    because they are slow would bias the result."""
    return any((s.wait_share or 0.0) > limit for s in samples.values())


def _log_ratio(a: float, b: float) -> float:
    return math.log(max(a, 1e-9) / max(b, 1e-9))


def _against_base(rounds: list[dict[str, Sample]], arm: str, attribute: str) -> list[float]:
    """log(arm) minus the mean log of the two identical base arms."""
    out = []
    for r in rounds:
        one, two = getattr(r["base"], attribute), getattr(r["null"], attribute)
        value = getattr(r[arm], attribute)
        out.append((_log_ratio(value, one) + _log_ratio(value, two)) / 2)
    return out


def penalised_threshold(threshold: float, null_estimate: float) -> float:
    """Base measured against an identical copy of base should show no change.  Drift beyond half
    the threshold is added to what head has to show."""
    limit = math.log1p(threshold)
    return math.expm1(limit + max(0.0, abs(null_estimate) - limit / 2))


def _kind(base: Sample, head: Sample) -> str:
    """What the extra time is made of, in the spirit of TorchClinic's bottleneck types."""
    extra = head.wall_ns - base.wall_ns
    if extra <= 0:
        return "none"
    if (head.wait_share or 0.0) - (base.wait_share or 0.0) >= 0.10:
        return "contention"
    share = (head.cpu_ns - base.cpu_ns) / extra
    return "compute" if share >= 0.7 else "blocking" if share <= 0.3 else "mixed"


def _median_sample(rounds: list[dict[str, Sample]], arms: tuple[str, ...]) -> Sample:
    samples = [r[a] for r in rounds for a in arms]
    waits = [s.wait_share for s in samples if s.wait_share is not None]
    rss = [s.rss_bytes for s in samples if s.rss_bytes is not None]
    return Sample(
        statistics.median(s.wall_ns for s in samples),
        statistics.median(s.cpu_ns for s in samples),
        statistics.median(waits) if waits else None,
        statistics.median(rss) if rss else None,
        max(s.rss_floor for s in samples),
    )


def compare_time(
    runner: Runner,
    workload: Workload,
    arms: Mapping[str, Path],
    settings: Settings,
    progress: Callable[[str], None] = lambda _: None,
) -> TimeResult:
    """``arms`` holds base, null (a second copy of base) and head.

    Rounds are added at fixed looks until the verdict is conclusive.  Looking repeatedly inflates
    false alarms, so the error budget is split evenly over the looks.
    """
    plan = calibrate(runner, workload, [arms["base"], arms["head"]])
    alpha = settings.alpha / len(settings.looks)
    rounds: list[dict[str, Sample]] = []
    rejected = dirty = attempt = 0
    budget = settings.looks[-1] // 2
    comparison = cpu = None
    null_estimate, threshold = 0.0, settings.time_threshold
    for look in settings.looks:
        while len(rounds) < look:
            attempt += 1
            samples = measure_round(runner, workload, arms, plan, seed=attempt)
            if contaminated(samples, settings.max_wait_share):
                if rejected < budget:
                    rejected += 1
                    continue
                dirty += 1
            rounds.append(samples)
        null_estimate = trimmed_mean([_log_ratio(r["null"].wall_ns, r["base"].wall_ns) for r in rounds])
        threshold = penalised_threshold(settings.time_threshold, null_estimate)
        comparison = compare_paired(_against_base(rounds, "head", "wall_ns"), threshold, alpha, settings.time_threshold)
        cpu = compare_paired(_against_base(rounds, "head", "cpu_ns"), threshold, alpha, settings.time_threshold)
        progress(f"{workload.name}: {len(rounds)} rounds, x{comparison.ratio:.3f}, {comparison.verdict}")
        if comparison.verdict != "inconclusive":
            break
    assert comparison is not None and cpu is not None
    base, head = _median_sample(rounds, ("base", "null")), _median_sample(rounds, ("head",))
    noisy = dirty > len(rounds) * 0.2
    kind = _kind(base, head) if comparison.verdict == "regression" else "none"
    agrees: bool | None = None
    if cpu.verdict == comparison.verdict:
        agrees = True
    elif kind == "contention":
        agrees = False
    rss = None
    if base.rss_bytes and head.rss_bytes and max(base.rss_bytes, head.rss_bytes) > 1.1 * max(base.rss_floor, head.rss_floor):
        rss = compare_paired(_against_base(rounds, "head", "rss_bytes"), settings.memory_threshold, alpha)
    return TimeResult(
        comparison=comparison,
        cpu=cpu,
        rss=rss,
        null_ratio=math.exp(null_estimate),
        threshold=threshold,
        kind=kind,
        evidence=evidence_level(comparison.stability, comparison.n, agrees=agrees, noisy=noisy),
        noisy=noisy,
        rejected_rounds=rejected,
        plan=plan,
        base_ns=base.wall_ns,
        head_ns=head.wall_ns,
        base_rss=base.rss_bytes,
        head_rss=head.rss_bytes,
        points=[math.exp(v) for v in _against_base(rounds, "head", "wall_ns")],
        null_points=[math.exp(_log_ratio(r["null"].wall_ns, r["base"].wall_ns)) for r in rounds],
    )


def rss_regressed(result: TimeResult) -> bool:
    return bool(
        result.rss and result.rss.verdict == "regression" and (result.head_rss or 0) - (result.base_rss or 0) >= RSS_MIN_BYTES
    )


@dataclass(frozen=True)
class MemoryPlan:
    """How often a traced process calls the workload.  Tracing can cost many times the normal call."""

    runs: int = 3
    peak_calls: int = 3
    leak_chunk: int = 0  # calls per leak checkpoint; 0 leaves the leak out


def memory_samples(runner: Runner, workload: Workload, root: Path, plan: MemoryPlan) -> list[dict[str, Any]]:
    steps = LEAK_STEPS if plan.leak_chunk else 0
    options = {"peak_calls": plan.peak_calls, "leak_chunk": plan.leak_chunk, "leak_steps": steps}
    return [runner.worker("memory", workload, root, seed=i, **options) for i in range(plan.runs)]


def plan_memory(traced_ns: float) -> MemoryPlan:
    """Fit the leak checkpoints of one run into about two seconds.  When even one call per checkpoint
    takes far longer, measure the peak only."""
    if traced_ns * LEAK_STEPS > 3 * LEAK_BUDGET_NS:
        return MemoryPlan(runs=2, peak_calls=1)
    return MemoryPlan(leak_chunk=max(1, min(25, int(LEAK_BUDGET_NS / (LEAK_STEPS * max(traced_ns, 1))))))


def compare_memory(runner: Runner, workload: Workload, base: Path, head: Path, settings: Settings) -> MemoryResult:
    """Traced allocations are almost deterministic, so a few runs per side and full separation of
    the two groups replace a confidence interval.

    A pilot finds out what a call costs while it is traced.  Both sides then make the same number of
    calls, set by the slower one, so that a bounded cache is equally full on both."""
    pilot = [memory_samples(runner, workload, root, MemoryPlan(runs=1, peak_calls=1))[0] for root in (base, head)]
    plan = plan_memory(max(sample["traced_ns"] for sample in pilot))
    before = memory_samples(runner, workload, base, plan)
    after = memory_samples(runner, workload, head, plan)
    if plan.leak_chunk and statistics.median(s["leak_bytes_per_call"] for s in after) >= settings.leak_min_bytes_per_call:
        # Head keeps memory.  That can also be a bounded cache that is not full yet, on head or on
        # both sides, so watch four times as many calls before judging.
        plan = replace(plan, runs=2, leak_chunk=plan.leak_chunk * 4)
        before = memory_samples(runner, workload, base, plan)
        after = memory_samples(runner, workload, head, plan)

    def judge(key: str, enough: Callable[[float, float], bool]) -> tuple[str, float, float]:
        b, h = [s[key] for s in before], [s[key] for s in after]
        mb, mh = statistics.median(b), statistics.median(h)
        if enough(mb, mh):
            return ("regression" if min(h) > max(b) else "inconclusive"), mb, mh
        if enough(mh, mb):
            return ("improvement" if max(h) < min(b) else "inconclusive"), mb, mh
        return "no_change", mb, mh

    peak = judge("peak_bytes", lambda b, h: h - b >= settings.memory_min_bytes and h >= b * (1 + settings.memory_threshold))
    leak = ("not_measured", 0.0, 0.0)
    if plan.leak_chunk:
        leak = judge("leak_bytes_per_call", lambda b, h: h - b >= settings.leak_min_bytes_per_call)
    return MemoryResult(*peak, *leak, plan=plan, samples={"base": before, "head": after})
