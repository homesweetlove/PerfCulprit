"""Starts measurement processes with a clean environment, a deadline and bounded output."""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from perfculprit.config import Settings, Workload
from perfculprit.errors import WorkloadError
from perfculprit.redaction import mask

HERE = Path(__file__).resolve().parent
# Tokens and keys in the caller's environment are not handed to measured code.
SAFE_ENV = {
    "PATH", "HOME", "LANG", "LC_ALL", "TZ", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "WINDIR", "PATHEXT",
    "VIRTUAL_ENV", "LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "CARGO_HOME", "RUSTUP_HOME", "GOPATH", "GOCACHE",
    "JAVA_HOME", "NODE_PATH",
}  # fmt: skip


@dataclass(frozen=True)
class Sample:
    wall_ns: float
    cpu_ns: float
    wait_share: float | None
    rss_bytes: float | None
    rss_floor: float = 0.0


def _tail(stream: Any, limit: int = 2000) -> str:
    size = stream.seek(0, os.SEEK_END)
    stream.seek(max(0, size - limit))
    return mask(stream.read().decode("utf-8", "replace").strip())


class Runner:
    def __init__(self, settings: Settings, repo_root: Path) -> None:
        self.settings = settings
        self.repo_root = repo_root
        self.python = settings.python or sys.executable
        self.changed: list[str] = []  # Python files that differ between the two revisions

    def _env(self, seed: int, extra: dict[str, str]) -> dict[str, str]:
        allowed = SAFE_ENV | set(self.settings.env)
        env = {k: v for k, v in os.environ.items() if k in allowed}
        # The same seed for every arm of a round: hash order then cancels inside the pair but still
        # varies between rounds, so no single lucky order decides.
        env["PYTHONHASHSEED"] = str(seed)
        return env | extra

    def spawn(
        self, command: Sequence[str], cwd: Path, *, seed: int = 0, stdin: str = "", env: dict[str, str] | None = None
    ) -> tuple[int, str]:
        """Run to completion and return (exit code, output tail).  The whole process group is
        killed on timeout, so a benchmark cannot leave children running."""
        with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as given:
            given.write(stdin.encode())
            given.seek(0)
            try:
                proc = subprocess.Popen(
                    list(command), cwd=cwd, env=self._env(seed, env or {}), stdin=given, stdout=output,
                    stderr=subprocess.STDOUT, start_new_session=True,
                )  # fmt: skip
            except OSError as exc:
                raise WorkloadError(f"cannot start {command[0]!r}: {exc.strerror}") from exc
            try:
                code = proc.wait(self.settings.timeout_seconds)
            except subprocess.TimeoutExpired:
                raise WorkloadError(f"timed out after {self.settings.timeout_seconds:g} s") from None
            finally:
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
            return code, _tail(output)

    def setup(self, root: Path) -> None:
        if self.settings.setup:
            code, output = self.spawn(self.settings.setup, root)
            if code:
                raise WorkloadError(f"setup command failed with exit code {code}\n{output}")

    def worker(self, mode: str, workload: Workload, root: Path, *, seed: int = 0, **options: Any) -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="perfculprit-") as tmp:
            result = Path(tmp) / "result.json"
            request = {
                "mode": mode, "root": str(root), "repo": str(self.repo_root), "file": workload.file,
                "function": workload.function, "pythonpath": self.settings.pythonpath, "result": str(result),
                "min_batch_ms": self.settings.min_batch_ms, "changed": self.changed, **options,
            }  # fmt: skip
            code, output = self.spawn([self.python, str(HERE / "worker.py")], root, seed=seed, stdin=json.dumps(request))
            if not result.is_file():
                raise WorkloadError(f"measurement process ended with exit code {code}\n{output}")
            data: dict[str, Any] = json.loads(result.read_text(encoding="utf-8"))
        if "error" in data:
            raise WorkloadError(mask(data["error"]) + "\n" + mask(data["traceback"]))
        if data["foreign_modules"]:
            raise WorkloadError(
                "the workload imported an installed copy of project code instead of the measured snapshot: "
                + ", ".join(data["foreign_modules"][:5])
                + ". Add the package directory to 'pythonpath' in perfculprit.toml."
            )
        return data

    def sample(self, workload: Workload, root: Path, *, seed: int, loops: int, quick: bool = False) -> Sample:
        """``quick`` is for calls that take long enough on their own: one batch and no warm-up."""
        if workload.is_python:
            options = {"batches": 1, "warmup": False} if quick else {"batches": 3, "warmup": True}
            data = self.worker("measure", workload, root, seed=seed, loops=loops, **options)
            return Sample(data["wall_ns"], data["cpu_ns"], data["wait_share"], data["rss_bytes"])
        assert workload.command is not None
        with tempfile.TemporaryDirectory(prefix="perfculprit-") as tmp:
            result = Path(tmp) / "result.json"
            command = [self.python if c == "{python}" else c for c in workload.command]
            launcher = [sys.executable, "-I", "-S", str(HERE / "launcher.py"), str(result), *command]
            # an installed copy of the project must not win over the snapshot
            paths = [str(root / p) for p in self.settings.pythonpath if (root / p).is_dir()]
            inherited = [os.environ["PYTHONPATH"]] if "PYTHONPATH" in self.settings.env and "PYTHONPATH" in os.environ else []
            _, output = self.spawn(launcher, root, seed=seed, env={"PYTHONPATH": os.pathsep.join(paths + inherited)})
            if not result.is_file():
                raise WorkloadError(f"command produced no measurement\n{output}")
            data = json.loads(result.read_text(encoding="utf-8"))
        if "error" in data:
            raise WorkloadError(data["error"])
        if data["exit_code"] != 0:
            raise WorkloadError(f"command failed with exit code {data['exit_code']}\n{output}")
        return Sample(data["wall_ns"], data["cpu_ns"], data["wait_share"], data["rss_bytes"], data["rss_floor"])
