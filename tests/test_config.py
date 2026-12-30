from __future__ import annotations

from pathlib import Path

import pytest

from perfculprit.config import load
from perfculprit.errors import ConfigError


def write(root: Path, text: str) -> Path:
    (root / "perfculprit.toml").write_text(text, encoding="utf-8")
    return root


def test_discovery_finds_only_top_level_bench_functions(tmp_path: Path) -> None:
    code = "def bench_x(): pass\nasync def bench_y(): pass\ndef helper(): pass\nclass T:\n    def bench_no(self): pass\n"
    files = [(f"{folder}/bench_a.py", code) for folder in ("src/perf", ".venv/x", "node_modules", ".hidden")]
    names = [w.name for w in load(tmp_path, benchmarks=lambda: files).workloads]
    assert names == ["src/perf/bench_a.py::bench_x", "src/perf/bench_a.py::bench_y"]


def test_full_configuration(tmp_path: Path) -> None:
    config = load(
        write(
            tmp_path,
            '[settings]\ntime_threshold = 0.2\nlooks = [6, 12]\nsetup = ["make"]\npythonpath = ["lib"]\nlang = "en"\n'
            '[[workload]]\nfile = "b.py"\nfunction = "go"\n[[workload]]\nname = "cli"\ncommand = ["./app", "--fast"]\n',
        )
    )
    assert config.settings.time_threshold == 0.2 and config.settings.looks == (6, 12) and config.settings.setup == ("make",)
    assert [w.name for w in config.workloads] == ["b.py::go", "cli"]
    assert config.workloads[1].command == ("./app", "--fast") and not config.workloads[1].is_python


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[settings]\ntime_treshold = 0.2", "unknown key"),
        ("[settings]\ntime_threshold = true", "expected a number"),
        ("[settings]\ntime_threshold = -1", "between"),
        ("[settings]\nlooks = [20, 10]", "increasing"),
        ("[settings]\nlooks = [2]", "increasing"),
        ("[settings]\nmax_suspects = 1.5", "integer"),
        ('[settings]\nlang = "fr"', "'ko' or 'en'"),
        ('[settings]\noverlay = ["../secrets"]', "inside the repository"),
        ('[settings]\npythonpath = ["/etc"]', "inside the repository"),
        ('[[workload]]\nfile = "/etc/passwd"\nfunction = "x"', "inside the repository"),
        ('[[workload]]\nfile = "a.py"', "'function' must name"),
        ('[[workload]]\nname = "x"', "either 'command' or"),
        ('[[workload]]\ncommand = ["a"]\nfile = "a.py"\nfunction = "f"', "either 'command' or"),
        ("[[workload]]\ncommand = []", "non-empty list"),
        ('[[workload]]\ncommand = ["a"]\n[[workload]]\ncommand = ["a"]', "duplicate"),
        ("[wrokload]\n", "unknown table"),
        ("settings = 3", "use \\[settings\\]"),
        ("not toml", "perfculprit.toml"),
        ("", "no workloads"),
    ],
)
def test_mistakes_are_reported(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load(write(tmp_path, text))


def test_missing_explicit_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="no such file"):
        load(tmp_path, tmp_path / "other.toml")


def test_unreadable_benchmark(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="bench_bad.py: cannot read benchmark"):
        load(tmp_path, benchmarks=lambda: [("bench_bad.py", "def bench_x(:\n")])
