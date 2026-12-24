"""Lens contracts for state-machine display/canonical codecs.

Every lens is a declaration in ``lenses.json``, composed from the closed set in
:mod:`micyte.core.datum_ops.lens_transforms`; ``DEFAULT_DATUM_LENS_REGISTRY.lens_by_id`` hands one out.
"""

from .base import Lens
from .declared import (
    DeclaredLens,
    LensDeclarationError,
    declarations_document,
    declared_lenses,
    lens_of,
    lenses_of,
)
from .registry import (
    DEFAULT_DATUM_LENS_REGISTRY,
    DatumLensRegistry,
    LensResolution,
    resolve_datum_lens,
)

__all__ = [
    "DEFAULT_DATUM_LENS_REGISTRY",
    "DatumLensRegistry",
    "DeclaredLens",
    "Lens",
    "LensDeclarationError",
    "LensResolution",
    "declarations_document",
    "declared_lenses",
    "lens_of",
    "lenses_of",
    "resolve_datum_lens",
]
