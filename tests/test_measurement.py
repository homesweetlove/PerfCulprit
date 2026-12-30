"""Real processes, small budgets.  These check behaviour, not precision."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from conftest import Project

from perfculprit.compare import contaminated, penalised_threshold, plan_memory
from perfculprit.config import Settings, Workload, load
from perfculprit.errors import WorkloadError
from perfculprit.gitrepo import WORKTREE, Repo
from perfculprit.html_report import render_html
from perfculprit.hunt import hunt
from perfculprit.report import render_markdown
from perfculprit.runner import Runner, Sample

pytestmark = pytest.mark.slow
FAST = "[settings]\nlooks = [8, 16]\nmin_batch_ms = 8\nverify_rounds = 6\ntime_threshold = 0.25\n"


def run(project: Project, base: str, head: str) -> dict[str, Any]:
    repo = Repo(project.root)
    return hunt(repo, load(repo.root, benchmarks=lambda: repo.sources(head, "bench_*.py")), base, head)


def causes(report: dict[str, Any], metric: str, index: int = 0) -> list[str]:
    workload = report["workloads"][index]
    assert metric in workload.get("causes", {}), {k: workload.get(k) for k in ("verdict", "error", "time", "rss")}
    cause = workload["causes"][metric]
    assert cause["status"] == "confirmed", cause
    return [u["label"] for c in cause["changes"] for u in c["units"]]


CORE = '''\
"""Core."""
CHUNK = 500


def unique(items):
    seen = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def chunks(items):
    for start in range(0, len(items), CHUNK):
        yield sum(items[start : start + CHUNK])


def label(n):
    return "n=%d" % n


def run(items):
    label(3)
    return len(unique(items)), sum(chunks(items))
'''
BENCH = "from app.core import run\nDATA = list(range(1500)) * 2\n\n\ndef bench_run():\n    return run(DATA)\n"
FILES: dict[str, str | None] = {
    "app/__init__.py": "",
    "app/core.py": CORE,
    "benchmarks/bench_run.py": BENCH,
    "perfculprit.toml": FAST,
}
QUADRATIC = (
    CORE.replace("    seen = set()\n", "").replace("not in seen", "not in out").replace("            seen.add(item)\n", "")
)
DECOY = ('return "n=%d" % n', 'return f"n={n}"')


def test_time_regression_with_decoys(project: Project) -> None:
    base = project.commit(files=FILES)
    project.commit("tidy", {"app/core.py": CORE.replace(*DECOY)})
    slow = project.commit("simplify", {"app/core.py": QUADRATIC.replace(*DECOY)})
    report = run(project, base, slow)
    (w,) = report["workloads"]
    assert w["verdict"] == "regression" and w["time"]["kind"] == "compute"
    assert causes(report, "time") == ["app/core.py::unique"]
    unit = w["causes"]["time"]["changes"][0]["units"][0]
    assert unit["commits"] == [slow]
    assert "list_membership_in_loop" in [h["pattern"] for h in unit["hints"]]
    assert max(r["count"] or 0 for r in unit["diff"]) == 3000


def test_constant_that_slows_an_unchanged_function(project: Project) -> None:
    base = project.commit(files=FILES)
    head = project.commit(files={"app/core.py": CORE.replace("CHUNK = 500", "CHUNK = 1").replace(*DECOY)})
    assert causes(run(project, base, head), "time") == ["app/core.py::<module>"]


def test_new_helper_called_by_changed_function(project: Project) -> None:
    helper = "def dedupe(items):\n    out = []\n    for i in items:\n        if i not in out:\n            out.append(i)\n    return out\n\n\n"
    text = CORE.replace("def run(items)", helper + "def run(items)").replace("len(unique(items))", "len(dedupe(items))")
    base = project.commit(files=FILES)
    report = run(project, base, project.commit(files={"app/core.py": text}))
    assert causes(report, "time") == ["app/core.py::run"]
    cause = report["workloads"][0]["causes"]["time"]
    assert cause["hotspots"][0]["function"] == "dedupe"


def test_identical_code_is_no_change(project: Project) -> None:
    base = project.commit(files=FILES)
    report = run(project, base, project.commit("docs", {"README.md": "hello\n"}))
    assert report["verdict"] in ("no_change", "inconclusive") and not report["workloads"][0]["regressed"]


def test_peak_memory_and_leak(project: Project) -> None:
    code = (
        "CACHE = {}\n\n\ndef squares(n):\n    return sum(i * i for i in range(n))\n\n\ndef remember(n):\n    return n\n\n\n"
        "def run():\n    return squares(2500) + len(str(remember(1)))\n"
    )
    bench = "from app.m import run\n\n\ndef bench_m():\n    return run()\n"
    base = project.commit(files={"app/__init__.py": "", "app/m.py": code, "bench_m.py": bench, "perfculprit.toml": FAST})
    text = code.replace("sum(i * i for i in range(n))", "sum([i * i for i in range(n)])").replace(
        "    return n\n", "    CACHE[len(CACHE)] = bytes(9000)\n    return n\n"
    )
    report = run(project, base, project.commit(files={"app/m.py": text}))
    assert causes(report, "memory") == ["app/m.py::squares"]
    assert causes(report, "leak") == ["app/m.py::remember"]
    hints = report["workloads"][0]["causes"]["leak"]["changes"][0]["units"][0]["hints"]
    assert [h["pattern"] for h in hints] == ["global_accumulation"]
    assert 9000 <= report["workloads"][0]["memory"]["head_leak_per_call"] < 10000


def test_bounded_cache_is_not_a_leak(project: Project) -> None:
    code = "import functools\n\n\n{}def f(n):\n    return bytes(5000 + n)\n\n\nN = iter(range(10**9))\n\n\ndef run():\n    return len(f(next(N)))\n"
    bench = "from m import run\n\n\ndef bench_m():\n    return run()\n"
    base = project.commit(files={"m.py": code.format(""), "bench_m.py": bench, "perfculprit.toml": FAST})
    head = project.commit(files={"m.py": code.format("@functools.lru_cache(maxsize=400)\n")})
    assert run(project, base, head)["workloads"][0]["memory"]["leak_verdict"] == "no_change"


def test_costs_of_separate_causes_add_up(project: Project) -> None:
    code = (
        "def a():\n    return sum(range({}))\n\n\ndef b():\n    return sum(range({}))\n\n\n"
        "def run():\n    return a() + b() + sum(range(20000))\n"
    )
    bench = "from m import run\n\n\ndef bench_m():\n    return run()\n"
    base = project.commit(files={"m.py": code.format(10, 10), "bench_m.py": bench, "perfculprit.toml": FAST})
    cause = run(project, base, project.commit(files={"m.py": code.format(80000, 60000)}))["workloads"][0]["causes"]["time"]
    assert [(c["units"][0]["label"], c["status"]) for c in cause["changes"]] == [("m.py::a", "confirmed"), ("m.py::b", "partial")]
    assert cause["changes"][0]["recovery"] == pytest.approx(0.57, abs=0.1) and cause["explained"] == pytest.approx(1, abs=0.15)


def test_failed_memory_measurement_keeps_the_time_result(project: Project) -> None:
    bench = "import tracemalloc\n\n\ndef bench_m():\n    assert not tracemalloc.is_tracing()\n    return sum(range(20000))\n"
    base = project.commit(files={"bench_m.py": bench, "perfculprit.toml": FAST})
    report = run(project, base, project.commit(files={"README.md": "docs"}))
    (workload,) = report["workloads"]
    assert workload["time"]["ratio"] == pytest.approx(1, abs=0.2) and workload["memory"] is None
    assert "AssertionError" in workload["memory_error"] and workload["verdict"] == "inconclusive"
    for lang in ("ko", "en"):
        assert "AssertionError" in render_markdown(report, lang) and "AssertionError" in render_html(report, lang)


def test_waiting_is_reported_as_blocking(project: Project) -> None:
    code = "import time\n\n\ndef poll():\n    time.sleep(0.001)\n\n\ndef run():\n    poll()\n    return sum(range(2000))\n"
    bench = "from m import run\n\n\nasync def bench_m():\n    return run()\n"
    base = project.commit(files={"m.py": code, "bench_m.py": bench, "perfculprit.toml": FAST})
    report = run(project, base, project.commit(files={"m.py": code.replace("0.001", "0.004")}))
    assert report["workloads"][0]["time"]["kind"] == "blocking" and causes(report, "time") == ["m.py::poll"]


@pytest.mark.skipif(not shutil.which("gcc"), reason="needs a C compiler")
def test_compiled_language_through_commands(project: Project) -> None:
    # The recurrence keeps the compiler from removing the loop.  A volatile counter would too, but its
    # speed depends on where the stack lands and varies twofold between identical processes.
    code = (
        "#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n\nlong helper(long n)\n{\n    return n + 1;\n}\n\n"
        "long work(long n)\n{\n    unsigned long s = 0;\n    for (long i = 0; i < n; i++)\n        s = s * 31 + i;\n    return s;\n}\n\n"
        'int main(void)\n{\n    printf("%ld\\n", helper(work(20000000)));\n    return 0;\n}\n'
    )
    config = FAST + 'setup = ["gcc", "-O1", "-o", "app", "a.c"]\n[[workload]]\nname = "app"\ncommand = ["./app"]\n'
    base = project.commit(files={"a.c": code, "perfculprit.toml": config, ".gitignore": "app\n"})
    slow = code.replace("return n + 1", "return 1 + n").replace("i < n;", "i < 2 * n;").replace("s * 31 + i;", "s * 31 + i / 2;")
    report = run(project, base, project.commit(files={"a.c": slow}))
    assert causes(report, "time") == ["a.c::long work(long n)"]


def test_command_memory(project: Project) -> None:
    config = FAST + '[[workload]]\nname = "script"\ncommand = ["{python}", "job.py"]\n'
    base = project.commit(files={"job.py": "x = bytearray(1_000_000)\n", "perfculprit.toml": config})
    report = run(project, base, project.commit(files={"job.py": "x = bytearray(60_000_000)\n"}))
    (w,) = report["workloads"]
    assert "rss" in w["regressed"] and 50e6 < w["rss"]["head_bytes"] - w["rss"]["base_bytes"] < 70e6
    assert causes(report, "rss") == ["job.py::<module>"]


def test_uncommitted_changes(project: Project) -> None:
    project.commit(files=FILES)
    project.write({"app/core.py": QUADRATIC})
    report = run(project, "HEAD", WORKTREE)
    assert causes(report, "time") == ["app/core.py::unique"]
    assert report["workloads"][0]["causes"]["time"]["changes"][0]["units"][0]["commits"] == [WORKTREE]


def test_benchmark_added_together_with_the_change(project: Project) -> None:
    base = project.commit(files={k: v for k, v in FILES.items() if not k.startswith("bench")})
    head = project.commit(files={"benchmarks/bench_run.py": BENCH, "app/core.py": QUADRATIC})
    assert causes(run(project, base, head), "time") == ["app/core.py::unique"]


@pytest.mark.parametrize(("broken", "side"), [("head", "head"), ("both", "both")])
def test_failures_name_the_side(project: Project, broken: str, side: str) -> None:
    bad = CORE.replace('"""Core."""', "raise RuntimeError('boom')")
    base = project.commit(files=FILES | ({"app/core.py": bad} if broken == "both" else {}))
    report = run(project, base, project.commit(files={"app/core.py": bad + "\n# x\n"}))
    (w,) = report["workloads"]
    assert (w["verdict"], w["failed_side"]) == ("error", side) and "boom" in w["error"]


def runner(root: Path, **options: Any) -> Runner:
    return Runner(Settings(**options), root)


def test_importing_the_checkout_instead_of_the_snapshot_is_an_error(tmp_path: Path) -> None:
    """What an unusual editable install does: both sides would silently run the same code."""
    checkout, snapshot = tmp_path / "checkout", tmp_path / "snapshot"
    for d in (checkout, snapshot):
        d.mkdir()
    (checkout / "lib.py").write_text("x = 1\n")
    (snapshot / "b.py").write_text(f"import sys\nsys.path.insert(0, {str(checkout)!r})\nimport lib\ndef bench_b(): pass\n")
    with pytest.raises(WorkloadError, match="installed copy of project code"):
        runner(checkout).worker("calibrate", Workload("w", "b.py", "bench_b"), snapshot)


def test_project_modules_named_like_ours_are_not_shadowed(tmp_path: Path) -> None:
    (tmp_path / "config.py").write_text("VALUE = 42\n")
    (tmp_path / "b.py").write_text("import config\ndef bench_b(): assert config.VALUE == 42\n")
    runner(tmp_path / "x").worker("calibrate", Workload("w", "b.py", "bench_b"), tmp_path)


def test_installed_copy_of_a_changed_module_is_an_error(tmp_path: Path) -> None:
    """The project is also installed, and its import root is missing from pythonpath."""
    snapshot, installed = tmp_path / "snapshot", tmp_path / "env"
    for folder in (snapshot / "python" / "pkg", installed / "pkg"):
        folder.mkdir(parents=True)
        (folder / "__init__.py").write_text("")
        (folder / "core.py").write_text("x = 1\n")
    (snapshot / "b.py").write_text(f"import sys\nsys.path.append({str(installed)!r})\nimport pkg.core\ndef bench_b(): pass\n")
    workload, r = Workload("w", "b.py", "bench_b"), runner(tmp_path / "repo", min_batch_ms=1)
    r.worker("calibrate", workload, snapshot)  # nothing in pkg changed, so the copy does not matter
    r.changed = ["python/pkg/core.py", "other/core.py"]
    with pytest.raises(WorkloadError, match="python/pkg/core.py. Add the package directory"):
        r.worker("calibrate", workload, snapshot)
    Runner(Settings(pythonpath=("python",)), tmp_path / "repo").worker("calibrate", workload, snapshot)


def test_commands_run_the_snapshot_not_the_installed_copy(project: Project, tmp_path: Path) -> None:
    base = project.commit(files={"src/tool/__init__.py": "", "src/tool/__main__.py": "print('one')\n"})
    head = project.commit(files={"src/tool/__main__.py": "import time\ntime.sleep(0.2)\n"})
    config = f"{FAST}\n[[workload]]\nname = 'cli'\ncommand = ['{{python}}', '-m', 'tool']\n"
    project.write({"perfculprit.toml": config})
    report = run(project, base, head)
    assert report["verdict"] == "regression" and causes(report, "time") == ["src/tool/__main__.py::<module>"]


def test_import_changes_are_found_as_causes(project: Project) -> None:
    quick = "def parse(n):\n    return sum(range(n))\n"
    slow = "def parse(n):\n    return sum(sum(range(i % 9)) for i in range(n))\n"
    files: dict[str, str | None] = {
        "app/__init__.py": "", "app/a.py": quick, "app/b.py": slow, "perfculprit.toml": FAST,
        "app/m.py": "from app.a import parse\n\n\ndef run():\n    return parse(9000)\n",
        "bench_m.py": "from app.m import run\n\n\ndef bench_m():\n    return run()\n",
    }  # fmt: skip
    base = project.commit(files=files)
    head = project.commit(files={"app/m.py": str(files["app/m.py"]).replace("app.a", "app.b")})
    assert causes(run(project, base, head), "time") == ["app/m.py::<module>"]


def test_removed_cache_with_its_import(project: Project) -> None:
    code = "import math\nfrom functools import lru_cache\n\nX = 3\n\n\n@lru_cache\ndef f(n):\n    return sum(range(n))\n\n\ndef run():\n    return f(9000) + X\n"
    bench = "from m import run\n\n\ndef bench_m():\n    return run()\n"
    base = project.commit(files={"m.py": code, "bench_m.py": bench, "perfculprit.toml": FAST})
    head = project.commit(files={"m.py": code.replace("from functools import lru_cache\n", "").replace("@lru_cache\n", "")})
    report = run(project, base, head)
    assert sorted(causes(report, "time")) == ["m.py::<module>", "m.py::f"]
    assert report["workloads"][0]["causes"]["time"]["inseparable"] == []


def test_benchmark_of_new_code_is_not_a_failure(project: Project) -> None:
    base = project.commit(files={k: v for k, v in FILES.items() if k != "app/core.py"})
    report = run(project, base, project.commit(files={"app/core.py": CORE}))
    assert report["verdict"] == "not_comparable" and report["workloads"][0]["failed_side"] == "base"
    for lang in ("ko", "en"):
        assert "ModuleNotFoundError" in render_markdown(report, lang) and "ModuleNotFoundError" in render_html(report, lang)


def test_expensive_setup_limits_the_repetitions(tmp_path: Path) -> None:
    (tmp_path / "b.py").write_text("import time\ndef setup_b(): time.sleep(0.01)\ndef bench_b(_): pass\n")
    r, workload = runner(tmp_path, min_batch_ms=10), Workload("w", "b.py", "bench_b")
    began = time.monotonic()
    plan = r.worker("calibrate", workload, tmp_path)
    r.sample(workload, tmp_path, seed=0, loops=plan["loops"])
    assert plan["loops"] <= 10 and time.monotonic() - began < 3


def test_measured_code_gets_no_secrets(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GH_TOKEN", "secret-value")
    monkeypatch.setenv("ALLOWED", "yes")
    code, output = runner(tmp_path, env=("ALLOWED",)).spawn(
        [sys.executable, "-c", "import os; print(dict(os.environ))"], tmp_path
    )
    assert code == 0 and "secret-value" not in output and "'ALLOWED': 'yes'" in output


def test_timeout_kills_children(tmp_path: Path) -> None:
    script = "import subprocess,sys,time\np=subprocess.Popen(['sleep','60'])\nopen('pid','w').write(str(p.pid))\ntime.sleep(60)"
    started = time.monotonic()
    with pytest.raises(WorkloadError, match="timed out"):
        runner(tmp_path, timeout_seconds=1.0).spawn([sys.executable, "-c", script], tmp_path)
    assert time.monotonic() - started < 10
    pid = int((tmp_path / "pid").read_text())
    time.sleep(0.2)
    state = Path(f"/proc/{pid}/stat")
    assert not state.exists() or state.read_text().rsplit(")", 1)[1].split()[0] == "Z"


def test_a_big_parent_does_not_inflate_command_memory(tmp_path: Path) -> None:
    """ru_maxrss of a child starts at the parent's size; the launcher keeps that out."""
    ballast = bytearray(200_000_000)
    ballast[::4096] = b"x" * len(ballast[::4096])
    sample = runner(tmp_path).sample(Workload("w", command=("true",)), tmp_path, seed=0, loops=1)
    assert sample.rss_bytes is not None and sample.rss_bytes < 40e6
    assert sample.rss_floor > 0 and sample.wait_share is not None


@pytest.mark.parametrize(("command", "message"), [(("false",), "exit code 1"), (("no-such-program",), "cannot start")])
def test_failing_commands(tmp_path: Path, command: tuple[str, ...], message: str) -> None:
    with pytest.raises(WorkloadError, match=message):
        runner(tmp_path).sample(Workload("w", command=command), tmp_path, seed=0, loops=1)


def test_workload_that_exits_or_prints(tmp_path: Path) -> None:
    (tmp_path / "b.py").write_text("import sys\ndef bench_a(): sys.exit(3)\ndef bench_b(): print('x' * 1000)\n")
    with pytest.raises(WorkloadError, match="SystemExit"):
        runner(tmp_path).worker("calibrate", Workload("w", "b.py", "bench_a"), tmp_path)
    assert runner(tmp_path, min_batch_ms=1).worker("calibrate", Workload("w", "b.py", "bench_b"), tmp_path)["loops"] >= 1


def test_setup_gives_fresh_input_to_every_call(tmp_path: Path) -> None:
    (tmp_path / "b.py").write_text(
        "def setup_x(): return [3, 1, 2]\ndef bench_x(data):\n    assert data == [3, 1, 2]\n    data.sort()\n"
    )
    r, w = runner(tmp_path, min_batch_ms=1), Workload("w", "b.py", "bench_x")
    assert r.worker("calibrate", w, tmp_path)["loops"] > 1
    r.sample(w, tmp_path, seed=0, loops=50)
    r.worker("memory", w, tmp_path, peak_calls=3, leak_chunk=1, leak_steps=12)
    r.worker("profile", w, tmp_path, calls=5)
    r.worker("leaks", w, tmp_path, leak_chunk=1, leak_steps=12)


def test_line_memory_charges_the_allocating_line(tmp_path: Path) -> None:
    (tmp_path / "b.py").write_text(
        "def inner():\n    return 1\n\n\ndef bench_x():\n    a = bytes(10)\n    inner(); b = bytes(500_000)\n    c = inner()\n    return a, b, c\n"
    )
    data = runner(tmp_path).worker("lines", Workload("w", "b.py", "bench_x"), tmp_path, files=["b.py"], memory=True)
    most = max(data["memory"], key=lambda row: row[2])
    assert most[1] == 7 and most[2] == pytest.approx(500_000, rel=0.01)  # the tracer allocates a little too
    assert dict((n, c) for _, n, c in data["counts"])[2] == 2


def test_contention_rule_ignores_the_measured_time() -> None:
    calm, busy = Sample(1e9, 1, 0.0, None), Sample(1, 1, 0.2, None)
    assert not contaminated({"a": calm}, 0.05) and contaminated({"a": calm, "b": busy}, 0.05)
    assert not contaminated({"a": Sample(1, 1, None, None)}, 0.05)  # no scheduler statistics


def test_slow_traced_calls_get_a_smaller_memory_plan() -> None:
    assert plan_memory(1e6).leak_chunk == 25
    assert plan_memory(50e6).leak_chunk == 3
    slow = plan_memory(3e9)
    assert slow.leak_chunk == 0 and slow.runs * slow.peak_calls == 2


def test_drift_between_identical_copies_raises_the_bar() -> None:
    assert penalised_threshold(0.10, 0.0) == pytest.approx(0.10)
    assert penalised_threshold(0.10, 0.04) == pytest.approx(0.10)
    assert penalised_threshold(0.10, -0.20) > 0.25


def test_worker_runs_without_the_package_installed(tmp_path: Path) -> None:
    """The measured interpreter may be a project venv that knows nothing about perfculprit."""
    (tmp_path / "b.py").write_text("def bench_x(): pass\n")
    worker = Path(sys.modules["perfculprit"].__file__ or "").with_name("worker.py")
    request = {
        "mode": "measure", "root": str(tmp_path), "repo": "/nonexistent", "file": "b.py", "function": "bench_x",
        "pythonpath": ["."], "changed": [], "result": str(tmp_path / "r.json"), "loops": 5, "batches": 1, "warmup": True,
    }  # fmt: skip
    env = {"PATH": os.environ["PATH"]}
    subprocess.run([sys.executable, str(worker)], input=json.dumps(request), text=True, check=True, env=env, cwd=tmp_path)
    assert json.loads((tmp_path / "r.json").read_text())["wall_ns"] > 0
