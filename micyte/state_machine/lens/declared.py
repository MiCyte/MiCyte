"""A lens built from a declaration: no class per lens.

``lenses.json`` beside this file declares every lens the shell runs. Each names steps from
the closed set in :mod:`micyte.core.datum_ops.lens_transforms`, and ``lenses_of`` refuses, by
name, a step or check outside that set, a lens declared twice, a binding two lenses claim,
and a set with no fallback or two. A new lens is a new entry in the file; nothing here, and
nothing in the registry, changes for it.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from micyte.core.datum_ops import lens_transforms as lt

from .base import Lens

DECLARATIONS_FILE = Path(__file__).with_name("lenses.json")
DECLARATIONS_SCHEMA = "micyte.lens.declarations.v1"
BINDING_KINDS = ("families", "overlays", "value_kinds")


class LensDeclarationError(ValueError):
    """A declaration the closed set cannot run, or a set the registry cannot bind."""


@dataclass(frozen=True, eq=False, kw_only=True)
class DeclaredLens(Lens):
    """One declaration, run. Stateless: the registry keeps one instance per lens id."""

    lens_id: str
    label: str
    description: str
    decode_steps: tuple[Any, ...] = ()
    encode_steps: tuple[Any, ...] = ()
    validate_steps: tuple[Any, ...] = ()
    checks: tuple[Mapping[str, str], ...] = ()
    bindings: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    always_on: bool = False
    fallback: bool = False
    presents: str = "as_read"

    def decode(self, canonical_value: Any) -> Any:
        return lt.run(self.decode_steps, canonical_value)

    def encode(self, display_value: Any) -> Any:
        return lt.run(self.encode_steps, display_value)

    def validate_display(self, display_value: Any) -> tuple[str, ...]:
        if not self.checks:
            return ()
        return lt.first_issue(self.checks, lt.run(self.validate_steps, display_value))

    def reads_as(self, shown: Any) -> str:
        """``"number"`` or ``"nominal"``: what this lens's display ``shown`` reads as."""
        return lt.reads_as(self.presents, shown)


def _steps(lens_id: str, where: str, steps: object) -> tuple[Any, ...]:
    if not isinstance(steps, list):
        raise LensDeclarationError(f"lens {lens_id!r}: {where} must be a list of steps")
    out: list[Any] = []
    for step in steps:
        if isinstance(step, str) and step in lt.TRANSFORMS and step not in lt.TAKES_PARAMETER:
            out.append(step)
        elif (isinstance(step, list) and len(step) == 2 and step[0] in lt.TAKES_PARAMETER
              and isinstance(step[1], str)):
            out.append((step[0], step[1]))
        else:
            raise LensDeclarationError(
                f"lens {lens_id!r}: {where} names {step!r}, which is not a step of the closed set "
                f"({', '.join(sorted(lt.TRANSFORMS))}); a step that takes a parameter is "
                f"written [name, parameter]")
    return tuple(out)


def _checks(lens_id: str, checks: object) -> tuple[Mapping[str, str], ...]:
    if not isinstance(checks, list):
        raise LensDeclarationError(f"lens {lens_id!r}: validate.checks must be a list")
    out: list[Mapping[str, str]] = []
    for check in checks:
        name = check.get("check") if isinstance(check, dict) else None
        if name not in lt.CHECKS:
            raise LensDeclarationError(
                f"lens {lens_id!r}: validate names the check {name!r}, which is not one of "
                f"{', '.join(sorted(lt.CHECKS))}")
        if not str(check.get("issue") or "").strip():
            raise LensDeclarationError(f"lens {lens_id!r}: the check {name!r} names no issue code")
        if (name in lt.CHECK_TAKES_PARAMETER) != ("value" in check):
            raise LensDeclarationError(
                f"lens {lens_id!r}: the check {name!r} "
                + ("needs a value" if name in lt.CHECK_TAKES_PARAMETER else "takes no value"))
        out.append({key: str(check[key]) for key in ("check", "issue", "value") if key in check})
    return tuple(out)


def lens_of(declaration: Mapping[str, Any]) -> DeclaredLens:
    """One declaration as a lens, or the refusal naming what it cannot run."""
    lens_id = str(declaration.get("lens_id") or "").strip()
    if not lens_id or lens_id != lens_id.lower():
        raise LensDeclarationError(f"a lens declares the id {lens_id!r}; an id is lower case and not empty")
    validate = declaration.get("validate") or {"steps": [], "checks": []}
    raw_bindings = declaration.get("bindings") or {}
    presents = declaration.get("presents", "as_read")
    if presents not in lt.PRESENTS:
        raise LensDeclarationError(f"lens {lens_id!r}: presents {presents!r}; a lens presents "
                                   f"{', '.join(lt.PRESENTS)}")
    unknown = set(raw_bindings) - set(BINDING_KINDS)
    if unknown:
        raise LensDeclarationError(f"lens {lens_id!r}: bindings name {sorted(unknown)}; "
                                   f"a lens binds by {', '.join(BINDING_KINDS)}")
    return DeclaredLens(
        lens_id=lens_id,
        label=str(declaration.get("label") or lens_id),
        description=str(declaration.get("description") or ""),
        decode_steps=_steps(lens_id, "decode", declaration.get("decode", [])),
        encode_steps=_steps(lens_id, "encode", declaration.get("encode", [])),
        validate_steps=_steps(lens_id, "validate.steps", validate.get("steps", [])),
        checks=_checks(lens_id, validate.get("checks", [])),
        bindings={kind: tuple(str(token).strip().lower() for token in raw_bindings.get(kind, ()))
                  for kind in BINDING_KINDS},
        always_on=bool(declaration.get("always_on")),
        fallback=bool(declaration.get("fallback")),
        presents=presents,
    )


def lenses_of(document: Mapping[str, Any]) -> tuple[DeclaredLens, ...]:
    """Every declaration in ``document`` as a lens, refusing a set the registry cannot bind."""
    if document.get("schema") != DECLARATIONS_SCHEMA:
        raise LensDeclarationError(f"lens declarations carry the schema {DECLARATIONS_SCHEMA!r}, "
                                   f"not {document.get('schema')!r}")
    lenses = tuple(lens_of(entry) for entry in document.get("lenses") or ())
    seen: dict[str, str] = {}
    for lens in lenses:
        if lens.lens_id in seen:
            raise LensDeclarationError(f"the lens {lens.lens_id!r} is declared twice")
        seen[lens.lens_id] = lens.lens_id
    claimed: dict[tuple[str, str], str] = {}
    for lens in lenses:
        for kind in BINDING_KINDS:
            for token in lens.bindings[kind]:
                if (kind, token) in claimed:
                    raise LensDeclarationError(
                        f"{kind} {token!r} is bound to both {claimed[(kind, token)]!r} and "
                        f"{lens.lens_id!r}; a datum resolves to one lens")
                claimed[(kind, token)] = lens.lens_id
    fallbacks = [lens.lens_id for lens in lenses if lens.fallback]
    if len(fallbacks) != 1:
        raise LensDeclarationError(f"a lens set has exactly one fallback; this one has {fallbacks}")
    return lenses


@lru_cache(maxsize=1)
def declared_lenses() -> tuple[DeclaredLens, ...]:
    """The package's own declarations (``lenses.json``)."""
    return lenses_of(json.loads(DECLARATIONS_FILE.read_text(encoding="utf-8")))


def declarations_document() -> dict[str, Any]:
    """``lenses.json`` as data, for a runner elsewhere (the browser's) to carry."""
    return json.loads(DECLARATIONS_FILE.read_text(encoding="utf-8"))


__all__ = ["DECLARATIONS_FILE", "DeclaredLens", "LensDeclarationError", "declarations_document",
           "declared_lenses", "lens_of", "lenses_of"]


