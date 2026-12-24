from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Lens(ABC):
    """Stateless codec overlay for display/canonical transforms.

    The contract every lens meets. The lenses themselves are declarations
    (``lenses.json``), run by :class:`.declared.DeclaredLens`; there is no class per lens.
    """

    lens_id = "lens"

    @abstractmethod
    def decode(self, canonical_value: Any) -> Any:
        raise NotImplementedError

    @abstractmethod
    def encode(self, display_value: Any) -> Any:
        raise NotImplementedError

    def validate_display(self, display_value: Any) -> tuple[str, ...]:
        del display_value
        return ()
