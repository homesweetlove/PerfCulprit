"""Read-only access to the user's repository: revisions, snapshots, hunks and commits.

Snapshots are written with a private index file.  The user's index, HEAD and worktree list are
never touched, so an interrupted run leaves nothing to clean up in the repository.
"""

from __future__ import annotations

import fnmatch
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from perfculprit.errors import GitError, WorkloadError
from perfculprit.provenance import declared_tool

WORKTREE = "WORKTREE"
# Personal Git settings must not change what is measured or how its output is parsed.
_FIXED = ("--no-optional-locks", "-c", "core.quotepath=off", "-c", "color.ui=false", "-c", "log.showSignature=false")
_DIFF = (
    "-U0", "--inter-hunk-context=0", "--no-color", "--no-ext-diff", "--no-textconv", "--no-relative", "--submodule=short",
    "-M", "--src-prefix=a/", "--dst-prefix=b/",
)  # fmt: skip
_HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$")


@dataclass(frozen=True)
class Hunk:
    """A zero-context change.  Line numbers are 1-based; an empty side has ``*_len == 0`` and its
    start is the line *after which* the other side is inserted (Git's convention)."""

    path: str  # path at head (or at base for deleted files)
    base_path: str
    base_start: int
    base_len: int
    head_start: int
    head_len: int
    context: str = ""  # Git's function context, used for languages without an AST mapping
    kind: str = "modified"  # modified | added | deleted | binary


@dataclass(frozen=True)
class Commit:
    sha: str
    author: str
    subject: str
    ai_tool: str | None


class Repo:
    def __init__(self, start: Path) -> None:
        self.root = start.resolve()
        top = self.git("rev-parse", "--show-toplevel").strip()
        if not top:
            raise GitError(f"{start}: not a Git working tree")
        self.root = Path(top)

    def run(self, *args: str, env: dict[str, str] | None = None, ok: tuple[int, ...] = (0,), stdin: bytes = b"") -> bytes:
        inherited = {k: v for k, v in os.environ.items() if k != "GIT_DIFF_OPTS"}
        try:
            proc = subprocess.run(
                ["git", *_FIXED, *args], cwd=self.root, env=inherited | (env or {}), input=stdin, capture_output=True
            )
        except OSError as exc:
            raise GitError(f"cannot run git: {exc}") from exc
        if proc.returncode not in ok:
            detail = proc.stderr.decode("utf-8", "replace").strip().splitlines()
            raise GitError(f"git {args[0]} failed: {detail[-1] if detail else proc.returncode}")
        return proc.stdout

    def git(self, *args: str, env: dict[str, str] | None = None) -> str:
        return self.run(*args, env=env).decode("utf-8", "replace")

    def resolve(self, revision: str) -> str:
        if revision == WORKTREE:
            return WORKTREE
        try:
            return self.git("rev-parse", "--verify", "--quiet", "--end-of-options", revision + "^{commit}").strip()
        except GitError:
            raise GitError(f"unknown revision {revision!r} (a shallow clone may be missing it; fetch more history)") from None

    def merge_base(self, a: str, b: str) -> str:
        head = "HEAD" if b == WORKTREE else b
        out = self.run("merge-base", a, head, ok=(0, 1)).decode().split()
        if not out:
            raise GitError(f"{a} and {b} have no common ancestor in this clone (fetch more history)")
        return out[0]

    def is_dirty(self) -> bool:
        """Changes to tracked files.  Untracked files alone, such as a report written here, cannot
        change what the committed code does."""
        return bool(self.git("status", "--porcelain", "--untracked-files=no").strip())

    def _private_index(self, tmp: str, revision: str) -> dict[str, str]:
        """An index that equals ``revision``; for WORKTREE, HEAD plus every non-ignored change."""
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        self.run("read-tree", "HEAD" if revision == WORKTREE else revision, env=env)
        if revision == WORKTREE:
            # objects go to a throw-away store, so the user's object database is not written either
            objects = Path(tmp) / "objects"
            objects.mkdir()
            store = self.git("rev-parse", "--path-format=absolute", "--git-path", "objects").strip()
            env |= {"GIT_OBJECT_DIRECTORY": str(objects), "GIT_ALTERNATE_OBJECT_DIRECTORIES": store}
            self.run("add", "--all", "--", ".", env=env)
        return env

    def snapshot(self, revision: str, target: Path) -> None:
        target.mkdir(parents=True)
        with tempfile.TemporaryDirectory(prefix="perfculprit-index-") as tmp:
            env = self._private_index(tmp, revision)
            self.run("checkout-index", "--all", "--force", f"--prefix={target}{os.sep}", env=env)

    def sources(self, revision: str, pattern: str) -> list[tuple[str, str]]:
        """(path, text) of the files whose name matches ``pattern``.  Ignored files do not count."""
        if revision == WORKTREE:
            listing = self.run("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        else:
            listing = self.run("ls-tree", "-r", "-z", "--name-only", "--full-tree", self.resolve(revision))
        out = []
        for path in dict.fromkeys(os.fsdecode(p) for p in listing.split(b"\0")):
            if not fnmatch.fnmatchcase(path.rsplit("/", 1)[-1], pattern):
                continue
            if revision != WORKTREE:
                data = self.run("cat-file", "blob", f"{self.resolve(revision)}:{path}")
            elif (self.root / path).is_file():
                data = (self.root / path).read_bytes()
            else:
                continue  # deleted, but not committed yet
            out.append((path, data.decode("utf-8", "replace")))
        return out

    def hunks(self, base: str, head: str) -> list[Hunk]:
        if head != WORKTREE:
            return self._whole_if_filtered(parse_diff(self.run("diff", *_DIFF, base, head, "--")))
        with tempfile.TemporaryDirectory(prefix="perfculprit-index-") as tmp:
            env = self._private_index(tmp, WORKTREE)
            return self._whole_if_filtered(parse_diff(self.run("diff", "--cached", *_DIFF, base, "--", env=env)))

    def _whole_if_filtered(self, hunks: list[Hunk]) -> list[Hunk]:
        """Behind a content filter such as Git LFS, the diff describes the stored text, not the file
        in the snapshot.  Line numbers are useless then, so the file counts as one change."""
        paths = sorted({h.path for h in hunks})
        if not paths:
            return hunks
        names = b"".join(os.fsencode(p) + b"\0" for p in paths)
        fields = self.run("check-attr", "-z", "--stdin", "filter", stdin=names).split(b"\0")
        filtered = {os.fsdecode(p) for p, value in zip(fields[::3], fields[2::3]) if value not in (b"unspecified", b"unset")}
        out: dict[Hunk, None] = {}
        for h in hunks:
            whole = h.path in filtered and h.kind == "modified"
            out[Hunk(h.path, h.base_path, 0, 0, 0, 0, "", "binary") if whole else h] = None
        return list(out)

    def commits(self, base: str, head: str) -> list[Commit]:
        end = "HEAD" if head == WORKTREE else head
        out = self.git("log", "--no-merges", "--format=%H%x1f%an <%ae>%x1f%s%x1f%B%x1e", f"{base}..{end}")
        commits = []
        for record in out.split("\x1e"):
            parts = record.strip("\n").split("\x1f")
            if len(parts) == 4:
                sha, author, subject, body = parts
                commits.append(Commit(sha, author, subject, declared_tool(author, body)))
        return commits

    def blame(self, hunk: Hunk, base: str, head: str) -> set[str]:
        """Commits in base..head that wrote the head side of a hunk, or that deleted its base side
        when nothing replaced it (a removed cache decorator is a typical cause)."""
        end = "HEAD" if head == WORKTREE else head
        try:
            if hunk.kind in ("modified", "added") and hunk.head_len:
                span = f"{hunk.head_start},+{hunk.head_len}"
                shas = self._blamed("-L", span, *([] if head == WORKTREE else [head]), "--", hunk.path)
                return {WORKTREE if set(s) == {"0"} else s for s in shas}
            if hunk.kind == "modified":
                span = f"{hunk.base_start},+{hunk.base_len}"
                last_seen = self._blamed("--reverse", "-L", span, f"{base}..{end}", "--", hunk.base_path)
                return {self._next_change(sha, end, hunk) for sha in last_seen}
            return set(self.git("log", "--format=%H", f"{base}..{end}", "--", hunk.path, hunk.base_path).split())
        except GitError:  # untracked file, or history missing from a shallow clone
            return {WORKTREE} if head == WORKTREE else set()

    def _blamed(self, *args: str) -> set[str]:
        command = ("blame", "-s", "--porcelain", *args)
        try:
            out = self.git(*command)
        except GitError:
            # A global blame.ignoreRevsFile makes blame fail in every repository without that file.
            out = self.git("-c", f"safe.directory={self.root}", *command, env={"GIT_CONFIG_GLOBAL": os.devnull})
        return set(re.findall(r"(?m)^([0-9a-f]{40}) \d+ \d+", out))

    def _next_change(self, sha: str, end: str, hunk: Hunk) -> str:
        """The first commit after ``sha`` that touched the file.  ``sha`` is the last one that still
        had the line, so this is the one that removed it."""
        log = self.git("log", "--reverse", "--no-merges", "--format=%H", f"{sha}..{end}", "--", hunk.path, hunk.base_path).split()
        return log[0] if log else WORKTREE


def _path(raw: bytes) -> str:
    text = raw.decode("utf-8", "surrogateescape")
    if text.startswith('"') and text.endswith('"'):  # Git quotes names with special characters
        text = text[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
    return text[2:] if text[:2] in ("a/", "b/") else text


def parse_diff(diff: bytes) -> list[Hunk]:
    hunks: list[Hunk] = []
    old = new = ""
    kind = "modified"
    in_header = submodule = False
    skip = 0  # body lines left in the current hunk; content may itself look like a header
    for number in range(diff.count(b"\n") + 1):
        line = diff.split(b"\n")[number]
        if skip and line[:1] in (b"+", b"-"):
            skip -= 1
            continue
        if line.startswith(b"\\"):
            continue
        if line.startswith(b"diff --git "):
            in_header, submodule, kind, old, new = True, False, "modified", "", ""
        elif in_header and re.match(rb"(index .* |(new|deleted) file mode )160000$", line):
            submodule = True  # snapshots do not contain submodules
            kind = "added" if line.startswith(b"new") else "deleted" if line.startswith(b"deleted") else kind
        elif in_header and line.startswith(b"new file"):
            kind = "added"
        elif in_header and line.startswith(b"deleted file"):
            kind = "deleted"
        elif in_header and line.startswith(b"--- "):
            old = _path(line[4:].rstrip(b"\t"))
        elif in_header and line.startswith(b"+++ "):
            new = _path(line[4:].rstrip(b"\t"))
        elif in_header and line.startswith(b"Binary files "):
            match = re.match(rb"Binary files (.+) and (.+) differ$", line)
            if match:
                old, new = _path(match[1]), _path(match[2])
                hunks.append(Hunk(old if kind == "deleted" else new, new if kind == "added" else old, 0, 0, 0, 0, "", "binary"))
        else:
            match = _HUNK.match(line)
            if match:
                in_header = False
                base_len = int(match[2]) if match[2] is not None else 1
                head_len = int(match[4]) if match[4] is not None else 1
                skip = base_len + head_len
                if submodule:
                    continue
                hunks.append(
                    Hunk(
                        path=old if kind == "deleted" else new,
                        base_path=new if kind == "added" else old,
                        base_start=int(match[1]),
                        base_len=base_len,
                        head_start=int(match[3]),
                        head_len=head_len,
                        context=match[5].decode("utf-8", "replace").strip(),
                        kind=kind,
                    )
                )
    return hunks


def read_lines(path: Path) -> list[bytes]:
    """Lines split only at ``\\n``, the way Git counts them (bytes.splitlines would also split \\r)."""
    if not path.is_file():
        return []
    parts = path.read_bytes().split(b"\n")
    lines = [p + b"\n" for p in parts[:-1]]
    return lines + [parts[-1]] if parts[-1] else lines


def contained(root: Path, relative: str) -> Path:
    """``root / relative``, unless a symbolic link on the way leads out of ``root``.  Snapshots contain
    the links of the repository; writing through one would change files outside."""
    path = root / relative
    if not path.parent.resolve().is_relative_to(root.resolve()):
        raise WorkloadError(f"{relative}: a symbolic link leads out of the snapshot")
    return path


def replace_entry(source: Path, target: Path) -> None:
    """Make ``target`` what ``source`` is: a file, a directory, a symbolic link or nothing.  Links are
    copied as links and never followed."""
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
    else:
        target.unlink(missing_ok=True)
    if source.is_symlink() or source.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir() and not source.is_symlink():
            shutil.copytree(source, target, symlinks=True)
        else:
            shutil.copy2(source, target, follow_symlinks=False)


def revert_hunks(base_root: Path, head_root: Path, target_root: Path, hunks: list[Hunk]) -> None:
    """Undo ``hunks`` in ``target_root``, which must be a copy of head."""
    by_path: dict[str, list[Hunk]] = {}
    for hunk in hunks:
        by_path.setdefault(hunk.path, []).append(hunk)
    for path, group in by_path.items():
        target, before = contained(target_root, path), contained(base_root, group[0].base_path)
        if any(h.kind != "modified" for h in group) or before.is_symlink() or target.is_symlink():
            replace_entry(before, target)
            continue
        base, lines = read_lines(before), read_lines(head_root / path)
        for h in sorted(group, key=lambda h: h.head_start, reverse=True):
            at = h.head_start - 1 if h.head_len else h.head_start
            start = h.base_start - 1 if h.base_len else h.base_start
            lines[at : at + h.head_len] = base[start : start + h.base_len]
        target.write_bytes(b"".join(lines))
