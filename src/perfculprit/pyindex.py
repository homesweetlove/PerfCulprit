"""Maps lines of Python source to functions, and compares functions structurally."""

from __future__ import annotations

import ast
import copy
import warnings
from dataclasses import dataclass, field
from pathlib import Path

MODULE = "<module>"
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Scope:
    name: str
    start: int  # first decorator line
    end: int
    node: ast.AST
    is_class: bool


def _fingerprint(node: ast.AST) -> str:
    """Structure without positions, docstrings and comments."""
    clone = ast.parse(ast.unparse(node))
    for item in ast.walk(clone):
        if isinstance(item, (*_SCOPES, ast.Module)) and item.body:
            first = item.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                item.body = item.body[1:] or [ast.Pass()]
    return ast.dump(clone)


@dataclass
class SourceIndex:
    lines: list[str] = field(default_factory=list)
    tree: ast.Module | None = None
    scopes: list[Scope] = field(default_factory=list)
    # fingerprints are only needed for changed functions
    _prints: dict[str, str] = field(default_factory=dict)

    @classmethod
    def read(cls, path: Path) -> SourceIndex:
        if not path.is_file():
            return cls()
        text = path.read_bytes().decode("utf-8", "replace")
        index = cls(lines=text.split("\n"))
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # invalid escapes in the user's code are not our news
                index.tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return index
        index._collect(index.tree, "")
        return index

    def _collect(self, node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, _SCOPES):
                name = f"{prefix}{child.name}"
                start = min([child.lineno, *(d.lineno for d in child.decorator_list)])
                self.scopes.append(Scope(name, start, child.end_lineno or child.lineno, child, isinstance(child, ast.ClassDef)))
                # nested functions belong to the outermost function: they are rewritten together
                if isinstance(child, ast.ClassDef):
                    self._collect(child, f"{name}.")
            else:
                self._collect(child, prefix)

    def scope_at(self, line: int) -> str:
        """Innermost function or class containing the line."""
        best = MODULE
        for scope in self.scopes:  # parents are listed before their children
            if scope.start <= line <= scope.end:
                best = scope.name
        return best

    def is_blank(self, line: int) -> bool:
        text = self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""
        return not text or text.startswith("#")

    def find(self, name: str) -> Scope | None:
        return next(iter(self.named(name)), None)

    def named(self, name: str) -> list[Scope]:
        """All definitions of a name: property accessors, overloads and conditional definitions."""
        return [s for s in self.scopes if s.name == name]

    def fingerprint(self, name: str) -> str | None:
        if name not in self._prints:
            scopes = self.named(name)
            if not scopes:
                return None
            self._prints[name] = "\n".join(self._print(scope) for scope in scopes)
        return self._prints[name]

    def _print(self, scope: Scope) -> str:
        node = scope.node
        if scope.is_class:  # methods are compared on their own
            assert isinstance(node, ast.ClassDef)
            body = [n for n in node.body if not isinstance(n, _SCOPES)] or [ast.Pass()]
            node = copy.copy(node)
            node.body = body
        try:
            return _fingerprint(node)
        except RecursionError:  # extremely long expressions; the text is a stricter comparison
            return "\n".join(self.lines[scope.start - 1 : scope.end])

    def statements(self, first: int, last: int) -> list[str]:
        """Structure of the module-level statements on these lines, without bare strings (docstrings)."""
        out = []
        for node in self.tree.body if self.tree else []:
            if node.lineno <= last and (node.end_lineno or node.lineno) >= first and not isinstance(node, _SCOPES):
                if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):
                    try:
                        out.append(ast.dump(node))
                    except RecursionError:
                        out.append("\n".join(self.lines[node.lineno - 1 : node.end_lineno]))
        return out

    def assigned_names(self, first: int, last: int) -> set[str]:
        """Module-level names bound on these lines."""
        names: set[str] = set()
        for node in self.tree.body if self.tree else []:
            if node.lineno <= last and (node.end_lineno or node.lineno) >= first and not isinstance(node, _SCOPES):
                for item in ast.walk(node):
                    if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store):
                        names.add(item.id)
                    elif isinstance(item, ast.alias):
                        names.add((item.asname or item.name).split(".")[0])
        return names

    def references(self, name: str) -> set[str]:
        used = set()
        for scope in self.named(name):
            for node in ast.walk(scope.node):
                if isinstance(node, ast.Name):
                    used.add(node.id)
                elif isinstance(node, ast.Attribute):
                    used.add(node.attr)
        return used


class IndexCache:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._files: dict[str, SourceIndex] = {}

    def __getitem__(self, path: str) -> SourceIndex:
        if path not in self._files:
            self._files[path] = SourceIndex.read(self.root / path) if path.endswith(".py") else SourceIndex()
        return self._files[path]
