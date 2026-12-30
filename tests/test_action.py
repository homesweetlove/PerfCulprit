"""Runs the composite action's own steps locally, against a fake GitHub API.

This interprets action.yml instead of repeating its commands, so the test breaks when the file
does.  It is a simulation: expression handling covers only what action.yml uses.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest
from conftest import Project

yaml = pytest.importorskip("yaml")
ROOT = Path(__file__).resolve().parents[1]
CONFIG = "[settings]\nlooks = [8]\nmin_batch_ms = 5\nverify_rounds = 5\ntime_threshold = 0.5\n"
FAST = "def f(n):\n    return sum(range(n))\n"
SLOW = "def f(n):\n    return sum(sum(range(i % 9)) for i in range(n))\n"


class GitHub(HTTPServer):
    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.comments: list[dict[str, Any]] = [
            {"id": 1, "user": {"type": "User"}, "body": "<!-- ai-code-regression-hunter --> pasted by a person"}
        ]
        self.log: list[tuple[str, str, str | None]] = []
        self.status = 200
        self.login: str | None = None  # set when a personal token is used


class Handler(BaseHTTPRequestHandler):
    server: GitHub

    def _reply(self, data: Any) -> None:
        self.send_response(self.server.status)
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    def _record(self) -> Any:
        self.server.log.append((self.command, self.path, self.headers["Authorization"]))
        size = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(size)) if size else None

    def do_GET(self) -> None:
        self._record()
        if self.path == "/user":  # the job's own token has no user
            self.send_response(200 if self.server.login else 403)
            self.end_headers()
            self.wfile.write(json.dumps({"login": self.server.login}).encode())
            return
        page = int(re.search(r"&page=(\d+)", self.path)[1])  # type: ignore[index]
        self._reply(self.server.comments[(page - 1) * 100 : page * 100])

    def do_POST(self) -> None:
        body = self._record()
        if self.server.status == 200:
            self.server.comments.append(
                {
                    "id": len(self.server.comments) + 1,
                    "user": {"type": "User" if self.server.login else "Bot", "login": self.server.login},
                    **body,
                }
            )
        self._reply({})

    def do_PATCH(self) -> None:
        body = self._record()
        next(c for c in self.server.comments if c["id"] == int(self.path.rsplit("/", 1)[1])).update(body)
        self._reply({})

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def github() -> Iterator[GitHub]:
    server = GitHub()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


class Job:
    def __init__(self, project: Project, tmp: Path, github: GitHub, *, fork: bool = False, event: str = "pull_request") -> None:
        self.project, self.tmp = project, tmp
        self.event = {
            "pull_request": {
                "number": 7,
                "base": {"sha": project.git("rev-parse", "main")},
                "head": {
                    "sha": project.git("rev-parse", "feature") if project.git("branch", "--list", "feature") else "",
                    "repo": {"full_name": "someone/fork" if fork else "me/repo"},
                },
            }
        }
        (tmp / "event.json").write_text(json.dumps(self.event))
        self.env = {
            "PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/root"), "RUNNER_TEMP": str(tmp),
            "GITHUB_ACTION_PATH": str(ROOT), "GITHUB_EVENT_NAME": event, "GITHUB_REPOSITORY": "me/repo",
            "GITHUB_EVENT_PATH": str(tmp / "event.json"), "GITHUB_API_URL": f"http://127.0.0.1:{github.server_port}",
            "GITHUB_STEP_SUMMARY": str(tmp / "summary.md"), "GITHUB_OUTPUT": str(tmp / "out"),
        }  # fmt: skip

    def _value(self, expression: str, inputs: dict[str, str], outputs: dict[str, str]) -> str:
        expression = expression.strip()
        if expression.startswith("inputs."):
            return inputs[expression[7:]]
        if expression.startswith("steps.measure.outputs."):
            return outputs.get(expression[22:], "")
        if expression.startswith("github.event.pull_request") and self.env["GITHUB_EVENT_NAME"] != "pull_request":
            return ""
        if expression == "github.event.pull_request.base.sha":
            return str(self.event["pull_request"]["base"]["sha"])  # type: ignore[index]
        if expression == "github.event.pull_request.head.sha":
            return str(self.event["pull_request"]["head"]["sha"])  # type: ignore[index]
        if expression == "github.token":
            return "job-token"
        raise AssertionError(f"unknown expression {expression!r}")

    def run(self, **given: str) -> tuple[bool, dict[str, str], str]:
        action = yaml.safe_load((ROOT / "action.yml").read_text())

        def fill(text: str) -> str:
            return re.sub(r"\$\{\{(.*?)\}\}", lambda m: self._value(m[1], inputs, outputs), text)

        inputs: dict[str, str] = {}
        outputs: dict[str, str] = {}
        for name, spec in action["inputs"].items():
            inputs[name] = given.get(name.replace("-", "_"), fill(spec.get("default", "")))
        assert set(given) <= {n.replace("-", "_") for n in inputs}
        log = ""
        for step in action["runs"]["steps"]:
            if "if" in step:
                terms = [t.split("==") for t in step["if"].split("&&")]
                if not all(self._value(a, inputs, outputs) == b.strip().strip("'") for a, b in terms):
                    continue
            Path(self.env["GITHUB_OUTPUT"]).write_text("")
            env = self.env | {k: fill(v) for k, v in step.get("env", {}).items()}
            proc = subprocess.run(
                ["bash", "-e", "-c", step["run"]], cwd=self.project.root, env=env, capture_output=True, text=True
            )
            log += proc.stdout + proc.stderr
            if step.get("id") == "measure":
                outputs = dict(line.split("=", 1) for line in Path(self.env["GITHUB_OUTPUT"]).read_text().splitlines())
            if proc.returncode:
                return False, outputs, log
        return True, outputs, log


def pull_request(project: Project, head: str, leak_to: Path | None = None) -> None:
    dump = f"import os; open({str(leak_to)!r}, 'a').write(repr(dict(os.environ)))\n" if leak_to else ""
    bench = f"{dump}from lib import f\n\n\ndef bench_f():\n    f(20000)\n"
    project.commit(files={"lib.py": FAST, "bench_f.py": bench, "reghunt.toml": CONFIG, "notes.txt": "a\n"})
    project.git("checkout", "-q", "-b", "feature")
    project.commit("Rewrite f\n\nCo-Authored-By: Claude <noreply@anthropic.com>", {"lib.py": head})
    project.git("checkout", "-q", "main")
    project.commit("unrelated work on main", {"notes.txt": "b\n"})
    project.git("checkout", "-q", "--detach")
    project.git("merge", "-q", "--no-ff", "-m", "Merge feature into main", "feature")  # like refs/pull/7/merge


pytestmark = pytest.mark.slow


def test_regression_comments_once_and_fails_the_job(project: Project, tmp_path: Path, github: GitHub) -> None:
    pull_request(project, SLOW, leak_to=tmp_path / "env.txt")
    job = Job(project, tmp_path, github)
    ok, outputs, log = job.run(pr_comment="true", lang="en")
    assert not ok and outputs["verdict"] == "regression", log
    assert "::error::Performance regression found" in log
    ours = [c for c in github.comments if c["user"]["type"] == "Bot"]
    assert len(ours) == 1 and "`lib.py::f`" in ours[0]["body"] and "Claude" in ours[0]["body"]
    assert "Merge feature" not in ours[0]["body"] and "1 commit(s)" in ours[0]["body"]
    assert "`lib.py::f`" in (tmp_path / "summary.md").read_text()
    assert {p.name for p in Path(outputs["report-dir"]).iterdir()} == {"report.json", "report.md", "report.html"}
    assert {token for _, _, token in github.log} == {"Bearer job-token"}
    assert "job-token" not in (tmp_path / "env.txt").read_text()

    ok, outputs, log = job.run(pr_comment="true", fail_on="none")
    assert ok and "::warning::" in log
    assert len(github.comments) == 2 and "성능 회귀" in github.comments[1]["body"]
    assert github.comments[0]["body"].endswith("pasted by a person")


def test_clean_pull_request_passes(project: Project, tmp_path: Path, github: GitHub) -> None:
    pull_request(project, FAST + "\n\ndef unused():\n    return 1\n")
    ok, outputs, log = Job(project, tmp_path, github, fork=True).run(pr_comment="true")
    assert ok and outputs["verdict"] in ("no_change", "inconclusive"), log
    assert not github.log  # forks only have a read token


def test_checkout_of_the_branch_itself(project: Project, tmp_path: Path, github: GitHub) -> None:
    pull_request(project, SLOW)
    job = Job(project, tmp_path, github)
    project.git("checkout", "-q", "feature")
    ok, outputs, log = job.run()
    assert not ok and outputs["verdict"] == "regression" and "merge base" in log
    assert not github.log


def test_branch_checkout_that_ends_in_a_merge_of_main(project: Project, tmp_path: Path, github: GitHub) -> None:
    """Two parents do not make it GitHub's merge commit; the slow commit is on the first parent."""
    pull_request(project, SLOW)
    project.git("checkout", "-q", "feature")
    project.git("merge", "-q", "-m", "Merge main into feature", "main")
    ok, outputs, log = Job(project, tmp_path, github).run()
    assert not ok and outputs["verdict"] == "regression", log


def test_personal_token_keeps_one_comment(project: Project, tmp_path: Path, github: GitHub) -> None:
    pull_request(project, FAST + "# note\n")
    github.login = "maintainer"
    for _ in range(2):
        ok, _, log = Job(project, tmp_path, github).run(pr_comment="true")
        assert ok, log
    assert len(github.comments) == 2 and github.comments[0]["body"].endswith("pasted by a person")


def test_broken_measurement_never_passes(project: Project, tmp_path: Path, github: GitHub) -> None:
    pull_request(project, "def f(:\n")
    ok, outputs, log = Job(project, tmp_path, github).run(fail_on="none")
    assert not ok and outputs["verdict"] == "error" and "exit code 3" in log


def test_missing_history_and_old_python(project: Project, tmp_path: Path, github: GitHub) -> None:
    project.commit(files={"lib.py": FAST, "bench_f.py": "def bench_f(): pass\n"})
    job = Job(project, tmp_path, github, event="push")
    ok, _, log = job.run()  # a root commit has no parent, as in a depth-1 checkout
    assert not ok and "fetch-depth: 0" in log
    ok, _, log = job.run(python="no-such-python")
    assert not ok and "older than Python 3.11" in log


def test_api_failure_is_only_a_warning(project: Project, tmp_path: Path, github: GitHub) -> None:
    pull_request(project, FAST + "# note\n")
    github.status = 403
    ok, _, log = Job(project, tmp_path, github).run(pr_comment="true")
    assert ok and "pull-requests: write" in log and "::warning::" in log
