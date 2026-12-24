"""The Rust core, when it is installed, and the rule that keeps the reference in charge.

``micyte_native`` (built from ``native/`` in this repository) implements the functions of
``document_codec`` and ``transport`` that carry the bits, held to the same vectors
(``docs/standards/mss/vectors/``). This module decides once per process whether to use it:

- ``MICYTE_MSS_NATIVE=0`` keeps the reference. Rolling the core back is a restart, never a
  redeploy.
- The module must implement this format line and carry this package's own version: a
  wheel left behind by another release is ignored, not trusted.
- It must offer every function the package calls (``REQUIRED``). A build of this version from
  before one of them existed is ignored whole; it is never half used, with each missing call
  counted as a decline.

Whatever the core declines goes to the reference, which answers or raises exactly as it
always has. The core declines what it refuses and what it does not represent
(``native/README.md`` lists both), and the package also hands the reference anything the
binding could not convert. So the core only ever returns a result the reference would
return; ``micyte/tests/unit/test_the_native_codec_agrees_with_the_reference.py`` and the
store sweep check that it does.
"""

from __future__ import annotations

import os
from typing import Any

from micyte import __version__

#: The MSS format line the reference implements.
FORMAT_LINE = 4

#: The functions the package calls on the core. The packed ones carry a store's bytes without
#: spelling the stream as text (2026-11-26).
REQUIRED = ("encode_rows", "decode_rows", "encode_document", "decode_document",
            "encode_rows_packed", "decode_rows_packed", "packed_hash")


def _load() -> tuple[Any, str]:
    if os.environ.get("MICYTE_MSS_NATIVE", "").strip() == "0":
        return None, "off: MICYTE_MSS_NATIVE=0"
    try:
        import micyte_native
    except ImportError:
        return None, "not installed"
    format_line = getattr(micyte_native, "FORMAT_VERSION", None)
    if format_line != FORMAT_LINE:
        return None, f"ignored: implements format {format_line}, not {FORMAT_LINE}"
    version = getattr(micyte_native, "__version__", None)
    if version != __version__:
        return None, f"ignored: version {version} is not this package's {__version__}"
    missing = [name for name in REQUIRED if not callable(getattr(micyte_native, name, None))]
    if missing:
        return None, f"ignored: an older build, without {', '.join(missing)}"
    return micyte_native, "on"


#: The core, or ``None`` when the reference does all the work; and why.
NATIVE, REASON = _load()

#: What sends a call to the reference: the core's own refusal and the conversion errors a
#: value the binding cannot read raises (the reference then raises its own, or answers).
DECLINED: tuple[type[BaseException], ...] = (
    (NATIVE.Declined, TypeError, ValueError, OverflowError, AttributeError) if NATIVE else ()
)

_declined = 0


def note_declined() -> None:
    """Counts a call the core handed to the reference."""
    global _declined
    _declined += 1


def status() -> dict[str, Any]:
    """What a health check reports: whether the core is in use, its version, the source it
    was built from, and how many calls it has handed to the reference in this process.

    ``source`` is the git tree of ``native/`` the build was made from (empty when its builder
    did not say). Two commits of one release share a version, so a host that builds the core
    beside a checkout compares the source, not the version, to know the core is that
    checkout's."""
    return {
        "active": NATIVE is not None,
        "version": getattr(NATIVE, "__version__", None),
        "source": getattr(NATIVE, "SOURCE", None),
        "reason": REASON,
        "declined": _declined,
    }


__all__ = ["DECLINED", "FORMAT_LINE", "NATIVE", "REASON", "REQUIRED", "note_declined", "status"]
