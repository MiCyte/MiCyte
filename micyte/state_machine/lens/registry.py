from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .base import Lens
from .declared import DeclaredLens, declared_lenses


def _as_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


@dataclass(frozen=True)
class LensResolution:
    lens: Lens
    matched_on: str
    token: str

    @property
    def lens_id(self) -> str:
        return _as_text(getattr(self.lens, "lens_id", "")) or "identity"


class DatumLensRegistry:
    """Resolve a bounded presentation lens for recognized datum families/kinds.

    Built from declarations (``lenses.json``, :mod:`.declared`): each lens's ``bindings``
    fill the three maps, so binding a lens is a line in its declaration, not an edit here.
    """

    def __init__(self, lenses: tuple[DeclaredLens, ...] | None = None) -> None:
        self._lenses = declared_lenses() if lenses is None else lenses
        self._by_lens_id: dict[str, Lens] = {lens.lens_id: lens for lens in self._lenses}
        self._family_lenses = self._bound("families")
        self._overlay_lenses = self._bound("overlays")
        self._value_kind_lenses = self._bound("value_kinds")
        self._default_lens = next(lens for lens in self._lenses if lens.fallback)
        self._always_on = frozenset(lens.lens_id for lens in self._lenses if lens.always_on)

    def _bound(self, kind: str) -> dict[str, Lens]:
        return {token: lens for lens in self._lenses for token in lens.bindings[kind]}

    def lens_by_id(self, lens_id: object) -> Lens | None:
        return self._by_lens_id.get(_as_text(lens_id))

    def catalog(self) -> list[dict[str, Any]]:
        """Every lens an instance may turn off, and what binds to each: the Utilities ->
        Lenses management surface. A lens declared ``always_on`` (the passthrough, the label
        words) is not offered: turning it off would change nothing it draws."""
        return [
            {
                "lens_id": lens.lens_id,
                "label": lens.label,
                "description": lens.description,
                "bindings": {kind: sorted(lens.bindings[kind])
                             for kind in ("families", "value_kinds", "overlays")},
            }
            for lens in sorted(self._lenses, key=lambda item: item.lens_id)
            if not lens.always_on
        ]

    def resolve(
        self,
        *,
        recognized_family: object = "",
        primary_value_kind: object = "",
        overlay_kind: object = "",
        flag_lens_id: object = "",
        enabled_lens_ids: object = None,
    ) -> LensResolution:
        resolution = self._resolve_binding(
            recognized_family=recognized_family,
            primary_value_kind=primary_value_kind,
            overlay_kind=overlay_kind,
            flag_lens_id=flag_lens_id,
        )
        # Control-Panel toggle: a lens the operator turned OFF falls back to the
        # passthrough. ``enabled_lens_ids=None`` (the default) means "no policy →
        # everything enabled". A lens declared ``always_on`` is never turned off.
        if enabled_lens_ids is not None:
            enabled = {_as_text(item) for item in enabled_lens_ids}
            if resolution.lens_id not in self._always_on and resolution.lens_id not in enabled:
                return LensResolution(lens=self._default_lens, matched_on="lens_disabled", token=resolution.lens_id)
        return resolution

    def _resolve_binding(
        self,
        *,
        recognized_family: object,
        primary_value_kind: object,
        overlay_kind: object,
        flag_lens_id: object,
    ) -> LensResolution:
        # Highest precedence: a hyphae-flag explicitly bound a lens to this datum
        # (by its canonical hyphae value). Falls through to the family/value-kind
        # resolution below when unset or unknown — so an empty flag registry is
        # fully behavior-preserving.
        flag_lens_token = _as_text(flag_lens_id)
        if flag_lens_token:
            flag_lens = self._by_lens_id.get(flag_lens_token)
            if flag_lens is not None:
                return LensResolution(lens=flag_lens, matched_on="hyphae_flag", token=flag_lens_token)
        family = _as_text(recognized_family).lower()
        if family in self._family_lenses:
            return LensResolution(lens=self._family_lenses[family], matched_on="family", token=family)
        overlay = _as_text(overlay_kind).lower()
        if overlay in self._overlay_lenses:
            return LensResolution(lens=self._overlay_lenses[overlay], matched_on="overlay", token=overlay)
        value_kind = _as_text(primary_value_kind).lower() or "unknown"
        if value_kind in self._value_kind_lenses:
            return LensResolution(lens=self._value_kind_lenses[value_kind], matched_on="value_kind", token=value_kind)
        return LensResolution(lens=self._default_lens, matched_on="fallback", token="identity")


DEFAULT_DATUM_LENS_REGISTRY = DatumLensRegistry()


def resolve_datum_lens(
    *,
    recognized_family: object = "",
    primary_value_kind: object = "",
    overlay_kind: object = "",
    flag_lens_id: object = "",
    enabled_lens_ids: object = None,
) -> LensResolution:
    return DEFAULT_DATUM_LENS_REGISTRY.resolve(
        recognized_family=recognized_family,
        primary_value_kind=primary_value_kind,
        overlay_kind=overlay_kind,
        flag_lens_id=flag_lens_id,
        enabled_lens_ids=enabled_lens_ids,
    )


__all__ = ["DEFAULT_DATUM_LENS_REGISTRY", "DatumLensRegistry", "LensResolution", "resolve_datum_lens"]
