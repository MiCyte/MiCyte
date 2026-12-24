"""Find, in source, every place a builder names a container kind and every renderer of one.

The ratchets hold code to the contract by reading it: :func:`builder_sites` parses Python
(nothing is imported or run) and :func:`renderers` reads JavaScript. Both are public so a host
can hold its own trees to the same contract the package's tests hold ``micyte/`` to.

What the Python scan sees: a dict literal with a ``"container"`` key, its value resolved when
it is a string, a module constant (here or imported), ``self.container`` of the enclosing
class, or the viewscope's ``f"viewscope_{container}"``; and the keys that literal writes,
plus ``name["key"] = …`` writes to the variable it was bound to in the same function. What
it cannot see: keys arriving through a ``**spread`` or a helper's return value. A site is
reported with ``spreads=True`` so a reader knows its key list is a lower bound; the published
demo payloads, validated whole, are the check on what spreads carry.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

#: The viewscope draws one of its own containers, prefixed (``micyte/tools/_viewscope.py``).
VIEWSCOPE_EXPR = "f'viewscope_{container}'"


@dataclass(frozen=True)
class BuilderSite:
    path: str                  # relative to the scanned root
    line: int
    kinds: tuple[str, ...]     # the kinds the value can be; empty when it could not be resolved
    expr: str                  # the value's source
    keys: frozenset[str]       # constant keys the literal writes, and later `x["k"] = …` writes
    spreads: bool              # the literal spreads another mapping, so `keys` is a lower bound


@dataclass(frozen=True)
class Renderer:
    kind: str
    path: str
    function: str
    reads: frozenset[str] | None   # payload keys the function's own body reads; None if not found


def _module_strings(tree: ast.Module) -> dict[str, str]:
    out: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for target in targets:
                    if isinstance(target, ast.Name):
                        out[target.id] = node.value.value
    return out


def _upper_strings(tree: ast.Module) -> dict[str, set[str]]:
    """Every UPPER_CASE name bound to a string anywhere in the module (function constants)."""
    out: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) \
                and isinstance(node.value.value, str):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.isupper():
                    out.setdefault(target.id, set()).add(node.value.value)
    return out


def _class_containers(tree: ast.Module) -> dict[str, str]:
    out: dict[str, str] = {}
    for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
        for stmt in cls.body:
            targets = (stmt.targets if isinstance(stmt, ast.Assign)
                       else [stmt.target] if isinstance(stmt, ast.AnnAssign) else [])
            if any(isinstance(t, ast.Name) and t.id == "container" for t in targets) \
                    and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
                out[cls.name] = stmt.value.value
    return out


def _imports(tree: ast.Module, package: str) -> dict[str, str]:
    """``alias -> dotted name`` for every import in the module."""
    out: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out[alias.asname or alias.name.split(".")[0]] = alias.name
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".")
                parts = parts[:len(parts) - node.level + 1]
                base = ".".join(p for p in [*parts, node.module or ""] if p)
            for alias in node.names:
                out[alias.asname or alias.name] = f"{base}.{alias.name}"
    return out


#: The contract's own source declares keys; it builds no payload. And the payload of an app
#: that arrived as a file names the APP's container, which the app's own script draws in the
#: frame and no renderer of the shell does: its contract is ``micyte.app.payload.v1``
#: (``micyte/engine/apps.py``, stated whole in docs/wiki/85-writing-an-app.md).
NOT_BUILDERS = ("micyte/ui_contract/", "micyte/engine/apps.py")


def builder_sites(root: Path, trees: Iterable[str], *,
                  viewscope_containers: Iterable[str] = (),
                  skip: Iterable[str] = NOT_BUILDERS) -> list[BuilderSite]:
    """Every dict literal under ``root/<tree>`` (tests and ``skip`` excluded) that names a
    container."""
    skipped = tuple(skip)
    files = [path for tree in trees for path in sorted((root / tree).rglob("*.py"))
             if "tests" not in path.relative_to(root).parts
             and not str(path.relative_to(root)).startswith(skipped)]
    parsed = {path: ast.parse(path.read_text(encoding="utf-8")) for path in files}
    strings = {path: _module_strings(tree) for path, tree in parsed.items()}
    by_module = {".".join(path.relative_to(root).with_suffix("").parts): strings[path]
                 for path in files}
    viewscope = tuple(f"viewscope_{c}" for c in viewscope_containers)
    sites: list[BuilderSite] = []
    for path, tree in parsed.items():
        package = ".".join(path.relative_to(root).with_suffix("").parts[:-1])
        imports, classes, upper = _imports(tree, package), _class_containers(tree), _upper_strings(tree)
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            at = [i for i, k in enumerate(node.keys)
                  if isinstance(k, ast.Constant) and k.value == "container"]
            if not at:
                continue
            value = node.values[at[0]]
            kinds = _resolve(value, node, parents, strings[path], upper, imports, classes,
                             by_module, viewscope)
            keys = {k.value for k in node.keys if isinstance(k, ast.Constant)
                    and isinstance(k.value, str)}
            keys |= _later_writes(node, parents)
            sites.append(BuilderSite(str(path.relative_to(root)), node.lineno, kinds,
                                     ast.unparse(value), frozenset(keys),
                                     any(k is None for k in node.keys)))
    return sites


def _resolve(value, node, parents, strings, upper, imports, classes, by_module,
             viewscope) -> tuple[str, ...]:
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return (value.value,)
    if isinstance(value, ast.Name):
        if value.id in strings:
            return (strings[value.id],)
        if value.id in upper:
            return tuple(sorted(upper[value.id]))
        module, _, name = imports.get(value.id, "").rpartition(".")
        if name in by_module.get(module, {}):
            return (by_module[module][name],)
    if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Name):
        if value.value.id in ("self", "cls"):
            up = node
            while up in parents and not isinstance(up, ast.ClassDef):
                up = parents[up]
            if isinstance(up, ast.ClassDef) and up.name in classes:
                return (classes[up.name],)
        elif value.attr in by_module.get(imports.get(value.value.id, ""), {}):
            return (by_module[imports[value.value.id]][value.attr],)
    if isinstance(value, ast.JoinedStr) and ast.unparse(value) == VIEWSCOPE_EXPR:
        return viewscope
    return ()


def _later_writes(node: ast.Dict, parents: dict) -> set[str]:
    """Keys written as ``name["key"] = …`` to the variable the literal is bound to, in the
    same function."""
    bound = parents.get(node)
    if not (isinstance(bound, ast.Assign) and len(bound.targets) == 1
            and isinstance(bound.targets[0], ast.Name)):
        return set()
    name, scope = bound.targets[0].id, bound
    while scope in parents and not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
        scope = parents[scope]
    found: set[str] = set()
    for sub in ast.walk(scope):
        if isinstance(sub, ast.Assign):
            for target in sub.targets:
                if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) \
                        and target.value.id == name and isinstance(target.slice, ast.Constant) \
                        and isinstance(target.slice.value, str):
                    found.add(target.slice.value)
    return found


_REGISTRATION = re.compile(
    r'CONTAINER_RENDERERS(?:\["([a-z_]+)"\]|\.([a-z_]+))\s*=\s*([A-Za-z_$][\w$]*)')


def renderers(paths: Iterable[Path], *, root: Path | None = None) -> list[Renderer]:
    """Every ``window.__MYCITE_V2_CONTAINER_RENDERERS[kind] = fn`` registration, with the
    payload keys ``fn`` reads (``payload.key`` or ``payload["key"]`` on its first parameter,
    and in the same-file helpers it hands the payload to). A key read off a value pulled out
    of the payload, or by a helper in another file, is not seen: ``reads`` is a lower bound."""
    found: list[Renderer] = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        shown = str(path.relative_to(root)) if root else path.name
        for match in _REGISTRATION.finditer(text):
            kind, function = match.group(1) or match.group(2), match.group(3)
            if function == "function":  # registered inline: `… = function (payload) {`
                head = re.compile(r"function\s*[\w$]*\s*\(\s*([\w$]+)").match(
                    text, match.start(3))
                function = f"(inline at line {text.count(chr(10), 0, match.start()) + 1})"
            else:
                head = _definition(text, function, match.start())
            found.append(Renderer(kind, shown, function, _reads(text, head)))
    return found


def _reads(text: str, head: re.Match[str] | None, *, depth: int = 4,
           seen: set[str] | None = None) -> frozenset[str] | None:
    """Keys read off the payload: in this body, and in every same-file function this body
    hands the payload to as its FIRST argument (``markup(payload)``, ``draw(payload || {})``),
    ``depth`` calls deep."""
    if not head:
        return None
    param, start = head.group(1), text.index("{", head.end())
    body = text[start:_close(text, start)]
    # `var p = payload || {};` — the payload under a second name.
    names = {param} | set(re.findall(r"(?:var|let|const)\s+([\w$]+)\s*=\s*" + re.escape(param)
                                     + r"\s*(?:\|\|\s*\{\s*\})?\s*;", body))
    keys: set[str] = set()
    handed: set[str] = set()
    for name in names:
        keys |= set(re.findall(r"(?<![\w$.])" + re.escape(name) + r"\.([A-Za-z_]\w*)", body))
        keys |= set(re.findall(r"(?<![\w$.])" + re.escape(name) + r'\["([A-Za-z_]\w*)"\]', body))
        handed |= set(re.findall(r"\b([A-Za-z_$][\w$]*)\(\s*" + re.escape(name)
                                 + r"\s*(?:\|\|\s*\{\s*\})?\s*[,)]", body))
    seen = set() if seen is None else seen
    if depth:
        for callee in sorted(handed - seen):
            seen.add(callee)
            inner = _definition(text, callee, start)
            keys |= _reads(text, inner, depth=depth - 1, seen=seen) or set()
    return frozenset(keys)


def _definition(text: str, name: str, near: int) -> re.Match[str] | None:
    """``function name(first`` — the definition nearest before ``near``, else the first after.
    One file holds several closures, and two of them may each define a function of one name
    (the workbench file has two ``renderNotes``); the one in scope is the one that precedes."""
    found = list(re.finditer(r"function\s+" + re.escape(name) + r"\s*\(\s*([\w$]+)", text))
    before = [m for m in found if m.start() < near]
    return before[-1] if before else (found[0] if found else None)


def _close(text: str, start: int) -> int:
    depth = 0
    for end in range(start, len(text)):
        if text[end] == "{":
            depth += 1
        elif text[end] == "}":
            depth -= 1
            if depth == 0:
                return end
    return len(text)


__all__ = ["BuilderSite", "Renderer", "builder_sites", "renderers"]
