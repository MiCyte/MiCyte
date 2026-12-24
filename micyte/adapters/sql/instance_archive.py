"""An instance's whole datum as one zip file, and back again.

An instance's records live in a store somebody runs. Leaving that host, keeping a copy, or
moving to another host all need the same thing: every document the instance holds
and every file it keeps, in a form that says what each piece is and that can be put back into
a store exactly. This module is that form and its two directions:
:func:`build_instance_archive` and :func:`import_instance_archive`.

## What an archive holds

    micyte-instance-<msn>-<day>/
      README.md                          what this is, in plain words, and how to load it
      manifest.json                      every entry, with its size and SHA-256
      documents/<sandbox>/<name>.json    one per document, in the store's own JSON shape
      files/<sandbox>/<slot> <title>     one per kept file, its bytes exactly

A DOCUMENT is written as ``AuthoritativeDatumDocument.to_dict()`` with its keys sorted, so the
same document always writes the same bytes. A FILE is written as the file, not as its rows:
the rows are a representation (:mod:`micyte.core.datum_ops.artifact`), and a person opening the
archive wants the picture or the PDF. The manifest carries what the rows need besides the bytes
(the anchor's Boolean parent and the chunk size), so the import re-encodes them and proves the
result is the document the store held. A file whose rows the encoder would not reproduce
exactly travels as its document as well, and is marked so.

## Whose documents

Every document filed under the instance's own msn, in every sandbox. A shared sandbox the
instance reads but does not own, such as a registrar or a taxonomy its host keeps, belongs to
whoever keeps it and is not copied into each instance's archive.

## Why the import proves everything before it writes anything

A half-imported instance is worse than none: it opens, and what is missing cannot be seen. So
every entry is checked against the manifest, every document against its version hash and every
file against its digest, and only then is anything written. The import refuses a store that
already holds documents of the instance, because merging two histories of one instance is a
different act from restoring one.

Hashes are computed under one identity policy (``MOS_CANONICAL_HASH``), and the manifest
records which. A process whose policy differs is refused rather than allowed to key the
documents differently; the command line sets the policy from the archive or store it opens.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from micyte.core.datum_documents import (
    AuthoritativeDatumDocument,
    AuthoritativeDatumDocumentRequest,
)
from micyte.core.datum_ops.artifact import (
    CHUNK_BYTES,
    SIZE_ADDRESS,
    artifact_digest,
    decode_artifact,
    encode_artifact,
    filed_in,
)
from micyte.core.datum_semantics.engine import (
    IDENTITY_POLICY_TOKEN,
    build_document_version_identity,
    identity_policy,
    token_for_policy,
)
from micyte.core.document_naming import CanonicalNameError, parse_canonical_document_id

FORMAT = "micyte-instance-archive"
FORMAT_VERSION = 1
#: The default ceiling on what one archive may hold, uncompressed. Reported by name when it is
#: reached rather than producing a truncated archive, which would look complete.
DEFAULT_MAX_BYTES = 1024 * 1024 * 1024

_UNSAFE = re.compile(r"[^A-Za-z0-9 ._()+-]+")
_MAGIC: tuple[tuple[bytes, int, str], ...] = (
    (b"%PDF-", 0, ".pdf"),
    (b"\x89PNG\r\n\x1a\n", 0, ".png"),
    (b"\xff\xd8\xff", 0, ".jpg"),
    (b"GIF8", 0, ".gif"),
    (b"WEBP", 8, ".webp"),
    (b"ftypavif", 4, ".avif"),
    (b"ftyp", 4, ".mp4"),
)


class ArchiveError(ValueError):
    """An archive could not be built or restored, said in a sentence a person can act on."""


class ArchiveEmpty(ArchiveError):
    """The store holds no document of the instance named, so there is nothing to archive."""


class ArchiveTooLarge(ArchiveError):
    """The instance holds more than the build was allowed to write."""


@dataclass(frozen=True)
class ArchiveReport:
    """What a build wrote."""

    path: Path
    msn_id: str
    documents: int
    files: int
    bytes: int
    size: int
    sha256: str


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            + "\n").encode("utf-8")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _safe(text: str, *, limit: int = 80) -> str:
    cleaned = _UNSAFE.sub("_", str(text or "")).strip(" .")
    return cleaned[:limit] or "_"


def _extension(title: str, blob: bytes) -> str:
    if re.search(r"\.[A-Za-z0-9]{1,5}$", title):
        return ""
    for magic, offset, ext in _MAGIC:
        if blob[offset:offset + len(magic)] == magic:
            return ext
    head = blob[:256].lstrip().lower()
    if head.startswith(b"<svg") or (head.startswith(b"<?xml") and b"<svg" in blob[:1024].lower()):
        return ".svg"
    return ""


def _held_ids(store: Any, *, tenant_id: str, msn_id: str) -> list[str]:
    """Every document id the store files under ``msn_id``, artifacts included."""
    index = store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=tenant_id))
    held = []
    for summary in index.documents:
        try:
            parsed = parse_canonical_document_id(summary.document_id)
        except CanonicalNameError:
            continue  # a legacy id names no msn, so no instance can claim it
        if parsed.msn_id == msn_id and parsed.prefix != "art":
            held.append(summary.document_id)
    held += [str(entry.get("document_id") or "")
             for entry in store.list_artifact_documents(tenant_id=tenant_id, msn_id=msn_id)]
    return sorted(set(filter(None, held)))


def store_identity_policy(store: Any, *, tenant_id: str) -> str:
    """The identity policy the tenant's documents were keyed under, or ``""`` for none yet."""
    index = store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=tenant_id))
    for summary in index.documents:
        policy = str(getattr(summary, "version_hash_policy", "") or "")
        if policy and str(summary.document_id).startswith("lv."):
            return policy
    return ""


def _refuse_policy(policy: str, *, what: str) -> None:
    held = identity_policy()
    if policy and policy != held:
        token = token_for_policy(policy)
        hint = (f"set {IDENTITY_POLICY_TOKEN}={token}" if token
                else f"unset {IDENTITY_POLICY_TOKEN}")
        raise ArchiveError(
            f"{what} is keyed under {policy} and this process hashes under {held}; {hint} "
            "and run it again")


def _artifact_recipe(document: AuthoritativeDatumDocument, blob: bytes) -> dict[str, Any] | None:
    """What re-encodes ``blob`` into exactly ``document``'s rows, or ``None`` when nothing does."""
    rows = [row.raw for row in document.rows]
    size_row = next((row.raw for row in document.rows if row.datum_address == SIZE_ADDRESS), None)
    if not (isinstance(size_row, list) and size_row and isinstance(size_row[0], list)):
        return None
    boolean_parent = str(size_row[0][0])
    payload = [raw for raw in rows if isinstance(raw, list) and raw and len(raw[0]) == 4]
    # Any chunk at least the file's size writes ONE payload row of the file's width, so a
    # single-row file is reproduced by the default whatever chunk wrote it.
    chunk = int(payload[0][0][3]) if len(payload) > 1 else CHUNK_BYTES
    rebuilt = _artifact_document(document.to_dict(), blob, boolean_parent=boolean_parent,
                                 chunk=chunk)
    if ([(row.datum_address, row.raw) for row in rebuilt.rows]
            != [(row.datum_address, row.raw) for row in document.rows]):
        return None
    return {"boolean_parent": boolean_parent, "chunk": chunk}


def _artifact_document(fields: dict[str, Any], blob: bytes, *, boolean_parent: str,
                       chunk: int) -> AuthoritativeDatumDocument:
    return AuthoritativeDatumDocument.from_dict({
        **{key: value for key, value in fields.items() if key not in ("rows", "row_count")},
        "rows": [{"datum_address": address, "raw": [row, []]}
                 for address, row in encode_artifact(blob, boolean_parent=boolean_parent,
                                                     chunk=chunk)],
    })


def _readme(manifest: dict[str, Any]) -> bytes:
    counts = manifest["counts"]
    policy = manifest["identity_policy"]
    token = token_for_policy(policy)
    env = f"{IDENTITY_POLICY_TOKEN}={token} " if token else ""
    return f"""# MiCyte instance archive

A complete copy of the MiCyte instance `{manifest['msn_id']}`, made {manifest['created_at']}.

- `documents/` holds {counts['documents']} datum documents, one JSON file each, grouped by
  sandbox. Each is the document as MiCyte stores it: its id, its name, its metadata and its rows.
- `files/` holds {counts['files']} files the instance keeps, such as pictures and PDFs, exactly
  as they were uploaded. They are grouped by sandbox and named by the tree node that holds them
  and their title.
- `manifest.json` lists every entry with its size and SHA-256, and what MiCyte needs to keep
  each file as datum again.

To load it into another MiCyte store, with the `micyte` package installed:

    {env}python -m micyte.adapters.sql.instance_archive import <this zip> --db <new store>

The import checks every entry before it writes anything, and refuses a store that already
holds documents of this instance. The format is described on the MiCyte wiki's page 98,
"Taking your data with you".
""".encode()


def build_instance_archive(
    store: Any, *, tenant_id: str, msn_id: str, out: Path, source: str = "",
    max_bytes: int = DEFAULT_MAX_BYTES, now: datetime | None = None,
) -> ArchiveReport:
    """Write every document and file ``msn_id`` holds in ``store`` to the zip ``out``.

    One document is read, written and released at a time, so what the build holds in memory is
    the largest single document, not the instance. Raises :class:`ArchiveTooLarge` (leaving no
    file) when the instance holds more than ``max_bytes``.
    """
    msn = str(msn_id or "").strip()
    if not msn:
        raise ArchiveError("name the instance to export: its msn")
    policy = store_identity_policy(store, tenant_id=tenant_id)
    _refuse_policy(policy, what="this store")
    policy = policy or identity_policy()
    held = _held_ids(store, tenant_id=tenant_id, msn_id=msn)
    if not held:
        raise ArchiveEmpty(f"this store holds no document of {msn}")
    when = (now or datetime.now(UTC)).astimezone(UTC)
    root = f"micyte-instance-{msn}-{when:%Y%m%d}"
    stamp = (when.year, when.month, when.day, when.hour, when.minute, when.second)
    manifest: dict[str, Any] = {
        "format": FORMAT, "format_version": FORMAT_VERSION, "msn_id": msn,
        "source_tenant": tenant_id, "source": source, "identity_policy": policy,
        "created_at": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "documents": [], "files": [],
    }
    written = 0
    used: set[str] = set()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)

    def put(archive: zipfile.ZipFile, path: str, data: bytes) -> None:
        nonlocal written
        written += len(data)
        if written > max_bytes:
            raise ArchiveTooLarge(
                f"{msn} holds more than {max_bytes // (1024 * 1024)} MB, the most this build "
                "writes into one archive")
        info = zipfile.ZipInfo(f"{root}/{path}", date_time=stamp)
        info.compress_type = zipfile.ZIP_DEFLATED
        info.external_attr = 0o644 << 16
        archive.writestr(info, data)

    def unique(path: str, version: str) -> str:
        if path in used:
            stem, dot, ext = path.rpartition(".")
            path = f"{stem}.{version[:12]}{dot}{ext}" if dot else f"{path}.{version[:12]}"
        used.add(path)
        return path

    try:
        with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            for document_id in held:
                parsed = parse_canonical_document_id(document_id)
                if parsed.prefix == "art":
                    entry = _put_file(store, archive, put, unique, tenant_id=tenant_id,
                                      document_id=document_id, parsed=parsed)
                    manifest["files"].append(entry)
                    continue
                document = store.read_authoritative_document(
                    tenant_id=tenant_id, document_id=document_id)
                if document is None:
                    raise ArchiveError(f"{document_id} is listed and could not be read")
                data = _canonical_json(document.to_dict())
                sandbox = parsed.sandbox or f"_{parsed.prefix}"
                path = unique(f"documents/{_safe(sandbox)}/{_safe(parsed.name)}.json",
                              parsed.version_hash)
                put(archive, path, data)
                manifest["documents"].append({
                    "path": path, "document_id": document_id, "prefix": parsed.prefix,
                    "sandbox": parsed.sandbox or "", "name": parsed.name,
                    "version_hash": build_document_version_identity(document)["version_hash"],
                    "rows": len(document.rows), "bytes": len(data), "sha256": _sha256(data),
                })
            manifest["counts"] = {
                "documents": len(manifest["documents"]), "files": len(manifest["files"]),
                "bytes": written,
            }
            put(archive, "manifest.json", _canonical_json(manifest))
            put(archive, "README.md", _readme(manifest))
    except BaseException:
        out.unlink(missing_ok=True)
        raise
    digest = hashlib.sha256()
    with out.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return ArchiveReport(
        path=out, msn_id=msn, documents=len(manifest["documents"]),
        files=len(manifest["files"]), bytes=written, size=out.stat().st_size,
        sha256=digest.hexdigest())


def _put_file(store: Any, archive: zipfile.ZipFile, put: Any, unique: Any, *, tenant_id: str,
              document_id: str, parsed: Any) -> dict[str, Any]:
    document = store.read_artifact_document(tenant_id=tenant_id, document_id=document_id)
    if document is None:
        raise ArchiveError(f"{document_id} is listed and could not be read")
    blob = decode_artifact(row.raw[0] for row in document.rows)
    if artifact_digest(blob) != parsed.version_hash:
        raise ArchiveError(
            f"{document_id} decodes to bytes whose SHA-256 is not the one its id carries")
    meta = document.document_metadata or {}
    sandbox = str(meta.get("sandbox") or document.tool_id
                  or document.relative_path.split("/")[0] or "_")
    title = str(meta.get("title") or "")
    # The slot, not the id's name: a filed artifact's name says its sandbox too
    # (`artifact.filed_name`), and the folder it lands in already does.
    slot = filed_in(parsed.name)[1]
    name = f"{slot} {title}".strip() if title else slot
    path = unique(f"files/{_safe(sandbox)}/{_safe(name)}{_extension(title, blob)}",
                  parsed.version_hash)
    put(archive, path, blob)
    fields = {key: value for key, value in document.to_dict().items()
              if key not in ("rows", "row_count")}
    entry: dict[str, Any] = {
        "path": path, "document_id": document_id, "sandbox": sandbox, "slot": slot,
        "title": title, "kind": str(meta.get("artifact_kind") or ""), "bytes": len(blob),
        "sha256": artifact_digest(blob),
        "version_hash": build_document_version_identity(document)["version_hash"],
        "document": fields,
    }
    recipe = _artifact_recipe(document, blob)
    if recipe is None:
        # The encoder would not write these rows from these bytes, so the rows travel too.
        rows_path = unique(f"documents/_artifacts/{_safe(parsed.name)}.json", parsed.version_hash)
        data = _canonical_json(document.to_dict())
        put(archive, rows_path, data)
        entry.update({"rebuild": False, "rows_path": rows_path, "rows_sha256": _sha256(data)})
    else:
        entry.update({"rebuild": True, **recipe})
    return entry


def read_manifest(archive_path: Path) -> tuple[str, dict[str, Any]]:
    """The archive's top folder and its manifest, after checking the format is this one."""
    with zipfile.ZipFile(archive_path) as archive:
        roots = {name.split("/", 1)[0] for name in archive.namelist() if "/" in name}
        if len(roots) != 1:
            raise ArchiveError("this zip is not a MiCyte instance archive: it has no single top folder")
        root = roots.pop()
        try:
            manifest = json.loads(archive.read(f"{root}/manifest.json"))
        except KeyError:
            raise ArchiveError("this zip is not a MiCyte instance archive: it has no manifest.json") from None
    if manifest.get("format") != FORMAT:
        raise ArchiveError("this zip is not a MiCyte instance archive: its manifest names another format")
    if int(manifest.get("format_version") or 0) > FORMAT_VERSION:
        raise ArchiveError(
            f"this archive is format version {manifest.get('format_version')}, newer than this "
            f"package reads ({FORMAT_VERSION}); update micyte and run it again")
    return root, manifest


def _checked(archive: zipfile.ZipFile, root: str, path: str, *, sha256: str, size: int) -> bytes:
    try:
        data = archive.read(f"{root}/{path}")
    except KeyError:
        raise ArchiveError(f"the manifest lists {path}, which the archive does not hold") from None
    if len(data) != int(size) or _sha256(data) != sha256:
        raise ArchiveError(f"{path} is not the file the manifest describes; the archive is damaged")
    return data


def verify_instance_archive(archive_path: Path) -> dict[str, Any]:
    """Check every entry against the manifest and every document against its hash, writing
    nothing. Returns the documents and files to write, ready for :func:`import_instance_archive`."""
    root, manifest = read_manifest(archive_path)
    _refuse_policy(str(manifest.get("identity_policy") or ""), what="this archive")
    documents: list[AuthoritativeDatumDocument] = []
    files: list[tuple[AuthoritativeDatumDocument, bytes]] = []
    with zipfile.ZipFile(archive_path) as archive:
        for entry in manifest.get("documents") or []:
            data = _checked(archive, root, entry["path"], sha256=entry["sha256"], size=entry["bytes"])
            document = AuthoritativeDatumDocument.from_dict(json.loads(data))
            if document.document_id != entry["document_id"]:
                raise ArchiveError(f"{entry['path']} holds {document.document_id}, not the "
                                   f"{entry['document_id']} the manifest names")
            if build_document_version_identity(document)["version_hash"] != entry["version_hash"]:
                raise ArchiveError(f"{entry['path']} does not hash to the version the manifest records")
            documents.append(document)
        for entry in manifest.get("files") or []:
            blob = _checked(archive, root, entry["path"], sha256=entry["sha256"], size=entry["bytes"])
            if entry.get("rebuild", True):
                document = _artifact_document(entry["document"], blob,
                                              boolean_parent=entry["boolean_parent"],
                                              chunk=int(entry["chunk"]))
            else:
                data = archive.read(f"{root}/{entry['rows_path']}")
                if _sha256(data) != entry["rows_sha256"]:
                    raise ArchiveError(f"{entry['rows_path']} is damaged")
                document = AuthoritativeDatumDocument.from_dict(json.loads(data))
                if decode_artifact(row.raw[0] for row in document.rows) != blob:
                    raise ArchiveError(f"{entry['path']} and its rows disagree")
            if document.document_id != entry["document_id"]:
                raise ArchiveError(f"{entry['path']} rebuilds as {document.document_id}, not "
                                   f"{entry['document_id']}")
            if build_document_version_identity(document)["version_hash"] != entry["version_hash"]:
                raise ArchiveError(f"{entry['path']} does not rebuild to the document the store held")
            files.append((document, blob))
    return {"root": root, "manifest": manifest, "documents": documents, "files": files}


def import_instance_archive(store: Any, archive_path: Path, *, tenant_id: str = "") -> dict[str, Any]:
    """Restore an archive into ``store``, which must hold no document of its instance.

    Everything is verified first (:func:`verify_instance_archive`); then the documents are
    written in one batch, the files after them, and every one is read back and compared.
    """
    checked = verify_instance_archive(archive_path)
    manifest = checked["manifest"]
    msn = str(manifest["msn_id"])
    tenant = str(tenant_id or manifest.get("source_tenant") or "").strip().lower()
    if not tenant:
        raise ArchiveError("name the tenant to restore into: the archive records none")
    present = _held_ids(store, tenant_id=tenant, msn_id=msn)
    if present:
        raise ArchiveError(
            f"this store already holds {len(present)} document(s) of {msn}; an archive is "
            "restored into a store that holds none of the instance")
    documents = checked["documents"]
    if documents:
        store.replace_documents_efficient(
            tenant_id=tenant, replacements=[(None, document) for document in documents])
    for document, _blob in checked["files"]:
        store.store_artifact_document(tenant_id=tenant, document=document)
    differ = []
    for document in documents:
        back = store.read_authoritative_document(tenant_id=tenant, document_id=document.document_id)
        if back is None or (build_document_version_identity(back)["version_hash"]
                            != build_document_version_identity(document)["version_hash"]):
            differ.append(document.document_id)
    for document, blob in checked["files"]:
        back = store.read_artifact_document(tenant_id=tenant, document_id=document.document_id)
        if back is None or decode_artifact(row.raw[0] for row in back.rows) != blob:
            differ.append(document.document_id)
    return {"ok": not differ, "msn_id": msn, "tenant_id": tenant,
            "documents": len(documents), "files": len(checked["files"]), "differ": differ}


def adopt_identity_policy(policy: str) -> None:
    """Set this PROCESS's identity policy to ``policy``, the archive's or the store's.

    The engine's own instruction: a process that works on a copy of a store sets its
    environment from the copy's policy. Only a command line does this; the functions above
    refuse a mismatch instead of changing the caller's environment.
    """
    token = token_for_policy(policy)
    if token:
        os.environ[IDENTITY_POLICY_TOKEN] = token
    else:
        os.environ.pop(IDENTITY_POLICY_TOKEN, None)


def main(argv: list[str] | None = None) -> int:
    from micyte.adapters.sql import SqliteSystemDatumStoreAdapter

    parser = argparse.ArgumentParser(prog="python -m micyte.adapters.sql.instance_archive",
                                     description="Export, check or restore a MiCyte instance archive.")
    verbs = parser.add_subparsers(dest="verb", required=True)
    inspect = verbs.add_parser("inspect", help="check an archive and say what it holds")
    inspect.add_argument("archive", type=Path)
    restore = verbs.add_parser("import", help="restore an archive into a store")
    restore.add_argument("archive", type=Path)
    restore.add_argument("--db", type=Path, required=True, help="the store to restore into")
    restore.add_argument("--tenant", default="", help="defaults to the tenant the archive came from")
    export = verbs.add_parser("export", help="write an instance's archive")
    export.add_argument("--db", type=Path, required=True)
    export.add_argument("--msn", required=True)
    export.add_argument("--out", type=Path, required=True)
    export.add_argument("--tenant", default="fnd")
    args = parser.parse_args(argv)
    try:
        if args.verb == "export":
            # Read-only: an export changes nothing in the store it reads, not even its schema,
            # and a mistyped path is refused rather than created empty.
            if not args.db.is_file():
                raise ArchiveError(f"there is no store at {args.db}")
            store = SqliteSystemDatumStoreAdapter(args.db, read_only=True)
            adopt_identity_policy(store_identity_policy(store, tenant_id=args.tenant))
            report = build_instance_archive(store, tenant_id=args.tenant, msn_id=args.msn,
                                            out=args.out)
            print(f"wrote {report.path}: {report.documents} document(s), {report.files} file(s), "
                  f"{report.size:,} bytes, sha256 {report.sha256}")
            return 0
        _root, manifest = read_manifest(args.archive)
        adopt_identity_policy(str(manifest.get("identity_policy") or ""))
        if args.verb == "inspect":
            checked = verify_instance_archive(args.archive)
            print(f"{manifest['msn_id']}, made {manifest['created_at']}: "
                  f"{len(checked['documents'])} document(s) and {len(checked['files'])} file(s), "
                  "every entry as the manifest describes")
            return 0
        report = import_instance_archive(SqliteSystemDatumStoreAdapter(args.db), args.archive,
                                         tenant_id=args.tenant)
        print(f"restored {report['msn_id']} into {args.db}: {report['documents']} document(s), "
              f"{report['files']} file(s)" + ("" if report["ok"] else
                                              f"; {len(report['differ'])} read back differently"))
        return 0 if report["ok"] else 1
    except ArchiveError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


__all__ = [
    "DEFAULT_MAX_BYTES",
    "FORMAT",
    "FORMAT_VERSION",
    "ArchiveEmpty",
    "ArchiveError",
    "ArchiveReport",
    "ArchiveTooLarge",
    "adopt_identity_policy",
    "build_instance_archive",
    "import_instance_archive",
    "main",
    "read_manifest",
    "store_identity_policy",
    "verify_instance_archive",
]


if __name__ == "__main__":
    raise SystemExit(main())
