"""Proves causes: revert one change in a copy of head, measure again, see whether the cost is gone."""

from __future__ import annotations

import math
import shutil
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from perfculprit.attribution import Unit
from perfculprit.compare import MemoryResult, Plan, contaminated, measure_round, memory_samples
from perfculprit.config import Settings, Workload
from perfculprit.errors import WorkloadError
from perfculprit.gitrepo import revert_hunks
from perfculprit.runner import Runner, Sample
from perfculprit.stats import trimmed_interval, trimmed_mean

CONFIRMED = 0.5  # share of the regression that has to disappear
PARTIAL = 0.2


@dataclass
class Trial:
    units: list[Unit]
    status: str  # confirmed | partial | rejected | broken
    recovery: float | None = None
    detail: str = ""
    solved: bool = False  # without these units the workload is no longer a regression


@dataclass
class Outcome:
    trials: list[Trial] = field(default_factory=list)
    causes: list[Trial] = field(default_factory=list)
    explained: float = 0.0


@dataclass
class Lab:
    runner: Runner
    workload: Workload
    settings: Settings
    base: Path
    head: Path
    scratch: Path
    plan: Plan
    metric: str  # wall_ns | rss_bytes | peak_bytes | leak_bytes_per_call
    memory: MemoryResult | None = None  # traced runs of base and head: near deterministic, so reused

    def _variant(self, units: list[Unit]) -> Path:
        # same path length as the base and head snapshots: path length alone can shift timings
        target = self.scratch / "undo"
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(self.head, target, symlinks=True)
        revert_hunks(self.base, self.head, target, [h for u in units for h in u.hunks])
        self.runner.setup(target)
        return target

    def _timed(self, variant: Path) -> tuple[float, bool, bool]:
        arms = {"base": self.base, "head": self.head, "undo": variant}
        rounds: list[dict[str, Sample]] = []
        attempt = rejected = 0
        while len(rounds) < self.settings.verify_rounds:
            attempt += 1
            samples = measure_round(self.runner, self.workload, arms, self.plan, seed=10_000 + attempt)
            if contaminated(samples, self.settings.max_wait_share) and rejected < self.settings.verify_rounds // 2:
                rejected += 1
                continue
            rounds.append(samples)

        def logs(a: str, b: str) -> list[float]:
            return [math.log(max(getattr(r[a], self.metric), 1) / max(getattr(r[b], self.metric), 1)) for r in rounds]

        head, undone = (math.exp(trimmed_mean(logs(arm, "base"))) for arm in ("head", "undo"))
        if head <= 1:
            return 0.0, False, False
        limit = self.settings.memory_threshold if self.metric == "rss_bytes" else self.settings.time_threshold
        # share of the added cost, not of its logarithm: costs of separate causes add up
        certain = trimmed_interval(logs("head", "undo"), self.settings.alpha)[0] > 0
        return (head - undone) / (head - 1), certain, undone < 1 + limit

    def _traced(self, variant: Path) -> tuple[float, bool, bool]:
        assert self.memory is not None
        plan = self.memory.plan
        if self.metric == "peak_bytes":
            plan = replace(plan, leak_chunk=0)
        undone = memory_samples(self.runner, self.workload, variant, plan)
        runs = {**self.memory.samples, "undo": undone}
        values = {name: [sample[self.metric] for sample in samples] for name, samples in runs.items()}
        base, head, undo = (statistics.median(values[n]) for n in ("base", "head", "undo"))
        if head <= base:
            return 0.0, False, False
        if self.metric == "peak_bytes":
            left = max(self.settings.memory_min_bytes, base * self.settings.memory_threshold)
        else:
            left = self.settings.leak_min_bytes_per_call
        return (head - undo) / (head - base), max(values["undo"]) < min(values["head"]), undo - base < left

    def test(self, units: list[Unit]) -> Trial:
        try:
            variant = self._variant(units)
            traced = self.metric in ("peak_bytes", "leak_bytes_per_call")
            recovery, certain, solved = self._traced(variant) if traced else self._timed(variant)
        except WorkloadError as exc:
            return Trial(units, "broken", detail=str(exc).splitlines()[0])
        if certain and recovery >= CONFIRMED:
            return Trial(units, "confirmed", recovery, solved=solved)
        return Trial(units, "partial" if certain and recovery >= PARTIAL else "rejected", recovery)

    def run(self, ranked: list[Unit], progress: Callable[[str], None] = lambda _: None) -> Outcome:
        """Test units one at a time, best guess first, until one of them alone ends the regression or
        the findings add up to nearly all of it.  If they explain too little, test the plausible ones
        together: the cause may need two changes."""
        out = Outcome()
        suspects = [u for u in ranked if not u.inert][: self.settings.max_suspects]
        for unit in suspects:
            trial = self.test([unit])
            out.trials.append(trial)
            if trial.status == "broken" and unit.needs:
                trial = self.test([unit, *unit.needs])
                out.trials.append(trial)
            recovery = "" if trial.recovery is None else f", {trial.recovery:.0%} of the added cost gone"
            progress(f"{self.workload.name}: without {', '.join(u.label for u in trial.units)}: {trial.status}{recovery}")
            if trial.status in ("confirmed", "partial"):
                out.causes.append(trial)
                out.explained += trial.recovery or 0.0
            if trial.solved or len(out.causes) > 1 and out.explained >= 0.95:
                break
        if out.explained < CONFIRMED and len(suspects) > 1 and all(len(t.units) < len(suspects) for t in out.trials):
            trial = self.test(suspects)
            out.trials.append(trial)
            progress(f"{self.workload.name}: without {len(suspects)} changes together: {trial.status}")
            if trial.status == "confirmed":
                out.causes, out.explained = [trial], trial.recovery or 0.0
        out.causes.sort(key=lambda t: -(t.recovery or 0.0))
        return out
