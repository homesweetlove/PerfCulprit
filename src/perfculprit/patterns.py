"""Static explanations for changes that measurement has already implicated.

A pattern alone never raises an alarm.  Each check looks at the changed lines of one function and
fires only if the same pattern was not in the base version, so the hint describes what the change
introduced.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Iterator

from perfculprit.pyindex import SourceIndex

_LOOPS = (ast.For, ast.AsyncFor, ast.While)
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
_CACHES = {"lru_cache", "cache", "cached_property", "cached", "memoize"}
_IO = {"open", "read_text", "read_bytes", "urlopen", "execute", "check_output", "Popen"}
_IO_OWNERS = {"requests", "httpx", "subprocess", "session", "cursor"}


def _name(node: ast.AST) -> str:
    if isinstance(node, ast.Call):
        return _name(node.func)
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _owner(call: ast.Call) -> str:
    return _name(call.func.value) if isinstance(call.func, ast.Attribute) else ""


def _in_loops(node: ast.AST, depth: int = 0) -> Iterator[tuple[ast.AST, int]]:
    """Every node with the number of loops that repeat it.  A loop's iterable runs only once."""
    yield node, depth
    if isinstance(node, _LOOPS):
        for name, value in ast.iter_fields(node):
            inner = depth + (name in ("body", "test"))
            for child in value if isinstance(value, list) else [value]:
                if isinstance(child, ast.AST):
                    yield from _in_loops(child, inner)
    elif isinstance(node, _COMPREHENSIONS):
        for i, gen in enumerate(node.generators):
            yield from _in_loops(gen.iter, depth + i)
            for condition in gen.ifs:
                yield from _in_loops(condition, depth + i + 1)
        inner = depth + len(node.generators)
        for field in ("elt", "key", "value"):
            child = getattr(node, field, None)
            if child is not None:
                yield from _in_loops(child, inner)
    else:
        for child in ast.iter_child_nodes(node):
            yield from _in_loops(child, depth)


def _known_lists(function: ast.AST) -> set[str]:
    """Names that are certainly lists here; a name also bound to something else is left out."""
    lists: set[str] = set()
    other: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        elif isinstance(node, ast.arg) and node.annotation is not None:
            if ast.unparse(node.annotation).lower().startswith(("list", "typing.list", "sequence")):
                lists.add(node.arg)
            continue
        else:
            continue
        is_list = isinstance(value, (ast.List, ast.ListComp)) or (
            isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in ("list", "sorted")
        )
        for target in targets:
            if isinstance(target, ast.Name):
                (lists if is_list else other).add(target.id)
    return lists - other


def _findings(node: ast.AST) -> Iterator[tuple[str, int]]:
    lists = _known_lists(node)
    for item, depth in _in_loops(node):
        line = getattr(item, "lineno", 0)
        if isinstance(item, ast.Compare) and depth:
            for op, right in zip(item.ops, item.comparators):
                if isinstance(op, (ast.In, ast.NotIn)) and (
                    (isinstance(right, ast.Name) and right.id in lists) or isinstance(right, (ast.List, ast.ListComp))
                ):
                    if not (isinstance(right, ast.List) and len(right.elts) < 10):
                        yield "list_membership_in_loop", line
        elif isinstance(item, (*_LOOPS, *_COMPREHENSIONS)) and depth:
            yield "nested_loop", line
        elif isinstance(item, ast.Call):
            name, owner = _name(item), _owner(item)
            if name == "sleep":
                yield "sleep", line
            if name in ("pop", "insert") and item.args and isinstance(item.args[0], ast.Constant) and item.args[0].value == 0:
                if not (name == "insert" and len(item.args) != 2):
                    yield "list_front_mutation", line
            if not depth:
                if name in ("sum", "any", "all", "max", "min", "join") and item.args and isinstance(item.args[0], ast.ListComp):
                    yield "materialised_list", line
                if name in ("readlines", "fetchall"):
                    yield "materialised_list", line
                continue
            if name in ("index", "count") and isinstance(item.func, ast.Attribute) and owner in lists:
                yield "list_membership_in_loop", line
            if name == "compile" and owner in ("re", "regex"):
                yield "regex_compile_in_loop", line
            if name in _IO or owner in _IO_OWNERS:
                yield "io_in_loop", line
            if name in ("deepcopy", "copy"):
                yield "copy_in_loop", line
            if name in ("sorted", "sort"):
                yield "sort_in_loop", line
            if name in ("iterrows", "concat"):
                yield "dataframe_row_loop", line
        elif isinstance(item, ast.Assign) and depth and isinstance(item.value, ast.BinOp) and isinstance(item.value.op, ast.Add):
            target = item.targets[0]
            if isinstance(target, ast.Name) and isinstance(item.value.left, ast.Name) and item.value.left.id == target.id:
                if isinstance(item.value.right, (ast.List, ast.ListComp, ast.Tuple)):
                    yield "copy_in_loop", line


def _decorators(node: ast.AST) -> dict[str, tuple[int, bool]]:
    """Cache decorators: name -> (line, unbounded)."""
    out = {}
    for item in getattr(node, "decorator_list", []):
        name = _name(item)
        if name in _CACHES:
            unbounded = name == "cache" or (
                isinstance(item, ast.Call)
                and any(k.arg == "maxsize" and isinstance(k.value, ast.Constant) and k.value.value is None for k in item.keywords)
            )
            out[name] = (item.lineno, unbounded)
    return out


def explain(base: SourceIndex, head: SourceIndex, names: tuple[str, ...], changed: set[int]) -> list[tuple[str, int]]:
    """(pattern, head line) pairs that the change introduced into these functions."""
    out: list[tuple[str, int]] = []
    for name in names:
        after, before = head.find(name), base.find(name)
        if after is None:
            continue
        old = Counter(p for p, _ in _findings(before.node)) if before else Counter()
        found = list(_findings(after.node))
        new = Counter(p for p, _ in found)
        out += [(p, line) for p, line in found if new[p] > old[p] and line in changed]
        cached, was = _decorators(after.node), _decorators(before.node) if before else {}
        if was and not cached:
            out.append(("cache_removed", after.start))
        for decorator, (line, unbounded) in cached.items():
            if unbounded and decorator not in was:
                out.append(("unbounded_cache", line))
        module_names = head.assigned_names(1, len(head.lines))
        for node in ast.walk(after.node):
            grows = None
            if isinstance(node, ast.Call) and _name(node) in ("append", "extend", "add", "setdefault"):
                grows = _owner(node)
            elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store):
                grows = _name(node.value)
            if grows in module_names and getattr(node, "lineno", 0) in changed:
                out.append(("global_accumulation", node.lineno))  # type: ignore[attr-defined]
    seen: set[tuple[str, int]] = set()
    return [f for f in out if not (f in seen or seen.add(f))]  # type: ignore[func-returns-value]
