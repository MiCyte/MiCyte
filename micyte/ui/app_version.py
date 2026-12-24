"""An app's one version file, ``app.json`` (2026-11-26).

The operator, 2026-11-26: every app carries "some kind of versioning method using a single
file" — the hash of the datum-document archetypes it is built against, "the UI surface it's
made for and the version made for its use", and "the version of the MSS engine an app version
is developed for". And: "The main thing likely to change more frequently is the datum doc
resources as the convention is better developed."

So the archetypes are pinned ONE BY ONE, each by the content hash its document's id already
carries (the same pin a package's document requirement holds, ``_archetypes.lock.json``). An
app is refused where an archetype it reads or writes differs; a change to an archetype it never
touches does not stop it. The library's digest is carried too, as the one hash a catalogue or
a contract can compare to say "there is a newer library than this app was built against", and
it never refuses on its own.

    {
      "schema": "micyte.app.v1",
      "app_id": "board",
      "version": "1.2.0",
      "archetypes": {"natural_entity": "<document hash>"},
      "archetype_library": "<library_digest of the library it was built against>",
      "ui_surface": "mycite.v2.portal.runtime.envelope.v1",
      "engine": "0.7"
    }

``engine`` is the engine's ``major.minor``: below 1.0 a minor version may break what an app
relies on, so an app built for 0.6 opens on any 0.6.x and on nothing else.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA = "micyte.app.v1"
VERSION_FILE = "app.json"
_ENGINE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
_HASH = re.compile(r"[0-9a-f]{64}")


class AppVersionError(ValueError):
    """A version file that cannot be read, named with the reason."""


@dataclass(frozen=True)
class AppVersion:
    app_id: str
    version: str
    ui_surface: str
    engine: str
    archetypes: Mapping[str, str] = field(default_factory=dict)
    archetype_library: str = ""


def library_digest(pins: Mapping[str, str]) -> str:
    """One hash for a whole archetype library: sha256 over its ``name:hash`` lines, sorted."""
    lines = "\n".join(f"{name}:{pins[name]}" for name in sorted(pins))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def engine_line(version: str) -> str:
    """``major.minor`` of an engine version (``"0.6.0"`` -> ``"0.6"``); ``""`` when unreadable."""
    match = _ENGINE.match(str(version or ""))
    return f"{match.group(1)}.{match.group(2)}" if match else ""


def parse_app_version(payload: object) -> AppVersion:
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        raise AppVersionError(f"not a {SCHEMA} file")
    text = {k: str(payload.get(k) or "").strip() for k in ("app_id", "version", "ui_surface",
                                                         "engine", "archetype_library")}
    for name in ("app_id", "version", "ui_surface", "engine"):
        if not text[name]:
            raise AppVersionError(f"names no {name}")
    if not _ENGINE.fullmatch(text["engine"]):
        raise AppVersionError(f"engine {text['engine']!r} is not major.minor")
    if text["archetype_library"] and not _HASH.fullmatch(text["archetype_library"]):
        raise AppVersionError("archetype_library is not a sha256")
    pins = payload.get("archetypes") or {}
    if not isinstance(pins, dict):
        raise AppVersionError("archetypes is not {name: hash}")
    archetypes = {}
    for name, digest in pins.items():
        if not str(name).strip() or not _HASH.fullmatch(str(digest or "")):
            raise AppVersionError(f"archetype {name!r} is not pinned by a document hash")
        archetypes[str(name)] = str(digest)
    return AppVersion(app_id=text["app_id"], version=text["version"],
                      ui_surface=text["ui_surface"], engine=text["engine"],
                      archetypes=archetypes, archetype_library=text["archetype_library"])


def read_app_version(directory: str | Path) -> AppVersion:
    path = Path(directory) / VERSION_FILE
    if not path.is_file():
        raise AppVersionError(f"has no {VERSION_FILE}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AppVersionError(f"{VERSION_FILE} is not JSON ({exc})") from exc
    return parse_app_version(payload)


def version_refusals(app: AppVersion, *, held_archetypes: Mapping[str, str], ui_surfaces: tuple[str, ...],
                     engine: str) -> list[str]:
    """Why this host cannot open ``app``, one sentence per difference; empty when it can."""
    out = []
    for name, expected in sorted(app.archetypes.items()):
        held = str(held_archetypes.get(name) or "")
        if not held:
            out.append(f"it reads archetype {name!r}, which this library does not hold")
        elif held != expected:
            out.append(f"archetype {name!r} is {held[:12]}… here and the app was built against "
                       f"{expected[:12]}…")
    if app.ui_surface not in ui_surfaces:
        out.append(f"it is made for the {app.ui_surface!r} surface, which this host does not serve")
    if engine_line(engine) != app.engine:
        out.append(f"it is developed for engine {app.engine} and this host runs {engine or 'an unknown engine'}")
    return out


def library_moved(app: AppVersion, held_archetypes: Mapping[str, str]) -> bool:
    """Whether the library differs from the one the app was built against — a notice that a
    newer version may exist, never a refusal."""
    return bool(app.archetype_library) and app.archetype_library != library_digest(held_archetypes)


__all__ = ["SCHEMA", "VERSION_FILE", "AppVersion", "AppVersionError", "engine_line", "library_digest",
           "library_moved", "parse_app_version", "read_app_version", "version_refusals"]
