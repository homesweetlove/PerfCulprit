from __future__ import annotations

from pathlib import Path

import pytest
from conftest import Project

from perfculprit.attribution import Unit, build_units, fold_profile, rank
from perfculprit.gitrepo import Repo
from perfculprit.patterns import explain
from perfculprit.pyindex import IndexCache, SourceIndex

BASE = '''\
import re
from functools import lru_cache

BATCH = 100


@lru_cache(maxsize=128)
def price(sku):
    """Look up."""
    return len(sku)


class Cart:
    limit = 5

    def total(self):
        return sum(self.items)

    def add(self, item):
        self.items.append(item)


def run():
    return BATCH
'''


def units(
    project: Project, tmp_path: Path, files: dict[str, str | None], base_files: dict[str, str] | None = None
) -> dict[str, Unit]:
    base = project.commit(files=base_files or {"m.py": BASE})
    head = project.commit(files=files)
    repo = Repo(project.root)
    repo.snapshot(base, tmp_path / "b")
    repo.snapshot(head, tmp_path / "h")
    found = build_units(repo.hunks(base, head), IndexCache(tmp_path / "b"), IndexCache(tmp_path / "h"))
    return {u.label: u for u in found}


def test_removed_decorator_belongs_to_its_function(project: Project, tmp_path: Path) -> None:
    found = units(project, tmp_path, {"m.py": BASE.replace("@lru_cache(maxsize=128)\n", "")})
    assert list(found) == ["m.py::price"] and not found["m.py::price"].inert


def test_methods_and_class_attributes_are_separate(project: Project, tmp_path: Path) -> None:
    text = BASE.replace("limit = 5", "limit = 6").replace("sum(self.items)", "sum(list(self.items))")
    assert set(units(project, tmp_path, {"m.py": text})) == {"m.py::Cart", "m.py::Cart.total"}


def test_module_constant_knows_its_name(project: Project, tmp_path: Path) -> None:
    found = units(project, tmp_path, {"m.py": BASE.replace("BATCH = 100", "BATCH = 1")})
    assert found["m.py::<module>"].symbols == {"BATCH"} and not found["m.py::<module>"].inert


def test_imports_are_suspects_and_belong_to_the_code_that_uses_them(project: Project, tmp_path: Path) -> None:
    text = BASE.replace("from functools import lru_cache\n", "").replace("@lru_cache(maxsize=128)\n", "")
    found = units(project, tmp_path, {"m.py": text})
    assert not found["m.py::<module>"].inert
    assert found["m.py::price"].needs == [found["m.py::<module>"]]


def test_definitions_sharing_a_name_are_all_compared(project: Project, tmp_path: Path) -> None:
    code = "class Box:\n    @property\n    def v(self):\n        return 1\n\n    @v.setter\n    def v(self, x):\n        self.x = x\n"
    found = units(project, tmp_path, {"m.py": code.replace("self.x = x", "self.x = sorted(x)")}, {"m.py": code})
    assert not found["m.py::Box.v"].inert


def test_extreme_expressions_do_not_break_the_index(project: Project, tmp_path: Path) -> None:
    code = "def f():\n    return " + " + ".join(["1"] * 5000) + "\n"
    found = units(project, tmp_path, {"m.py": code.replace("return", "return 2 +")}, {"m.py": code})
    assert [u.inert for u in found.values()] == [False]


@pytest.mark.parametrize(
    "text",
    [
        BASE.replace('"""Look up."""', '"""Look up the price of one item."""'),
        BASE.replace("BATCH = 100", "BATCH = (100)"),
        BASE.replace("BATCH = 100\n", "BATCH = 100\n\n# a comment\n"),
        BASE.replace("return sum(self.items)", "return sum(\n            self.items\n        )"),
    ],
)
def test_harmless_edits_are_inert(project: Project, tmp_path: Path, text: str) -> None:
    assert all(u.inert for u in units(project, tmp_path, {"m.py": text}).values())


def test_hunks_of_one_function_are_reverted_together(project: Project, tmp_path: Path) -> None:
    body = "def f():\n" + "".join(f"    x{i} = {i}\n" for i in range(9)) + "\n\ndef g():\n    return 1\n"
    found = units(project, tmp_path, {"m.py": body.replace("x1 = 1", "x1 = 9").replace("x8 = 8", "x8 = 1")}, {"m.py": body})
    assert list(found) == ["m.py::f"] and len(found["m.py::f"].hunks) == 2


def test_other_languages_use_the_context_git_reports(project: Project, tmp_path: Path) -> None:
    code = "int slow(int n) {\n  int s = 0;\n  s += n;\n  return s;\n}\n"
    assert list(units(project, tmp_path, {"a.c": code.replace("s += n", "s += 2 * n")}, {"a.c": code})) == [
        "a.c::int slow(int n) {"
    ]


def test_broken_python_still_yields_a_unit(project: Project, tmp_path: Path) -> None:
    assert len(units(project, tmp_path, {"m.py": "def broken(:\n"})) == 1


def test_overlaid_files_are_not_suspects(project: Project, tmp_path: Path) -> None:
    base = project.commit(files={"benchmarks/b.py": "1\n", "benchmarks2.py": "1\n"})
    head = project.commit(files={"benchmarks/b.py": "2\n", "benchmarks2.py": "2\n"})
    repo = Repo(project.root)
    empty = IndexCache(tmp_path)
    assert [u.path for u in build_units(repo.hunks(base, head), empty, empty, ("benchmarks",))] == ["benchmarks2.py"]


def make(name: str, **options: object) -> Unit:
    return Unit("m.py", (name,), [], **options)  # type: ignore[arg-type]


def test_cost_of_unchanged_code_goes_to_the_changed_caller(tmp_path: Path) -> None:
    (tmp_path / "m.py").write_text("def a(): pass\ndef b(): pass\ndef c(): pass\ndef innocent(): pass\n")
    a, innocent = make("a"), make("innocent")
    callers = {("m.py", "c"): {("m.py", "b"): 1.0}, ("m.py", "b"): {("m.py", "a"): 1.0}}
    ordered = rank([innocent, a], {("m.py", "c"): 5.0}, callers, IndexCache(tmp_path))
    assert ordered[0] is a and a.score == 5.0 and innocent.score == 0


def test_recursion_does_not_hang(tmp_path: Path) -> None:
    callers = {("m.py", "x"): {("m.py", "y"): 1.0}, ("m.py", "y"): {("m.py", "x"): 1.0}}
    rank([make("z")], {("m.py", "x"): 1.0}, callers, IndexCache(tmp_path))


def test_library_time_is_charged_to_the_project_caller(tmp_path: Path) -> None:
    (tmp_path / "m.py").write_text("def f():\n    pass\ndef key():\n    pass\n")
    rows = [
        ["m.py", 1, "f", 1, 0.1, []],
        ["m.py", 3, "key", 50, 0.4, [[None, 0, "sorted", 50, 0.4]]],
        [None, 0, "sorted", 1, 0.2, [["m.py", 1, "f", 1, 0.6]]],
    ]
    profile = fold_profile(rows, IndexCache(tmp_path))
    assert profile.own[("m.py", "f")] == pytest.approx(0.3)  # 0.1 own + 0.6 sorted - 0.4 spent in key
    assert profile.own[("m.py", "key")] == pytest.approx(0.4)


def hints(before: str, after: str, name: str = "f") -> set[str]:
    def index(text: str) -> SourceIndex:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.py"
            path.write_text(text)
            return SourceIndex.read(path)

    return {p for p, _ in explain(index(before), index(after), (name,), set(range(1, 100)))}


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        ("def f(a):\n s=set()\n for x in a:\n  x in s", "def f(a):\n s=[]\n for x in a:\n  x in s", {"list_membership_in_loop"}),
        ("def f(a):\n s=set()\n for x in a:\n  x in s", "def f(a):\n s=a.keys()\n for x in a:\n  x in s", set()),
        ("def f(a):\n for x in a: pass", "def f(a):\n for x in a:\n  if x in ['a','b']: pass", set()),
        ("def f(a):\n return a", "def f(a):\n import re\n return [re.compile(x) for x in a]", {"regex_compile_in_loop"}),
        ("def f(p):\n return p", "def f(p):\n for l in open(p): pass", set()),
        ("def f(p):\n return p", "def f(p):\n for l in p: open(l)", {"io_in_loop"}),
        ("def f(a):\n return a", "def f(a):\n while a: a.pop(0)", {"list_front_mutation"}),
        ("def f(a):\n while a: a.pop(0)", "def f(a):\n b=1\n while a: a.pop(0)", set()),
        ("def f(a):\n return sum(x for x in a)", "def f(a):\n return sum([x for x in a])", {"materialised_list"}),
        ("@cache\ndef f(a): return a", "def f(a): return a", {"cache_removed"}),
        ("def f(a): return a", "@lru_cache(maxsize=None)\ndef f(a): return a", {"unbounded_cache"}),
        ("def f(a): return a", "@lru_cache(maxsize=9)\ndef f(a): return a", set()),
        ("L=[]\ndef f(a): return a", "L=[]\ndef f(a): L.append(a)", {"global_accumulation"}),
        ("def f(a):\n for x in a: pass", "def f(a):\n for x in a:\n  for y in a: pass", {"nested_loop"}),
    ],
)
def test_patterns(before: str, after: str, expected: set[str]) -> None:
    assert hints(before, after) == expected
