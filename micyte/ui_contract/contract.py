"""The contract's machinery: a declared kind, the registry, the validator, the page.

The declarations themselves are :mod:`micyte.ui_contract.kinds` (the package's) and whatever
a host adds with :func:`declare`. Pure: no store, no Flask, no file is read but the page this
module writes when asked to.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

#: How the browser comes to draw a kind.
#:
#: ``registry``  a renderer registered under the kind's name
#:               (``window.__MYCITE_V2_CONTAINER_RENDERERS[name]``);
#: ``parent``    drawn by the renderer of the payload that holds it, never on its own;
#: ``none``      not drawn: the shell shows the payload's ``reason`` or ``error`` instead.
DRAWN_BY = ("registry", "parent", "none")

#: Every payload carries these two, whatever its kind.
ENVELOPE = ("container", "schema")


@dataclass(frozen=True)
class Kind:
    """One container kind: what the browser draws, and every key a payload of it may carry.

    ``keys`` maps each key to one sentence saying what its value is. ``required`` names the
    keys every payload of this kind carries (beyond :data:`ENVELOPE`). ``unwritten`` names
    keys a renderer still reads that no builder writes today, so a second renderer knows to
    expect them absent. ``owner`` is who declared it: ``micyte`` for the package, a host's
    name for a kind only that host builds."""

    name: str
    summary: str
    keys: Mapping[str, str]
    required: frozenset[str] = frozenset()
    drawn_by: str = "registry"
    drawn_by_note: str = ""
    unwritten: Mapping[str, str] = field(default_factory=dict)
    owner: str = "micyte"

    def __post_init__(self) -> None:
        if self.drawn_by not in DRAWN_BY:
            raise ValueError(f"{self.name}: drawn_by {self.drawn_by!r} is not one of {DRAWN_BY}")
        if self.drawn_by != "registry" and not self.drawn_by_note:
            raise ValueError(f"{self.name}: a kind not drawn by its own renderer says what does")
        missing = set(self.required) - set(self.keys) - set(COMMON)
        if missing:
            raise ValueError(f"{self.name}: required keys {sorted(missing)} are not declared")
        both = set(self.keys) & set(self.unwritten)
        if both:
            raise ValueError(f"{self.name}: {sorted(both)} cannot be both written and unwritten")
        shadow = set(self.keys) & set(COMMON)
        if shadow:
            raise ValueError(f"{self.name}: {sorted(shadow)} are common keys; declare them once")

    def allows(self, key: str) -> bool:
        return key in COMMON or key in self.keys or key in self.unwritten


#: Keys that mean the same thing in every kind, declared once. Filled by ``kinds``.
COMMON: dict[str, str] = {}

_KINDS: dict[str, Kind] = {}


def declare(*kinds: Kind) -> None:
    """Add kinds to the contract. A name may be declared once: a host that needs a kind the
    package declares uses it as declared, and a second declaration is refused rather than
    allowed to say something different about the same payload."""
    for kind in kinds:
        held = _KINDS.get(kind.name)
        if held is not None and held != kind:
            raise ValueError(f"container kind {kind.name!r} is already declared by {held.owner}")
        _KINDS[kind.name] = kind


def declared() -> Mapping[str, Kind]:
    """Every declared kind, by name: the package's (loaded with the package) and every host's
    that has been imported."""
    return MappingProxyType(dict(_KINDS))


def payloads_in(value: Any, path: str = "$") -> Iterator[tuple[str, dict[str, Any]]]:
    """``(path, payload)`` for every object under ``value`` that names a container: the
    payload itself and the ones it holds (a composite's panes, a tabbed's tabs)."""
    if isinstance(value, dict):
        if isinstance(value.get("container"), str):
            yield path, value
        for key, item in value.items():
            yield from payloads_in(item, f"{path}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from payloads_in(item, f"{path}[{i}]")


def problems(value: Any, *, kinds: Mapping[str, Kind] | None = None) -> list[str]:
    """What is wrong with ``value`` and every payload inside it, one line each; empty when
    every payload names a declared kind, carries the envelope and its required keys, and
    carries no key its kind does not declare."""
    table = declared() if kinds is None else kinds
    found: list[str] = []
    for path, payload in payloads_in(value):
        name = payload["container"]
        kind = table.get(name)
        if kind is None:
            found.append(f"{path}: container {name!r} is not a declared kind")
            continue
        for key in ENVELOPE:
            if key not in payload:
                found.append(f"{path}: {name} payload has no {key!r}")
        for key in sorted(kind.required - set(payload)):
            found.append(f"{path}: {name} payload is missing required {key!r}")
        for key in sorted(k for k in payload if not kind.allows(k)):
            found.append(f"{path}: {name} payload carries undeclared {key!r}")
    return found


def render_markdown(kinds: Iterable[Kind], *, title: str, intro: str,
                    common: Mapping[str, str] | None = None) -> str:
    """The contract as a page. Generated, never edited: ``python -m micyte.ui_contract``."""
    lines = [f"# {title}", "", intro.strip(), "",
             "<!-- Generated by python -m micyte.ui_contract --write. Do not edit. -->", ""]
    if common:
        lines += ["## Keys every kind may carry", "", "| Key | What it carries |", "|---|---|"]
        lines += [f"| `{k}` | {_cell(v)} |" for k, v in sorted(common.items())]
        lines += ["", "`container` and `schema` are on every payload.", ""]
    ordered = sorted(kinds, key=lambda k: (k.name == "", k.name))
    lines += ["## Kinds", ""]
    lines += [f"- [`{k.name or '(empty)'}`](#{_anchor(k.name)}) — {_cell(k.summary)}" for k in ordered]
    lines.append("")
    for kind in ordered:
        lines += [f"### {kind.name or '(empty)'}", "", kind.summary, ""]
        if kind.drawn_by == "registry":
            lines += [f"Drawn by the renderer registered as `{kind.name}`.", ""]
        else:
            lines += [f"Drawn by: **{kind.drawn_by}** — {kind.drawn_by_note}", ""]
        lines += ["| Key | Required | What it carries |", "|---|---|---|"]
        for key, doc in sorted(kind.keys.items()):
            lines.append(f"| `{key}` | {'yes' if key in kind.required else ''} | {_cell(doc)} |")
        if kind.unwritten:
            lines += ["", "Read by the renderer, written by no builder today:", ""]
            lines += [f"- `{k}` — {_cell(v)}" for k, v in sorted(kind.unwritten.items())]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def _anchor(name: str) -> str:
    return name or "empty"


__all__ = ["COMMON", "DRAWN_BY", "ENVELOPE", "Kind", "declare", "declared", "payloads_in",
           "problems", "render_markdown"]
