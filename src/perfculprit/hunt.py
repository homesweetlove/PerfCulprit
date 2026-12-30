"""The pipeline: snapshot both revisions, measure, locate, verify, attribute to commits."""

from __future__ import annotations

import os
import platform
import shutil
import tempfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from perfculprit import __version__
from perfculprit.attribution import Key, Profile, Unit, build_units, fold_profile, rank
from perfculprit.compare import LEAK_STEPS, MemoryResult, TimeResult, compare_memory, compare_time, rss_regressed
from perfculprit.config import Config, Workload
from perfculprit.counterfactual import Lab, Outcome, Trial
from perfculprit.errors import PerfCulpritError, WorkloadError
from perfculprit.gitrepo import WORKTREE, Commit, Repo, contained, replace_entry
from perfculprit.patterns import explain
from perfculprit.pyindex import IndexCache
from perfculprit.runner import Runner

Progress = Callable[[str], None]
MAX_CODE_LINES = 24


@dataclass
class Scene:
    repo: Repo
    config: Config
    runner: Runner
    base_rev: str
    head_rev: str
    base: Path
    null: Path
    head: Path
    scratch: Path
    commits: list[Commit]
    overlay: tuple[str, ...]


def overlay_paths(config: Config) -> tuple[str, ...]:
    """Files taken from head on both sides.  Base may lack the benchmark, and an edited benchmark
    must not look like a change in the code under test."""
    paths = set(config.settings.overlay)
    for workload in config.workloads:
        if workload.file:
            folders = Path(workload.file).parent.parts
            # everything below bench*/ belongs to the benchmarks; never overlay a whole package or root
            top = next((i for i, name in enumerate(folders) if name.startswith("bench")), None)
            paths.add(workload.file if top is None else "/".join(folders[: top + 1]))
    return tuple(sorted(paths))


def _apply_overlay(source: Path, target: Path, paths: tuple[str, ...]) -> None:
    for rel in paths:
        replace_entry(contained(source, rel), contained(target, rel))


def _environment(runner: Runner) -> dict[str, Any]:
    model = platform.processor() or platform.machine()
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                model = line.split(":", 1)[1].strip()
                break
    except OSError:
        pass
    return {
        "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
        "cpu": model,
        "cores": os.cpu_count(),
        "python": platform.python_version() if runner.settings.python is None else runner.settings.python,
        "run_queue_wait": Path("/proc/self/schedstat").exists(),
    }


def hunt(
    repo: Repo,
    config: Config,
    base: str,
    head: str,
    progress: Progress = lambda _: None,
    explain_causes: bool = True,
) -> dict[str, Any]:
    """Compare two revisions and return the report as plain data (see docs/report-schema.md)."""
    base_rev, head_rev = repo.resolve(base), repo.resolve(head)
    if base_rev == WORKTREE:
        raise PerfCulpritError("the working tree can only be the head side")
    runner = Runner(config.settings, repo.root)
    with tempfile.TemporaryDirectory(prefix="perfculprit-") as tmp:
        root = Path(tmp).resolve()
        scene = Scene(
            repo, config, runner, base_rev, head_rev,
            root / "base", root / "null", root / "head", root,
            repo.commits(base_rev, head_rev), overlay_paths(config),
        )  # fmt: skip
        progress("writing snapshots")
        repo.snapshot(head_rev, scene.head)
        repo.snapshot(base_rev, scene.base)
        _apply_overlay(scene.head, scene.base, scene.overlay)
        shutil.copytree(scene.base, scene.null, symlinks=True)
        hunks = repo.hunks(base_rev, head_rev)
        runner.changed = sorted({p for h in hunks for p in (h.path, h.base_path) if p.endswith(".py")})
        for path in (scene.base, scene.null, scene.head):
            runner.setup(path)
        results = [_workload(scene, w, hunks, progress, explain_causes) for w in config.workloads]
    return {
        "schema": 1,
        "tool": {"name": "perfculprit", "version": __version__},
        "base": base_rev,
        "head": head_rev,
        "verdict": overall([r["verdict"] for r in results]),
        "environment": _environment(runner),
        "settings": asdict(config.settings),
        "config_source": config.source,
        "commits": [asdict(c) for c in scene.commits],
        "workloads": results,
    }


def overall(verdicts: list[str]) -> str:
    for verdict in ("regression", "error", "inconclusive", "improvement", "not_comparable"):
        if verdict in verdicts:
            return verdict
    return "no_change"


def _time_dict(t: TimeResult) -> dict[str, Any]:
    return {
        "verdict": t.comparison.verdict,
        "ratio": t.comparison.ratio,
        "ci": list(t.comparison.ci),
        "confidence_level": 1 - t.comparison.alpha,
        "rounds": t.comparison.n,
        "rejected_rounds": t.rejected_rounds,
        "threshold": t.threshold,
        "base_ns": t.base_ns,
        "head_ns": t.head_ns,
        "cpu_ratio": t.cpu.ratio,
        "null_ratio": t.null_ratio,
        "kind": t.kind,
        "evidence": t.evidence,
        "noisy": t.noisy,
        "loops": t.plan.loops,
        "points": t.points,
        "null_points": t.null_points,
    }


def _rss_dict(t: TimeResult) -> dict[str, Any] | None:
    if t.rss is None:
        return None
    verdict = t.rss.verdict if t.rss.verdict != "regression" or rss_regressed(t) else "no_change"
    return {"verdict": verdict, "ratio": t.rss.ratio, "base_bytes": t.base_rss, "head_bytes": t.head_rss}


def _memory_dict(m: MemoryResult) -> dict[str, Any]:
    ratio = m.ratio
    return {
        "verdict": m.verdict, "ratio": ratio if ratio != float("inf") else None,
        "base_bytes": m.base_bytes, "head_bytes": m.head_bytes,
        "leak_verdict": m.leak_verdict, "base_leak_per_call": m.base_leak, "head_leak_per_call": m.head_leak,
        "leak_calls": m.plan.leak_chunk * LEAK_STEPS,
    }  # fmt: skip


def _workload(scene: Scene, workload: Workload, hunks: list[Any], progress: Progress, explain_causes: bool) -> dict[str, Any]:
    settings, runner = scene.config.settings, scene.runner
    out: dict[str, Any] = {"name": workload.name, "kind": "python" if workload.is_python else "command"}
    arms = {"base": scene.base, "null": scene.null, "head": scene.head}
    try:
        timing = compare_time(runner, workload, arms, settings, progress)
    except WorkloadError as exc:
        progress(f"{workload.name}: error")
        side = _failing_side(scene, workload)
        # A benchmark that runs only after the change usually measures something new.  There is
        # nothing to compare it with, but nothing is broken either.
        return {**out, "verdict": "not_comparable" if side == "base" else "error", "error": str(exc), "failed_side": side}
    memory = None
    if workload.is_python:
        progress(f"{workload.name}: measuring memory")
        try:
            memory = compare_memory(runner, workload, scene.base, scene.head, settings)
        except WorkloadError as exc:  # the time result stands on its own
            out["memory_error"] = str(exc).splitlines()[0]
            progress(f"{workload.name}: no memory result ({out['memory_error']})")
    out |= {"time": _time_dict(timing), "rss": _rss_dict(timing), "memory": _memory_dict(memory) if memory else None}
    problems = []  # (what the user reads, what the counterfactual measures)
    if timing.comparison.verdict == "regression":
        problems.append(("time", "wall_ns"))
    if memory and memory.verdict == "regression":
        problems.append(("memory", "peak_bytes"))
    elif rss_regressed(timing):  # memory that Python's tracer cannot see, or a command
        problems.append(("rss", "rss_bytes"))
    if memory and memory.leak_verdict == "regression":
        problems.append(("leak", "leak_bytes_per_call"))
    if problems:
        out["verdict"] = "regression"
    else:
        verdicts = [timing.comparison.verdict]
        if memory:
            verdicts += [memory.verdict, memory.leak_verdict]
        elif workload.is_python:
            verdicts.append("inconclusive")  # half a measurement is not a pass
        out["verdict"] = overall(verdicts)
    out["regressed"] = [p[0] for p in problems]
    out["causes"] = {}
    if problems and explain_causes:
        detective = Detective(scene, workload, timing, memory, hunks, progress)
        for name, metric in problems:
            out["causes"][name] = detective.investigate(name, metric)
    return out


def _failing_side(scene: Scene, workload: Workload) -> str:
    """A benchmark that fails only on head points at the change; on both sides, at the benchmark."""
    failed = []
    for name, root in (("base", scene.base), ("head", scene.head)):
        try:
            scene.runner.sample(workload, root, seed=0, loops=1, quick=True)
        except WorkloadError:
            failed.append(name)
    return "both" if len(failed) == 2 else failed[0] if failed else "unstable"


class Detective:
    """Locates and verifies the cause of one regressed workload."""

    def __init__(
        self,
        scene: Scene,
        workload: Workload,
        timing: TimeResult,
        memory: MemoryResult | None,
        hunks: list[Any],
        progress: Progress,
    ) -> None:
        self.scene, self.workload, self.timing, self.progress = scene, workload, timing, progress
        self.memory = memory
        self.base, self.head = IndexCache(scene.base), IndexCache(scene.head)
        self.units = build_units(hunks, self.base, self.head, scene.overlay)
        # base file -> head file, so renamed files compare against their former self
        self.renames = {h.base_path: h.path for u in self.units for h in u.hunks if h.base_path != h.path}
        self._profiles: tuple[Profile, Profile] | None = None
        self.counts: tuple[dict[Any, int], dict[Any, int]] | None = None

    def profiles(self) -> tuple[Profile, Profile]:
        if self._profiles is None:
            slowest = max(self.timing.base_ns, self.timing.head_ns)
            calls = max(1, min(self.timing.plan.loops, int(0.5e9 / max(slowest, 1))))
            pair = []
            for root, index in ((self.scene.base, self.base), (self.scene.head, self.head)):
                rows = self.scene.runner.worker("profile", self.workload, root, calls=calls)["rows"]
                pair.append(fold_profile(rows, index))
            self._profiles = pair[0], pair[1]
        return self._profiles

    def _renamed(self, key: Key) -> Key:
        return self.renames.get(key[0], key[0]), key[1]

    def _trace(self, with_memory: bool, files: set[str]) -> list[dict[str, Any]]:
        backwards = {new: old for old, new in self.renames.items()}
        out = []
        for root, names in ((self.scene.base, {backwards.get(f, f) for f in files}), (self.scene.head, files)):
            present = sorted(f for f in names if (root / f).is_file())
            out.append(self.scene.runner.worker("lines", self.workload, root, files=present, memory=with_memory))
        return out

    def _delta(self, name: str) -> dict[Key, float]:
        before, after = self.profiles()
        delta: dict[Key, float] = defaultdict(float)
        if name in ("time", "rss"):
            for key, own in after.own.items():
                delta[key] += own
            for key, own in before.own.items():
                delta[self._renamed(key)] -= own
        elif name == "memory":
            files = {k[0] for k in after.own} | {u.path for u in self.units if u.path.endswith(".py")}
            for sign, index, trace in zip((-1, 1), (self.base, self.head), self._trace(True, files)):
                most: dict[Key, float] = defaultdict(float)
                for path, line, net, rise in trace["memory"]:
                    key = path, index[path].scope_at(line)
                    most[key] = max(most[key], net, rise)
                for key, value in most.items():
                    delta[self._renamed(key) if sign < 0 else key] += sign * value
        else:
            assert self.memory is not None
            request = {"leak_chunk": self.memory.plan.leak_chunk, "leak_steps": LEAK_STEPS}
            for sign, root, index in ((-1, self.scene.base, self.base), (1, self.scene.head, self.head)):
                for path, line, size in self.scene.runner.worker("leaks", self.workload, root, **request)["sites"]:
                    key = path, index[path].scope_at(line)
                    delta[self._renamed(key) if sign < 0 else key] += sign * size
        return dict(delta)

    def investigate(self, name: str, metric: str) -> dict[str, Any]:
        scene = self.scene
        self.progress(f"{self.workload.name}: locating the {name} regression")
        notes: list[str] = []
        ranked = sorted(self.units, key=lambda u: (u.inert, u.label))
        delta: dict[Key, float] = {}
        if self.workload.is_python:
            try:
                delta = self._delta(name)
                ranked = rank(self.units, delta, self.profiles()[1].callers, self.head)
            except WorkloadError as exc:  # e.g. the profiler made the call exceed the deadline
                notes.append("profile_failed")
                self.progress(f"{self.workload.name}: no profile ({str(exc).splitlines()[0]})")
        lab = Lab(
            scene.runner,
            self.workload,
            scene.config.settings,
            scene.base,
            scene.head,
            scene.scratch,
            self.timing.plan,
            metric,
            self.memory,
        )
        outcome = lab.run(ranked, self.progress)
        if not [u for u in ranked if not u.inert]:
            notes.append("no_code_change")
        return self._describe(outcome, ranked, delta, notes)

    def _describe(self, outcome: Outcome, ranked: list[Unit], delta: dict[Key, float], notes: list[str]) -> dict[str, Any]:
        broken = [t for t in outcome.trials if t.status == "broken"]
        hot = sorted(((v, k) for k, v in delta.items() if v > 0), reverse=True)[:5]
        total = sum(v for v in delta.values() if v > 0) or 1.0
        return {
            "status": "confirmed" if outcome.explained >= 0.5 else "partial" if outcome.causes else "unexplained",
            "explained": outcome.explained,
            "changes": [self._change(t) for t in outcome.causes],
            "tested": [
                {"change": [u.label for u in t.units], "status": t.status, "recovery": t.recovery, "detail": t.detail}
                for t in outcome.trials
            ],
            "inseparable": [
                t.units[0].label for t in broken if len(t.units) == 1 and all(t.units[0] not in c.units for c in outcome.causes)
            ],
            "untested": [u.label for u in ranked if not u.inert and all(u not in t.units for t in outcome.trials)],
            "hotspots": [{"path": k[0], "function": k[1], "share": v / total} for v, k in hot if v / total >= 0.05],
            "notes": notes,
        }

    def _line_counts(self) -> tuple[dict[Any, int], dict[Any, int]]:
        if self.counts is None:
            files = {u.path for u in self.units if u.path.endswith(".py")}
            try:
                before, after = self._trace(False, files)
                self.counts = (
                    {(self.renames.get(f, f), n): c for f, n, c in before["counts"]},
                    {(f, n): c for f, n, c in after["counts"]},
                )
            except WorkloadError:
                self.counts = {}, {}
        return self.counts

    def _change(self, trial: Trial) -> dict[str, Any]:
        units = []
        for unit in trial.units:
            commits = sorted({s for h in unit.hunks for s in self.scene.repo.blame(h, self.scene.base_rev, self.scene.head_rev)})
            changed = {n for h in unit.hunks for n in range(h.head_start, h.head_start + h.head_len)}
            hints = []
            if unit.path.endswith(".py"):
                functions = tuple(n for n in unit.names if n != "<module>")
                before = self.base[unit.hunks[0].base_path]
                hints = [{"pattern": p, "line": n} for p, n in explain(before, self.head[unit.path], functions, changed)]
            units.append(
                {
                    "path": unit.path, "functions": list(unit.names), "label": unit.label,
                    "commits": commits, "hints": hints, "diff": self._diff(unit),
                }
            )  # fmt: skip
        return {"status": trial.status, "recovery": trial.recovery, "units": units}

    def _diff(self, unit: Unit) -> list[dict[str, Any]]:
        """The change itself, with how often each line ran on either side."""
        before, after = self._line_counts() if self.workload.is_python else ({}, {})
        base, head = self.scene.base / unit.hunks[0].base_path, self.scene.head / unit.path
        texts = [p.read_bytes().decode("utf-8", "replace").split("\n") if p.is_file() else [] for p in (base, head)]
        rows: list[dict[str, Any]] = []
        for h in sorted(unit.hunks, key=lambda h: h.head_start):
            for sign, text, start, length, counts in (
                ("-", texts[0], h.base_start, h.base_len, before), ("+", texts[1], h.head_start, h.head_len, after),
            ):  # fmt: skip
                for n in range(start, min(start + length, len(text) + 1)):
                    rows.append({"sign": sign, "line": n, "text": text[n - 1][:200], "count": counts.get((unit.path, n))})
        if len(rows) > MAX_CODE_LINES:  # keep the busiest lines, in file order
            keep = sorted(range(len(rows)), key=lambda i: -(rows[i]["count"] or 0))[:MAX_CODE_LINES]
            rows = [rows[i] for i in sorted(keep)]
        return rows
