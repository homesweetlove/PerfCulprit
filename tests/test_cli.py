from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from conftest import Project

from perfculprit import cli
from perfculprit.gitrepo import WORKTREE, Repo

CONFIG = "[settings]\nlooks = [5]\nmin_batch_ms = 5\nverify_rounds = 5\ntime_threshold = 0.5\n"


def test_default_revisions(project: Project) -> None:
    first = project.commit(files={"a": "1"})
    project.commit(files={"a": "2"})
    repo = Repo(project.root)
    assert cli._revisions(repo, None, None, False) == ("HEAD^1", "HEAD", None)
    project.write({"a": "3"})
    assert cli._revisions(repo, None, None, False) == ("HEAD", WORKTREE, None)
    assert cli._revisions(repo, first, "HEAD", False) == (first, "HEAD", None)


def test_diverged_branches_compare_from_the_merge_base(project: Project) -> None:
    fork = project.commit(files={"a": "1"})
    project.git("checkout", "-q", "-b", "topic")
    project.commit(files={"b": "1"})
    project.git("checkout", "-q", "main")
    project.commit(files={"a": "2"})
    repo = Repo(project.root)
    base, _, notice = cli._revisions(repo, "main", "topic", False)
    assert base == fork and notice and "merge base" in notice
    assert cli._revisions(repo, "main", "topic", True) == ("main", "topic", None)
    # going back in time is a legitimate question and must not collapse to an empty diff
    assert cli._revisions(repo, "main", "main~1", False) == ("main", "main~1", None)


def test_usage_errors(project: Project, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    project.commit()
    project.commit()
    root = str(project.root)
    assert cli.main(["compare", "--repo", str(tmp_path / "missing")]) == cli.EXIT_USAGE
    assert cli.main(["compare", "--repo", root]) == cli.EXIT_USAGE
    assert "no workloads" in capsys.readouterr().err
    project.commit(files={"bench_a.py": "def bench_a(): pass\n"})
    assert cli.main(["compare", "--repo", root, "--base", "nope"]) == cli.EXIT_USAGE
    assert cli.main(["compare", "--repo", root, "--only", "zzz"]) == cli.EXIT_USAGE
    assert "available: bench_a.py::bench_a" in capsys.readouterr().err


@pytest.mark.slow
def test_exit_codes_and_files(project: Project, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    project.commit(
        files={"m.py": "N = 1000\n", "bench_a.py": "from m import N\ndef bench_a(): sum(range(N))\n", "perfculprit.toml": CONFIG}
    )
    project.commit(files={"m.py": "N = 9000\n"})
    files = [tmp_path / "out" / f"r.{ext}" for ext in ("json", "md", "html")]
    options = ["--json", str(files[0]), "--markdown", str(files[1]), "--html", str(files[2]), "--lang", "en"]
    root = ["compare", "--repo", str(project.root), "--quiet"]
    assert cli.main([*root, *options]) == cli.EXIT_REGRESSION
    assert "`m.py::<module>`" in files[1].read_text() == capsys.readouterr().out
    report = json.loads(files[0].read_text())
    assert report["schema"] == 1 and report["verdict"] == "regression" and files[2].read_text().startswith("<!DOCTYPE html>")
    assert cli.main([*root, "--fail-on", "none", "--no-causes"]) == cli.EXIT_OK
    project.commit(files={"m.py": "N = 1 / 0\n"})
    assert cli.main([*root, "--fail-on", "none"]) == cli.EXIT_MEASUREMENT


@pytest.mark.slow
def test_init_creates_something_that_runs(project: Project, capsys: pytest.CaptureFixture[str]) -> None:
    project.commit()
    project.commit()
    root = str(project.root)
    assert cli.main(["init", "--repo", root]) == 0
    assert cli.main(["init", "--repo", root]) == 0
    assert "kept    perfculprit.toml" in capsys.readouterr().out
    assert cli.main(["compare", "--repo", root]) == cli.EXIT_USAGE
    assert "uncommitted benchmarks exist" in capsys.readouterr().err
    assert cli.main(["compare", "--repo", root, "--quiet", "--base", "HEAD~1", "--head", WORKTREE]) == 0


def test_comment_outside_a_pull_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    assert cli.main(["comment", str(tmp_path / "none.json")]) == 0
    assert "not a pull request" in capsys.readouterr().out


def test_untrusted_text_cannot_command_the_ci_log(capsys: pytest.CaptureFixture[str]) -> None:
    cli._log("x\n::error title=forged::hello\r::add-mask::a\u2028  ##[error]b\x1b[31m", "perfculprit: ")
    err = capsys.readouterr().err
    assert all(line.startswith("perfculprit: ") for line in err.splitlines()) and "##[" not in err and "\x1b" not in err
    assert not re.search(r"(?m)^\s*::", cli._inert("a\n::add-mask::a\n   ::stop-commands::b\n"))


def test_internal_errors_are_not_regressions(
    project: Project, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    project.commit(files={"bench_a.py": "def bench_a(): pass\n"})
    project.commit()

    def explode(*args: object, **kwargs: object) -> None:
        raise RuntimeError("::error::surprise")

    monkeypatch.setattr(cli, "hunt", explode)
    assert cli.main(["compare", "--repo", str(project.root)]) == cli.EXIT_MEASUREMENT
    assert "perfculprit: RuntimeError" in capsys.readouterr().err


@pytest.mark.slow
def test_file_names_need_not_be_utf8(project: Project, tmp_path: Path, capfdbinary: pytest.CaptureFixture[bytes]) -> None:
    name = os.fsdecode("한글".encode("cp949")) + ".txt"
    bench = "import glob\nN = len(open(glob.glob('*.txt')[0]).read())\ndef bench_a(): sum(range(N * 1000))\n"
    project.commit(files={name: "a" * 5, "bench_a.py": bench, "perfculprit.toml": CONFIG})
    project.commit(files={name: "a" * 50})
    out = tmp_path / "r.json"
    assert cli.main(["compare", "--repo", str(project.root), "--json", str(out), "--html", str(tmp_path / "r.html")]) == 1
    assert json.loads(out.read_text())["workloads"][0]["causes"]["time"]["status"] == "confirmed"


@pytest.mark.slow
def test_termination_stops_the_benchmark_and_cleans_up(project: Project, tmp_path: Path) -> None:
    marker = tmp_path / "pid"
    bench = f"import os, time\ndef bench_a():\n    open({str(marker)!r}, 'w').write(str(os.getpid()))\n    time.sleep(60)\n"
    project.commit(files={"bench_a.py": bench})
    project.commit()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = os.environ | {"TMPDIR": str(scratch), "PYTHONPATH": str(Path(cli.__file__).parents[1])}
    tool = subprocess.Popen([sys.executable, "-m", "perfculprit", "compare", "--repo", str(project.root), "--quiet"], env=env)
    deadline = time.monotonic() + 20
    while not (marker.exists() and marker.read_text()) and time.monotonic() < deadline:
        time.sleep(0.05)
    tool.terminate()
    assert tool.wait(10) == 143 and list(scratch.iterdir()) == []
    stat = Path(f"/proc/{marker.read_text()}/stat")
    assert not stat.exists() or stat.read_text().split()[2] == "Z"
