from __future__ import annotations

import os
import random
from pathlib import Path

import pytest
from conftest import Project

from perfculprit.errors import GitError, WorkloadError
from perfculprit.gitrepo import WORKTREE, Repo, contained, parse_diff, revert_hunks


def state(project: Project) -> tuple[str, str, bytes, set[str]]:
    git = project.root / ".git"
    objects = {p.relative_to(git).as_posix() for p in (git / "objects").rglob("*") if p.is_file()}
    return project.git("rev-parse", "HEAD"), project.git("status", "--porcelain"), (git / "index").read_bytes(), objects


def tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}


def test_snapshots_do_not_touch_the_repository(project: Project, tmp_path: Path) -> None:
    project.commit(files={"a.py": "1\n", "gone.py": "x\n", ".gitignore": "*.log\n"})
    project.write({"a.py": "2\n", "new file.py": "3\n", "debug.log": "no\n", "gone.py": None})
    project.git("add", "a.py")
    project.write({"a.py": "4\n"})
    before = state(project)
    repo = Repo(project.root)
    repo.snapshot(WORKTREE, tmp_path / "w")
    repo.snapshot(repo.resolve("HEAD"), tmp_path / "h")
    hunks = repo.hunks(repo.resolve("HEAD"), WORKTREE)
    assert state(project) == before
    assert tree(tmp_path / "w") == {"a.py": b"4\n", "new file.py": b"3\n", ".gitignore": b"*.log\n"}
    assert tree(tmp_path / "h") == {"a.py": b"1\n", "gone.py": b"x\n", ".gitignore": b"*.log\n"}
    assert {(h.path, h.kind) for h in hunks} == {("a.py", "modified"), ("new file.py", "added"), ("gone.py", "deleted")}


def test_unknown_revision_and_option_injection(project: Project) -> None:
    project.commit()
    repo = Repo(project.root)
    for bad in ("nope", "--output=/tmp/x", "HEAD~99"):
        with pytest.raises(GitError, match="unknown revision"):
            repo.resolve(bad)


def test_not_a_repository(tmp_path: Path) -> None:
    with pytest.raises(GitError):
        Repo(tmp_path)


def test_body_lines_that_look_like_headers(project: Project) -> None:
    base = project.commit(files={"a.sql": "-- old comment\n++ x\nkeep\n"})
    head = project.commit(files={"a.sql": "-- new comment\n@@ -1 +1 @@\nkeep\n"})
    hunks = Repo(project.root).hunks(base, head)
    assert [(h.path, h.base_start, h.base_len, h.head_start, h.head_len) for h in hunks] == [("a.sql", 1, 2, 1, 2)]


def test_unusual_file_names(project: Project) -> None:
    names = ["한글 파일.py", 'quo"te.py', "tab\there.py"]
    base = project.commit(files={n: "1\n" for n in names})
    head = project.commit(files={n: "2\n" for n in names})
    assert {h.path for h in Repo(project.root).hunks(base, head)} == set(names)


def test_rename_keeps_both_names(project: Project) -> None:
    body = "".join(f"line {i}\n" for i in range(30))
    base = project.commit(files={"old.py": body})
    project.git("mv", "old.py", "new.py")
    head = project.commit(files={"new.py": body.replace("line 7\n", "line seven\n")})
    (hunk,) = Repo(project.root).hunks(base, head)
    assert (hunk.base_path, hunk.path, hunk.kind) == ("old.py", "new.py", "modified")


def test_binary_and_empty_diffs(project: Project) -> None:
    base = project.commit()
    project.write({})
    (project.root / "x.bin").write_bytes(b"\0\1\2")
    head = project.commit()
    (hunk,) = Repo(project.root).hunks(base, head)
    assert hunk.kind == "binary" and hunk.path == "x.bin"
    assert parse_diff(b"") == []


@pytest.mark.parametrize("seed", range(25))
def test_reverting_every_hunk_restores_base(project: Project, tmp_path: Path, seed: int) -> None:
    """Property: head with all hunks undone equals base, for random edits, renames, additions,
    deletions, CRLF lines and missing final newlines."""
    rng = random.Random(seed)

    def text() -> str:
        lines = [rng.choice(["alpha", "beta", "", "  gamma", "delta\r", "\fform feed"]) for _ in range(rng.randrange(1, 40))]
        return "\n".join(lines) + rng.choice(["", "\n"])

    def edit(old: str) -> str:
        lines = old.split("\n")
        for _ in range(rng.randrange(1, 6)):
            at = rng.randrange(len(lines) + 1)
            lines[at : at + rng.randrange(3)] = [f"new {rng.random()}" for _ in range(rng.randrange(3))]
        return "\n".join(lines)

    files = {f"f{i}.txt": text() for i in range(5)}
    project.git("config", "core.autocrlf", "false")
    base = project.commit(files=files)
    changed: dict[str, str | None] = {
        "f0.txt": edit(files["f0.txt"]),
        "f1.txt": edit(files["f1.txt"]),
        "f2.txt": None,
        "added.txt": "".join(f"{rng.random()}\n" for _ in range(9)),
    }
    head = project.commit(files=changed)
    repo = Repo(project.root)
    repo.snapshot(base, tmp_path / "base")
    repo.snapshot(head, tmp_path / "head")
    repo.snapshot(head, tmp_path / "undo")
    revert_hunks(tmp_path / "base", tmp_path / "head", tmp_path / "undo", repo.hunks(base, head))
    assert tree(tmp_path / "undo") == tree(tmp_path / "base")


def test_reverting_a_renamed_file_keeps_its_new_name(project: Project, tmp_path: Path) -> None:
    """Other files import the new name, so only the content goes back."""
    body = "".join(f"line {i}\n" for i in range(30))
    base = project.commit(files={"old.py": body})
    project.git("mv", "old.py", "new.py")
    head = project.commit(files={"new.py": body.replace("line 7\n", "slow\n")})
    repo = Repo(project.root)
    for name, revision in (("base", base), ("head", head), ("undo", head)):
        repo.snapshot(revision, tmp_path / name)
    revert_hunks(tmp_path / "base", tmp_path / "head", tmp_path / "undo", repo.hunks(base, head))
    assert tree(tmp_path / "undo") == {"new.py": body.encode()}


def test_commits_and_blame(project: Project) -> None:
    base = project.commit(files={"a.py": "x = 1\ny = 2\n"})
    first = project.commit("first\n\nCo-Authored-By: Claude <noreply@anthropic.com>", {"a.py": "x = 10\ny = 2\n"})
    second = project.commit("second", {"a.py": "x = 10\ny = 20\nz = 3\n"})
    repo = Repo(project.root)
    commits = {c.sha: c for c in repo.commits(base, second)}
    assert commits[first].ai_tool == "Claude" and commits[second].ai_tool is None
    (hunk,) = repo.hunks(base, second)
    assert repo.blame(hunk, base, second) == {first, second}
    project.write({"a.py": "x = 11\ny = 20\nz = 3\n", "fresh.py": "1\n"})
    for h in repo.hunks(second, WORKTREE):
        assert repo.blame(h, second, WORKTREE) == {WORKTREE}


def test_deleted_lines_are_blamed_on_the_commit_that_deleted_them(project: Project) -> None:
    base = project.commit(files={"a.py": "@cache\ndef f():\n    return 1\n\n\nx = 1\n"})
    project.commit("before", {"a.py": "@cache\ndef f():\n    return 1\n\n\nx = 2\n"})
    guilty = project.commit("drop cache", {"a.py": "def f():\n    return 1\n\n\nx = 2\n"})
    project.commit("after", {"a.py": "def f():\n    return 1\n\n\nx = 3\n"})
    repo = Repo(project.root)
    head = repo.resolve("HEAD")
    deletion = next(h for h in repo.hunks(base, head) if h.head_len == 0)
    assert repo.blame(deletion, base, head) == {guilty}
    project.write({"a.py": "def f():\n    return 1\n"})
    deletion = next(h for h in repo.hunks(head, WORKTREE) if h.head_len == 0)
    assert repo.blame(deletion, head, WORKTREE) == {WORKTREE}


def test_sources_come_from_the_requested_revision(project: Project) -> None:
    first = project.commit(files={"perf/bench_a.py": "old", "other.py": "", ".gitignore": "env/\n"})
    project.commit(files={"perf/bench_a.py": "new", "bench_b.py": "b"})
    project.write({"env/bench_c.py": "ignored", "bench_d.py": "untracked", "bench_b.py": None})
    repo = Repo(project.root)
    assert repo.sources(first, "bench_*.py") == [("perf/bench_a.py", "old")]
    assert repo.sources("HEAD", "bench_*.py") == [("bench_b.py", "b"), ("perf/bench_a.py", "new")]
    assert sorted(repo.sources(WORKTREE, "bench_*.py")) == [("bench_d.py", "untracked"), ("perf/bench_a.py", "new")]


def test_links_out_of_the_repository_are_never_written_through(project: Project, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    for name in ("one", "two"):
        (outside / name).write_text(name)

    def link(name: str, to: Path) -> None:
        (project.root / name).unlink(missing_ok=True)
        (project.root / name).symlink_to(to)

    link("moved", outside / "one")
    link("folder", outside)
    base = project.commit(files={"becomes_link": "text\n"})
    link("moved", outside / "two")
    link("becomes_link", outside / "two")
    head = project.commit()
    repo = Repo(project.root)
    for name, revision in (("base", base), ("head", head), ("undo", head)):
        repo.snapshot(revision, tmp_path / name)
    revert_hunks(tmp_path / "base", tmp_path / "head", tmp_path / "undo", repo.hunks(base, head))
    assert (tmp_path / "undo" / "moved").readlink() == outside / "one"
    assert (tmp_path / "undo" / "becomes_link").read_text() == "text\n" and not (tmp_path / "undo" / "becomes_link").is_symlink()
    assert {p.name: p.read_text() for p in outside.iterdir()} == {"one": "one", "two": "two"}
    with pytest.raises(WorkloadError, match="leads out of the snapshot"):
        contained(tmp_path / "undo", "folder/one")


def test_submodules_are_left_alone(project: Project, tmp_path: Path) -> None:
    base = project.commit(files={"a.py": "1\n"})
    project.git("update-index", "--add", "--cacheinfo", f"160000,{base},deps/sub")
    project.git("commit", "-q", "-m", "add")
    middle = project.git("rev-parse", "HEAD")
    project.git("update-index", "--cacheinfo", f"160000,{middle},deps/sub")
    project.git("commit", "-q", "-m", "bump")
    repo = Repo(project.root)
    assert repo.hunks(base, "HEAD") == [] and repo.hunks(middle, "HEAD") == []


def test_filtered_files_are_reverted_as_a_whole(project: Project, tmp_path: Path) -> None:
    """Like Git LFS: the repository stores one line, the snapshot holds many."""
    project.git("config", "filter.fold.clean", "tr '\\n' '|'")
    project.git("config", "filter.fold.smudge", "tr '|' '\\n'")
    base = project.commit(files={".gitattributes": "*.dat filter=fold\n", "x.dat": "a\nb\nc\n"})
    head = project.commit(files={"x.dat": "a\nB\nc\nd\n"})
    repo = Repo(project.root)
    for name, revision in (("base", base), ("head", head), ("undo", head)):
        repo.snapshot(revision, tmp_path / name)
    hunks = repo.hunks(base, head)
    assert [h.kind for h in hunks] == ["binary"]
    revert_hunks(tmp_path / "base", tmp_path / "head", tmp_path / "undo", hunks)
    assert (tmp_path / "undo" / "x.dat").read_text() == "a\nb\nc\n"


def test_personal_git_settings_do_not_matter(project: Project, monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [f"line {i}\n" for i in range(12)]
    base = project.commit(files={"a.txt": "".join(lines)})
    lines[2], lines[5] = "x\n", "y\n"
    head = project.commit(files={"a.txt": "".join(lines)})
    for key, value in (
        ("diff.interHunkContext", "5"), ("diff.noprefix", "true"), ("diff.external", "false"),
        ("diff.submodule", "log"),
    ):  # fmt: skip
        project.git("config", key, value)
    (project.root / ".git" / "personal").write_text("[blame]\n\tignoreRevsFile = .missing\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(project.root / ".git" / "personal"))
    monkeypatch.setenv("GIT_DIFF_OPTS", "-u3")
    hunks = Repo(project.root).hunks(base, head)
    assert [(h.path, h.head_start, h.head_len) for h in hunks] == [("a.txt", 3, 1), ("a.txt", 6, 1)]
    assert Repo(project.root).blame(hunks[0], base, head) == {head}


def test_untracked_files_are_not_a_change(project: Project) -> None:
    project.commit(files={"a": "1"})
    index = project.root / ".git" / "index"
    before = index.stat().st_mtime_ns
    project.write({"report.html": "x"})
    os.utime(project.root / "a")
    assert not Repo(project.root).is_dirty() and index.stat().st_mtime_ns == before
    project.write({"a": "2"})
    assert Repo(project.root).is_dirty()
