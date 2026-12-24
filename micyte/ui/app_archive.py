"""An app as one file: the zip an entry keeps, and what is read from it (2026-12-12).

A front end the host did not write is drawn in the app frame (:mod:`micyte.ui.app_frame`)
from a directory: its version file (:mod:`micyte.ui.app_version`), one script and at most
one stylesheet. This module is that directory as ONE FILE, so an app can be kept as a
document (a binary artifact, :mod:`micyte.core.datum_ops.artifact`), fetched as one, and
put back into a directory the frame draws.

## What an archive holds, and nothing else

    app.json            the version file, as it is (schema ``micyte.app.v1``)
    declaration.json    what the frame needs (schema ``micyte.app.declaration.v1``, below)
    <script>.js         the one script the declaration names
    <stylesheet>.css    the one stylesheet it names, when it names one

Four members at most, flat names. That is narrow on purpose, as the glyph grammar is: the
frame makes no request (``connect-src 'none'``, ``default-src 'none'``), so it can load
nothing but the two files it is handed inline. Anything else in a zip would be unused or a
mistake, and a reader that quietly accepts what nothing can use is a reader with a branch
nobody tests. A flat name also leaves no path to walk out of the directory by.

    {
      "schema": "micyte.app.declaration.v1",
      "app_id": "board",
      "summary": "One sentence a person reads before taking the app.",
      "containers": ["board_columns"],
      "script": "board.js",
      "stylesheet": "board.css",
      "writes": ["app/create_instance"],
      "records": [{"type": "card", "fields": ["title*", "column | Column"]}]
    }

``records`` are the record types the app keeps, each a name and its field lines; what
they become on a tree, and what the app is then handed and may write, is
:mod:`micyte.engine.apps`. A declaration without them keeps nothing.

``app_id`` is the version file's, and is lower-case words joined by single underscores: it
is kept as a word of a tree's vocabulary, and a tree spells such a word one way.
``containers``, ``script``, ``stylesheet`` and ``writes`` are what
:class:`~micyte.ui.app_frame.FramedExtension` takes, and are judged by its own rules. A declaration says nothing of the app's TITLE or its GLYPH: an entry's title is the
title its file is kept under and its glyph is the drawing its node wears
(:mod:`micyte.engine.marketplace`), each said once, where every other title and glyph is.

## Nothing in an archive is run

The bytes are read, measured, parsed as JSON and as UTF-8 text, and written to files. This
module imports nothing by name, compiles nothing and starts nothing, and the script it
carries is only ever sent to a browser, inside the frame. What a declared ``write`` may do
is the host's write gate's to judge, as it is for every framed app: declaring is not
approving.

## What is refused, each by name (:class:`ArchiveRefused`)

More than :data:`MAX_PACKED` bytes; bytes that are not a zip; more than
:data:`MAX_MEMBERS` members; a member whose name is not flat lower-case
``[a-z][a-z0-9_]*.(json|js|css)`` (so no directory, no ``..``, no absolute path); a name
that appears twice; an encrypted member, a link, or a compression other than stored or
deflate; a member that says it holds more than :data:`MAX_MEMBER`; a member whose bytes
are not the length it says (and no member is unpacked past that limit, whatever it says); a missing or unreadable ``app.json`` or
``declaration.json``; an ``app_id`` the two disagree on; a member the declaration does not
name, or one it names that is not there; a script or stylesheet that is not UTF-8 or that
would end its own inline tag.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
import zlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from .app_frame import FramedExtension, FrameRefused, inline_refusal
from .app_version import VERSION_FILE, AppVersion, AppVersionError, parse_app_version

SCHEMA = "micyte.app.declaration.v1"
DECLARATION_FILE = "declaration.json"

#: The most a zip may be, packed. An app is a script and a stylesheet the frame carries
#: inline in one page, so this is a ceiling on a page, not on an archive format.
MAX_PACKED = 1 << 20
#: The most one member may hold, unpacked.
MAX_MEMBER = 2 << 20
#: The version file, the declaration, one script, one stylesheet.
MAX_MEMBERS = 4
#: The longest a summary may be: one sentence on a card.
MAX_SUMMARY = 280
#: What the app is called where it is listed and at the head of its page, when it says.
MAX_TITLE = 64

_MEMBER = re.compile(r"[a-z][a-z0-9_]{0,63}\.(?:json|js|css)")
_CONTAINER = re.compile(r"[a-z][a-z0-9_]{0,63}")
#: Words joined by single underscores. Narrower than the frame's own rule for an id: a tree
#: labels a node with it, and a tree folds a doubled or trailing underscore away, so two
#: ids that differed only there would be one node.
_APP_ID = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
MAX_APP_ID = 64
_FIELDS = frozenset({"schema", "app_id", "title", "summary", "containers", "script",
                     "stylesheet", "writes", "records"})
#: How many record types a declaration names, how many fields one has, and how long a
#: field's line is. What a line SAYS is read where a tree is (``micyte.engine.apps``).
MAX_RECORD_TYPES = 16
MAX_RECORD_FIELDS = 32
MAX_FIELD_LINE = 120
#: Every member is written with this stamp and this mode, so the same directory packs to the
#: same bytes whenever and wherever it is packed.
_STAMP = (1980, 1, 1, 0, 0, 0)
_MODE = 0o100644 << 16
_LINK = 0o120000
_KIND = 0o170000
_UNIX = 3


class ArchiveRefused(ValueError):
    """Bytes that are not an app's archive, or a directory that cannot be packed as one,
    named with the member and the rule."""


class DeclarationError(ValueError):
    """A declaration that cannot be read, named with the reason."""


@dataclass(frozen=True)
class Declaration:
    app_id: str
    containers: tuple[str, ...]
    script: str
    stylesheet: str = ""
    writes: tuple[str, ...] = ()
    summary: str = ""
    #: The record types the app keeps, each a name and its field lines, as written.
    records: tuple[tuple[str, tuple[str, ...]], ...] = ()
    #: What the app is called; empty for one called by its id.
    title: str = ""

    @property
    def members(self) -> tuple[str, ...]:
        """The names an archive of this app holds, and no other."""
        return tuple(sorted({VERSION_FILE, DECLARATION_FILE, self.script,
                             *([self.stylesheet] if self.stylesheet else [])}))


@dataclass(frozen=True)
class Archive:
    """An archive that was read: what it says, and its files by name."""

    version: AppVersion
    declaration: Declaration
    files: Mapping[str, bytes] = field(repr=False)
    #: sha256 of the zip's own bytes: what a version of the app is known by.
    digest: str = ""
    packed: int = 0


def _texts(payload: Mapping[str, object], key: str) -> tuple[str, ...]:
    value = payload.get(key, [])
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise DeclarationError(f"{key} is not a list of names")
    if len(set(value)) != len(value):
        raise DeclarationError(f"{key} names one thing twice")
    return tuple(value)


def _file(payload: Mapping[str, object], key: str, suffix: str, *, required: bool) -> str:
    value = payload.get(key, "")
    if not isinstance(value, str):
        raise DeclarationError(f"{key} is not a file name")
    if not value and not required:
        return ""
    if not _MEMBER.fullmatch(value) or not value.endswith(suffix):
        raise DeclarationError(f"{key} {value!r} is not a flat lower-case {suffix} file name")
    return value


def _records(payload: Mapping[str, object]) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """The record types a declaration names, as written: bounded and of the right shape.
    Whether a tree would keep each is said by ``micyte.engine.apps.declared``."""
    value = payload.get("records", [])
    if not isinstance(value, list) or len(value) > MAX_RECORD_TYPES:
        raise DeclarationError(f"records is not a list of at most {MAX_RECORD_TYPES} record types")
    out: list[tuple[str, tuple[str, ...]]] = []
    for item in value:
        if not isinstance(item, dict) or set(item) != {"type", "fields"}:
            raise DeclarationError("a record type is written as a type and its fields, and "
                                   "nothing else")
        name, lines = item["type"], item["fields"]
        if not isinstance(name, str) or not _CONTAINER.fullmatch(name):
            raise DeclarationError(f"record type {name!r} is not [a-z][a-z0-9_]*")
        if name in {held for held, _lines in out}:
            raise DeclarationError(f"record type {name!r} is declared twice")
        if (not isinstance(lines, list) or not lines or len(lines) > MAX_RECORD_FIELDS
                or any(not isinstance(line, str) or not line.strip() or not line.isprintable()
                       or len(line) > MAX_FIELD_LINE for line in lines)):
            raise DeclarationError(
                f"record type {name!r} needs 1 to {MAX_RECORD_FIELDS} fields, each one line "
                f"of at most {MAX_FIELD_LINE} characters")
        out.append((name, tuple(lines)))
    return tuple(out)


def parse_declaration(payload: object) -> Declaration:
    """A declaration read from its JSON. Whatever the frame would refuse of it is refused
    here, in the frame's own words, so an app is not kept that could never be drawn."""
    if not isinstance(payload, dict) or payload.get("schema") != SCHEMA:
        raise DeclarationError(f"not a {SCHEMA} file")
    unknown = sorted(set(payload) - _FIELDS)
    if unknown:
        raise DeclarationError(f"says {unknown[0]!r}, which a {SCHEMA} file does not hold")
    app_id = payload.get("app_id", "")
    if not isinstance(app_id, str) or not app_id:
        raise DeclarationError("names no app_id")
    if not _APP_ID.fullmatch(app_id) or len(app_id) > MAX_APP_ID:
        raise DeclarationError(f"app_id {app_id!r} is not lower-case words joined by single "
                               f"underscores, {MAX_APP_ID} characters at most")
    summary = payload.get("summary", "")
    if not isinstance(summary, str) or len(summary) > MAX_SUMMARY or not summary.isprintable():
        raise DeclarationError(f"summary is not one line of at most {MAX_SUMMARY} characters")
    title = payload.get("title", "")
    if not isinstance(title, str) or len(title) > MAX_TITLE or not title.isprintable():
        raise DeclarationError(f"title is not one line of at most {MAX_TITLE} characters")
    containers = _texts(payload, "containers")
    bad = [name for name in containers if not _CONTAINER.fullmatch(name)]
    if bad:
        raise DeclarationError(f"container {bad[0]!r} is not [a-z][a-z0-9_]*")
    declared = Declaration(
        app_id=app_id, containers=containers,
        script=_file(payload, "script", ".js", required=True),
        stylesheet=_file(payload, "stylesheet", ".css", required=False),
        writes=_texts(payload, "writes"), summary=summary.strip(),
        records=_records(payload), title=title.strip())
    try:
        _extension(declared, directory="", title="")
    except FrameRefused as exc:
        raise DeclarationError(str(exc)) from None
    return declared


def _extension(declared: Declaration, *, directory: str, title: str) -> FramedExtension:
    # An app's writes are judged against where the INSTANCE configured it, and its install
    # is recorded under its own id: that id is the package it belongs to.
    return FramedExtension(
        extension_id=declared.app_id, label=title or declared.title or declared.app_id,
        containers=declared.containers, directory=directory, script=declared.script,
        stylesheet=declared.stylesheet, package_id=declared.app_id if declared.writes else "",
        writes=declared.writes)


def _json(name: str, data: bytes) -> object:
    try:
        return json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ArchiveRefused(f"{name} is not JSON ({exc})") from None


def _said(files: Mapping[str, bytes]) -> tuple[AppVersion, Declaration]:
    """The version and the declaration a set of files states, checked against each other
    and against the files themselves."""
    for name in (VERSION_FILE, DECLARATION_FILE):
        if name not in files:
            raise ArchiveRefused(f"holds no {name}")
    try:
        version = parse_app_version(_json(VERSION_FILE, files[VERSION_FILE]))
    except AppVersionError as exc:
        raise ArchiveRefused(f"{VERSION_FILE} {exc}") from None
    try:
        declared = parse_declaration(_json(DECLARATION_FILE, files[DECLARATION_FILE]))
    except DeclarationError as exc:
        raise ArchiveRefused(f"{DECLARATION_FILE} {exc}") from None
    if declared.app_id != version.app_id:
        raise ArchiveRefused(f"{DECLARATION_FILE} says the app is {declared.app_id!r} and "
                             f"{VERSION_FILE} says {version.app_id!r}")
    missing = [name for name in declared.members if name not in files]
    if missing:
        raise ArchiveRefused(f"holds no {missing[0]}, which its declaration names")
    extra = sorted(set(files) - set(declared.members))
    if extra:
        raise ArchiveRefused(f"holds {extra[0]}, which its declaration does not name")
    for name in (declared.script, declared.stylesheet):
        if not name:
            continue
        try:
            text = files[name].decode("utf-8")
        except UnicodeDecodeError:
            raise ArchiveRefused(f"{name} is not UTF-8 text") from None
        refused = inline_refusal(name, text)
        if refused:
            raise ArchiveRefused(refused)
    return version, declared


def _member(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    name = info.filename
    if not _MEMBER.fullmatch(name):
        raise ArchiveRefused(f"member {name!r} is not a flat lower-case .json, .js or .css name")
    if info.flag_bits & 0x1:
        raise ArchiveRefused(f"{name} is encrypted")
    if info.create_system == _UNIX and (info.external_attr >> 16) & _KIND == _LINK:
        raise ArchiveRefused(f"{name} is a link")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise ArchiveRefused(f"{name} is compressed in a way this reader does not open")
    if info.file_size > MAX_MEMBER:
        raise ArchiveRefused(f"{name} says it holds {info.file_size} bytes; a member holds "
                             f"at most {MAX_MEMBER}")
    try:
        with archive.open(info) as member:
            # Read with a bound. What a member SAYS it holds is the zip's own claim, and
            # the library unpacks a whole piece before it cuts it down to that claim: an
            # unbounded read of a member that says 20 bytes can unpack a gigabyte first.
            data = member.read(MAX_MEMBER + 1)
    except (zipfile.BadZipFile, zlib.error, RuntimeError, NotImplementedError, OSError,
            EOFError) as exc:
        raise ArchiveRefused(f"{name} cannot be read ({exc})") from None
    if len(data) != info.file_size:
        raise ArchiveRefused(f"{name} says it holds {info.file_size} bytes and holds {len(data)}")
    return data


def read_archive(blob: bytes) -> Archive:
    """What an app's archive holds, or :class:`ArchiveRefused`. Reads the bytes it is
    handed and nothing else; writes nothing."""
    if not isinstance(blob, (bytes, bytearray)):
        raise ArchiveRefused("an archive is bytes")
    blob = bytes(blob)
    if len(blob) > MAX_PACKED:
        raise ArchiveRefused(f"the zip is {len(blob)} bytes; an app's is at most {MAX_PACKED}")
    try:
        archive = zipfile.ZipFile(io.BytesIO(blob))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError, ValueError, EOFError):
        raise ArchiveRefused("the bytes are not a zip file") from None
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_MEMBERS:
            raise ArchiveRefused(f"the zip holds {len(infos)} members; an app's holds at most "
                                 f"{MAX_MEMBERS}")
        files: dict[str, bytes] = {}
        for info in infos:
            if info.filename in files:
                raise ArchiveRefused(f"{info.filename} is in the zip twice")
            files[info.filename] = _member(archive, info)
    version, declared = _said(files)
    return Archive(version=version, declaration=declared, files=files,
                   digest=hashlib.sha256(blob).hexdigest(), packed=len(blob))


def pack(directory: str | Path) -> bytes:
    """``directory`` as an archive: its version file, its declaration and the files the
    declaration names. Anything else in the directory is left where it is. The same
    directory packs to the same bytes, and what is answered has been read back through
    :func:`read_archive`, so this never answers a zip that reader would refuse."""
    root = Path(directory)
    files: dict[str, bytes] = {}

    def take(name: str) -> None:
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ArchiveRefused(f"{name} is not a file in the directory")
        if path.stat().st_size > MAX_MEMBER:
            raise ArchiveRefused(f"{name} holds more than {MAX_MEMBER} bytes")
        files[name] = path.read_bytes()

    take(VERSION_FILE)
    take(DECLARATION_FILE)
    try:
        declared = parse_declaration(_json(DECLARATION_FILE, files[DECLARATION_FILE]))
    except DeclarationError as exc:
        raise ArchiveRefused(f"{DECLARATION_FILE} {exc}") from None
    for name in declared.members:
        if name not in files:
            take(name)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=_STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = _UNIX
            info.external_attr = _MODE
            archive.writestr(info, files[name], compresslevel=6)
    blob = out.getvalue()
    read_archive(blob)
    return blob


def unpack(blob: bytes, directory: str | Path) -> Archive:
    """Write an archive's files into ``directory``, which must not exist yet, and answer
    what was read. Only the members :func:`read_archive` admitted are written, each under
    its own flat name."""
    archive = read_archive(blob)
    root = Path(directory)
    try:
        root.mkdir(parents=False, exist_ok=False)
    except FileExistsError:
        raise ArchiveRefused(f"{root.name} is already there; an app is unpacked into a "
                             "directory of its own") from None
    for name, data in archive.files.items():
        (root / name).write_bytes(data)
    return archive


def declaration(directory: str | Path) -> Declaration:
    """The declaration of the app in ``directory``, read from its file."""
    path = Path(directory) / DECLARATION_FILE
    if not path.is_file():
        raise ArchiveRefused(f"the directory holds no {DECLARATION_FILE}")
    try:
        return parse_declaration(_json(DECLARATION_FILE, path.read_bytes()))
    except DeclarationError as exc:
        raise ArchiveRefused(f"{DECLARATION_FILE} {exc}") from None


def framed(directory: str | Path, *, title: str = "") -> FramedExtension:
    """The extension the app frame draws for the app unpacked in ``directory``, built from
    its declaration. ``title`` is what the host calls it (an entry's title); without one it
    is called by its id."""
    path = Path(directory) / DECLARATION_FILE
    if not path.is_file():
        raise ArchiveRefused(f"the directory holds no {DECLARATION_FILE}")
    try:
        declared = parse_declaration(_json(DECLARATION_FILE, path.read_bytes()))
    except DeclarationError as exc:
        raise ArchiveRefused(f"{DECLARATION_FILE} {exc}") from None
    return _extension(declared, directory=str(Path(directory)), title=title)


__all__ = ["DECLARATION_FILE", "MAX_APP_ID", "MAX_FIELD_LINE", "MAX_MEMBER", "MAX_MEMBERS",
           "MAX_PACKED", "MAX_RECORD_FIELDS", "MAX_RECORD_TYPES", "MAX_SUMMARY", "MAX_TITLE",
           "SCHEMA", "Archive", "ArchiveRefused", "Declaration", "DeclarationError",
           "declaration", "framed", "pack", "parse_declaration", "read_archive", "unpack"]
