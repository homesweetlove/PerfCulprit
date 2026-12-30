"""Turns a diff into revertable change units and ranks them by how likely they caused the cost.

The ranking only decides what is tested first.  The claim that a unit caused the regression comes
from ``counterfactual.py``, which reverts the unit and measures again.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from perfculprit.gitrepo import Hunk
from perfculprit.pyindex import MODULE, IndexCache

Key = tuple[str, str]  # (path, function)
DOCS = (".md", ".rst", ".adoc")


@dataclass(eq=False)
class Unit:
    """Hunks that are reverted together: everything that touches one function, or one stand-alone
    change outside functions."""

    path: str
    names: tuple[str, ...]
    hunks: list[Hunk]
    inert: bool = False  # comments, docstrings or formatting only
    is_new: bool = False
    symbols: set[str] = field(default_factory=set)
    score: float = 0.0
    # changes to imports or constants that this change uses; without them it may not run on its own
    needs: list[Unit] = field(default_factory=list)

    @property
    def label(self) -> str:
        return f"{self.path}::{', '.join(self.names)}" if self.names else self.path

    @property
    def keys(self) -> list[Key]:
        return [(self.path, n) for n in self.names]


def _touched(index: Any, start: int, length: int) -> set[str]:
    names = {index.scope_at(n) for n in range(start, start + length) if not index.is_blank(n)}
    return names


def build_units(hunks: Iterable[Hunk], base: IndexCache, head: IndexCache, skip: Iterable[str] = ()) -> list[Unit]:
    skipped = tuple(s.rstrip("/") for s in skip)
    groups: list[tuple[str, set[str], list[Hunk]]] = []
    for hunk in hunks:
        if any(hunk.path == s or hunk.path.startswith(s + "/") for s in skipped):
            continue  # overlaid from head on both sides, so it cannot explain a difference
        names: set[str] = set()
        if hunk.kind in ("modified", "added", "deleted") and hunk.path.endswith(".py"):
            names = _touched(head[hunk.path], hunk.head_start, hunk.head_len)
            names |= _touched(base[hunk.base_path], hunk.base_start, hunk.base_len)
        elif hunk.kind == "modified" and hunk.context:
            names = {hunk.context}
        whole_file = hunk.kind != "modified"
        shared = names - {MODULE}
        merged = (hunk.path, names, [hunk])
        rest = []
        for group in groups:
            if group[0] == hunk.path and (whole_file or shared & group[1]):
                merged = (hunk.path, group[1] | merged[1], group[2] + merged[2])
                shared |= group[1] - {MODULE}
            else:
                rest.append(group)
        groups = [*rest, merged]
    units = [_unit(path, names, members, base, head) for path, names, members in groups]
    for unit in units:
        if unit.names != (MODULE,):
            before, after = base[unit.hunks[0].base_path], head[unit.path]
            used = {name for n in unit.names for name in before.references(n) | after.references(n)}
            unit.needs = [u for u in units if u is not unit and u.path == unit.path and not u.inert and u.symbols & used]
    return units


def _unit(path: str, names: set[str], hunks: list[Hunk], base: IndexCache, head: IndexCache) -> Unit:
    before, after = base[hunks[0].base_path], head[path]
    unit = Unit(path, tuple(sorted(names)), hunks)
    unit.is_new = hunks[0].kind == "added" or bool(names) and all(before.find(n) is None for n in names)
    if path.endswith(DOCS):
        unit.inert = True
        return unit
    if after.tree is None and before.tree is None:
        return unit
    module_inert = True
    for h in hunks:
        found = []
        for index, start, length in ((before, h.base_start, h.base_len), (after, h.head_start, h.head_len)):
            lines = [n for n in range(start, start + length) if not index.is_blank(n) and index.scope_at(n) == MODULE]
            if lines:
                unit.symbols |= index.assigned_names(lines[0], lines[-1])
            found.append(index.statements(lines[0], lines[-1]) if lines else [])
        module_inert &= found[0] == found[1]
    same = all(before.fingerprint(n) == after.fingerprint(n) for n in names if n != MODULE)
    unit.inert = same and module_inert and hunks[0].kind == "modified"
    return unit


@dataclass
class Profile:
    """Own cost per project function.  Time inside built-ins and libraries is charged to the project
    function that called them, because that is the code a reviewer can change."""

    own: dict[Key, float] = field(default_factory=lambda: defaultdict(float))
    calls: dict[Key, int] = field(default_factory=lambda: defaultdict(int))
    callers: dict[Key, dict[Key, float]] = field(default_factory=lambda: defaultdict(lambda: defaultdict(float)))


def fold_profile(rows: list[list[Any]], index: IndexCache) -> Profile:
    out = Profile()

    def key(path: str, line: int) -> Key:
        return path, index[path].scope_at(line)

    beneath: dict[tuple[Any, ...], float] = defaultdict(float)  # project time below library functions
    for path, _, _, _, _, edges in rows:
        if path is not None:
            for cpath, cline, cname, _, cumulative in edges:
                if cpath is None:
                    beneath[(cline, cname)] += cumulative
    for path, line, name, calls, own, edges in rows:
        if path is not None:
            k = key(path, line)
            out.own[k] += own
            # generator expressions and lambdas share the scope; count the function itself
            if name == k[1].rsplit(".", 1)[-1] or k not in out.calls:
                out.calls[k] = max(out.calls[k], calls)
            for cpath, cline, _, _, cumulative in edges:
                if cpath is not None and key(cpath, cline) != k:
                    out.callers[k][key(cpath, cline)] += cumulative
        else:
            total = sum(e[4] for e in edges)
            inner = min(total, beneath.get((line, name), 0.0))
            for cpath, cline, _, _, cumulative in edges:
                if cpath is not None:
                    out.own[key(cpath, cline)] += cumulative * (1 - inner / total if total else 0)
    return out


def rank(units: list[Unit], delta: dict[Key, float], callers: dict[Key, dict[Key, float]], head: IndexCache) -> list[Unit]:
    """Order units by the extra cost they can account for.

    Extra cost in a changed function counts for that change.  Extra cost in an unchanged function
    is passed up to the changed functions that call it: they decide how often it runs and on what.
    """
    owner = {k: u for u in units for k in u.keys}
    for unit in units:
        unit.score = 0.0

    def climb(key: Key, amount: float, seen: frozenset[Key]) -> None:
        if len(seen) > 12 or amount <= 0:
            return
        parents = {p: w for p, w in callers.get(key, {}).items() if p not in seen}
        total = sum(parents.values())
        for parent, weight in parents.items():
            share = amount * (weight / total if total > 0 else 1 / len(parents))
            if parent in owner:
                owner[parent].score += share
                if owner[parent].is_new:
                    climb(parent, share * 0.9, seen | {parent})
            else:
                climb(parent, share, seen | {parent})

    for key, amount in delta.items():
        if amount <= 0:
            continue
        own = owner.get(key)
        if own is not None:
            own.score += amount
        if own is None or own.is_new:  # new code runs only because changed code calls it
            climb(key, amount * (0.9 if own else 1.0), frozenset({key}))
        # a changed constant that the function reads, or a changed import that selects the function
        used = head[key[0]].references(key[1]) | {key[1].split(".")[0]}
        for other in units:
            if other is not own and other.symbols & used:
                other.score += amount * 0.5
    size = {id(u): sum(h.base_len + h.head_len for h in u.hunks) for u in units}
    return sorted(units, key=lambda u: (u.inert, -u.score, -size[id(u)], u.label))
