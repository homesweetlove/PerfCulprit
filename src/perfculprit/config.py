"""Configuration: ``perfculprit.toml`` or automatic discovery of ``bench_*.py`` files."""

from __future__ import annotations

import ast
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, fields
from pathlib import Path, PurePosixPath
from typing import Any

from perfculprit.errors import ConfigError

CONFIG_NAME = "perfculprit.toml"
SKIP_DIRS = {"venv", "node_modules", "build", "dist", "site-packages"}


@dataclass(frozen=True)
class Workload:
    """Either a Python function (``file`` + ``function``) or an arbitrary command (``command``)."""

    name: str
    file: str | None = None
    function: str | None = None
    command: tuple[str, ...] | None = None

    @property
    def is_python(self) -> bool:
        return self.command is None


@dataclass(frozen=True)
class Settings:
    time_threshold: float = 0.10
    memory_threshold: float = 0.10
    memory_min_bytes: int = 64 * 1024
    leak_min_bytes_per_call: int = 1024
    looks: tuple[int, ...] = (10, 20, 30)
    alpha: float = 0.05
    min_batch_ms: float = 50.0
    max_wait_share: float = 0.05
    timeout_seconds: float = 120.0
    verify_rounds: int = 10
    max_suspects: int = 5
    python: str | None = None
    pythonpath: tuple[str, ...] = (".", "src")
    overlay: tuple[str, ...] = ()
    env: tuple[str, ...] = ()
    setup: tuple[str, ...] | None = None
    lang: str = "ko"
    fail_on: str = "regression"


@dataclass(frozen=True)
class Config:
    settings: Settings = field(default_factory=Settings)
    workloads: tuple[Workload, ...] = ()
    source: str = "discovery"


def _relative(value: Any, what: str) -> str:
    """Reject absolute and parent paths: they would escape the snapshot being measured."""
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{what}: expected a non-empty relative path")
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or ":" in path.parts[0:1]:
        raise ConfigError(f"{what}: {value!r} must stay inside the repository")
    return str(path)


def _strings(value: Any, what: str) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(v, str) and v for v in value):
        raise ConfigError(f"{what}: expected a non-empty list of strings")
    return tuple(value)


def _number(value: Any, what: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ConfigError(f"{what}: expected a number between {low:g} and {high:g}")
    return float(value)


def _settings(raw: dict[str, Any]) -> Settings:
    known = {f.name for f in fields(Settings)}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise ConfigError(f"[settings]: unknown key(s) {', '.join(unknown)}; known keys: {', '.join(sorted(known))}")
    out: dict[str, Any] = {}
    limits: dict[str, tuple[float, float]] = {
        "time_threshold": (0.01, 10), "memory_threshold": (0.01, 10), "alpha": (0.0001, 0.2),
        "min_batch_ms": (1, 10_000), "max_wait_share": (0.001, 1), "timeout_seconds": (1, 7200),
    }  # fmt: skip
    counts: dict[str, tuple[int, int]] = {
        "memory_min_bytes": (0, 2**40), "leak_min_bytes_per_call": (1, 2**40),
        "verify_rounds": (5, 100), "max_suspects": (0, 50),
    }  # fmt: skip
    for key, value in raw.items():
        where = f"[settings] {key}"
        if key in limits:
            out[key] = _number(value, where, *limits[key])
        elif key in counts:
            low, high = counts[key]
            if type(value) is not int or not low <= value <= high:
                raise ConfigError(f"{where}: expected an integer between {low} and {high}")
            out[key] = value
        elif key == "looks":
            if (
                not isinstance(value, list)
                or not value
                or not all(type(v) is int and 5 <= v <= 200 for v in value)
                or sorted(set(value)) != value
            ):
                raise ConfigError(f"{where}: expected increasing round counts between 5 and 200, e.g. [10, 20, 30]")
            out[key] = tuple(value)
        elif key in ("pythonpath", "overlay"):
            out[key] = tuple(_relative(v, where) for v in _strings(value, where))
        elif key in ("env", "setup"):
            out[key] = _strings(value, where)
        elif key == "lang":
            if value not in ("ko", "en"):
                raise ConfigError(f"{where}: expected 'ko' or 'en'")
            out[key] = value
        elif key == "fail_on":
            if value not in ("regression", "none"):
                raise ConfigError(f"{where}: expected 'regression' or 'none'")
            out[key] = value
        elif key == "python":
            if not isinstance(value, str) or not value:
                raise ConfigError(f"{where}: expected an interpreter path")
            out[key] = value
    return Settings(**out)


def _workload(raw: Any, index: int) -> Workload:
    where = f"[[workload]] #{index + 1}"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where}: expected a table")
    unknown = sorted(set(raw) - {"name", "file", "function", "command"})
    if unknown:
        raise ConfigError(f"{where}: unknown key(s) {', '.join(unknown)}")
    if ("command" in raw) == ("file" in raw):
        raise ConfigError(f"{where}: set either 'command' or 'file' + 'function'")
    if "command" in raw:
        command = _strings(raw["command"], f"{where} command")
        return Workload(name=str(raw.get("name") or " ".join(command)), command=command)
    file, function = _relative(raw["file"], f"{where} file"), raw.get("function")
    if not isinstance(function, str) or not function.isidentifier():
        raise ConfigError(f"{where}: 'function' must name a function in {file}")
    return Workload(name=str(raw.get("name") or f"{file}::{function}"), file=file, function=function)


def bench_functions(path: str, source: str) -> list[str]:
    """Names of top-level ``bench_*`` functions, found without importing the file."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError) as exc:
        raise ConfigError(f"{path}: cannot read benchmark file ({exc})") from exc
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef)
    return [n.name for n in tree.body if isinstance(n, kinds) and n.name.startswith("bench_")]


def discover(files: Iterable[tuple[str, str]]) -> tuple[Workload, ...]:
    found = []
    for path, source in sorted(files):
        folders = path.split("/")[:-1]
        if SKIP_DIRS & set(folders) or any(f.startswith(".") for f in folders):
            continue
        found += [Workload(name=f"{path}::{name}", file=path, function=name) for name in bench_functions(path, source)]
    return tuple(found)


def load(root: Path, path: Path | None = None, benchmarks: Callable[[], Iterable[tuple[str, str]]] = tuple) -> Config:
    """``benchmarks`` returns (path, source) of the ``bench_*.py`` files of the measured revision.
    It is called only if the configuration lists no workloads."""
    explicit = path is not None
    path = path or root / CONFIG_NAME
    raw: dict[str, Any] = {}
    if path.is_file():
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
            raise ConfigError(f"{path}: {exc}") from exc
    elif explicit:
        raise ConfigError(f"{path}: no such file")
    unknown = sorted(set(raw) - {"settings", "workload"})
    if unknown:
        raise ConfigError(f"{path}: unknown table(s) {', '.join(unknown)}")
    if not isinstance(raw.get("settings", {}), dict) or not isinstance(raw.get("workload", []), list):
        raise ConfigError(f"{path}: use [settings] and [[workload]]")
    settings = _settings(raw.get("settings", {}))
    workloads = tuple(_workload(w, i) for i, w in enumerate(raw.get("workload", []))) or discover(benchmarks())
    names = [w.name for w in workloads]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ConfigError(f"{path}: duplicate workload name(s) {', '.join(duplicates)}")
    if not workloads:
        raise ConfigError(
            "no workloads: add functions named bench_* to a file named bench_*.py, "
            f"or list them in {CONFIG_NAME} (run 'perfculprit init' for a template)"
        )
    return Config(settings, workloads, str(path.name) if raw else "discovery")
