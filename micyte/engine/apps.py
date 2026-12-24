"""What an app that arrived as a file keeps, is handed and may write.

An app somebody else wrote is one file (``micyte.ui.app_archive``): a script, a stylesheet,
a version file and a declaration. It brings nothing a server runs. What it KEEPS is
therefore said in data: its declaration names **record types**, each a name and a list of
fields, and those are record types of the tree of the sandbox the app is opened on, the
same ones ``define_record_type`` has always made (``micyte.engine.local_domain.write``:
"what makes a new record type need no Python").

    declared(records)                         the record types a declaration names, read
    initialise(store, sandbox_id=, app_id=…)  the app's node, and each type made beneath it
    handed(store, sandbox_id=, app_id=…)      the payload the frame is handed
    write_refusal(store, …, action=, body=)   why a write the app asked for is not its own

**Where they are.** Beneath a node of the app's own: the child of the tree's
``app_records`` group (:data:`RECORDS`, under the objects branch) labelled with the app's
id. Its record types are children of that node, so what an app keeps is found from the
app. It is not the node the app's file hangs on (the one labelled with its id on the
shelf, ``micyte.engine.marketplace``): a node that denotes a file is a leaf, and until
2026-12-19 the types were put beneath it, where an app that kept records could not be
given its file. An app that is taken off the shelf leaves its records where they were.

**What it is handed.** The records of the types it declares, read from its own node down,
and nothing else of the sandbox or of the instance. A type of the same name that some other
part of the tree holds is not the app's and is not handed to it.

**What it may write.** Three of the actions every host performs the same way
(``micyte.engine.actions``): ``create_instance``, ``save_instance``, ``delete_instance``.
A host files them for an app under one family, ``app/<action>``, which is what an app's
declaration lists in ``writes``. :func:`write_refusal` is the app's half of the judgement:
the app declares the write, the write names the sandbox the app is opened on, the
record is of a type the app declares, and a record that is changed or deleted is still as
the app's page last read it (the write's ``was``: a node a record was deleted from is given
to the next one made, and a page that is out of date must change nothing). Whether the
PERSON may make the write is the host's to decide, after this and never instead of it.

Nothing here decides who is asking. A host calls :func:`initialise` when whoever may
change the sandbox puts the app on it, and :func:`handed` for whoever may read it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from micyte.core.datum_ops import local_domain as _ld
from micyte.core.datum_ops.datum_resolve import as_text, view_token_index
from micyte.core.datum_ops.record_spec import (
    RESERVED_DOCUMENTS,
    Field,
    parse_field_lines,
    read_record,
    record_rows,
    reserved_token,
    specs_for,
)
from micyte.core.instance_baseline import LCL_DOCUMENT
from micyte.engine import marketplace as _marketplace
from micyte.engine.local_domain import write as _tree
from micyte.engine.write_kernel import load_live, owner_msn
from micyte.engine.write_kernel import refusal as _err

_FIELD_NAME = re.compile(r"[a-z][a-z0-9_]*")

#: The group of a tree's objects branch that apps' records are kept under, each app's
#: beneath a node labelled with its id.
RECORDS = "app_records"
#: The family a host files an app's writes under: ``app/create_instance``.
FAMILY = "app"
#: The actions an app may ask for, of those ``micyte.engine.actions`` performs.
ACTIONS: tuple[str, ...] = ("create_instance", "save_instance", "delete_instance")
#: What an app's declaration lists in ``writes``, one for each action.
WRITES: tuple[str, ...] = tuple(f"{FAMILY}/{action}" for action in ACTIONS)
#: The key of a save's and a delete's body that carries the record's fields as the app's
#: page last read them.
WAS = "was"
#: The payload's schema. A field added later is not a new version; one removed or renamed is.
PAYLOAD_SCHEMA = "micyte.app.payload.v1"


@dataclass(frozen=True)
class RecordType:
    """A record type an app declares: its name and its fields, the first of which is what
    a record is called."""

    token: str
    fields: tuple[Field, ...]

    @property
    def lines(self) -> list[str]:
        """The fields as ``define_record_type`` is handed them."""
        return [f"{f.name}{'*' if f.required else ''}" + (f" | {f.label}" if f.label else "")
                for f in self.fields]


def declared(records: Iterable[tuple[str, Sequence[str]]]) -> tuple[tuple[RecordType, ...], list[str]]:
    """``(the record types, what is wrong)`` for a declaration's ``records``, each a name
    and its field lines (``name``, ``name*`` for one a record must have, ``name | Label``).

    Everything a tree would refuse of a type is said here, so that a directory is told on
    its developer's machine and not when somebody opens the app."""
    types: list[RecordType] = []
    problems: list[str] = []
    for token, lines in records:
        name = as_text(token)
        why = reserved_token(name)
        if why:
            problems.append(f"record type {name!r} cannot be declared: {why}")
            continue
        if name in RESERVED_DOCUMENTS:
            problems.append(f"record type {name!r} cannot be declared: a sandbox keeps a "
                            "document of that name for itself")
            continue
        # A tree keeps a field under a name of its own making (``Bad Name!`` as
        # ``bad_name``), and the app's script would then read a field that is not there.
        # So a name is written as the tree keeps it, or the type is refused.
        misnamed = [written for line in lines
                    if not _FIELD_NAME.fullmatch(
                        written := as_text(line).split("|")[0].strip().removesuffix("*").strip())]
        if misnamed:
            problems.append(f"record type {name!r}, field name {misnamed[0]!r} is not "
                            "[a-z][a-z0-9_]*")
            continue
        fields, wrong = parse_field_lines("\n".join(as_text(line) for line in lines))
        problems.extend(f"record type {name!r}, field {text.removeprefix('line ')}"
                        for text in wrong)
        if not fields:
            problems.append(f"record type {name!r} declares no field")
            continue
        types.append(RecordType(name, fields))
    return tuple(types), problems


def undeclared_writes(writes: Iterable[str]) -> list[str]:
    """The writes a declaration lists that no host makes for an app that arrived as a file."""
    return [as_text(w) for w in writes if as_text(w) not in WRITES]


def _containers(live: Mapping[str, Any], app_id: str) -> tuple[str, dict[str, str]]:
    """``(the app's node, {record type: its node})`` on a loaded tree; ``""`` and nothing
    while the app has no node there."""
    log = _ld.read_log(live[LCL_DOCUMENT])
    group = log.child_labelled(log.object_root, RECORDS) if log.object_root else ""
    node = log.child_labelled(group, app_id) if group else ""
    if not node:
        return "", {}
    views = view_token_index(live[LCL_DOCUMENT])
    return node, {token: held for held, token in views.items()
                  if held.rpartition("-")[0] == node}


def initialise(store: Any, *, sandbox_id: str, app_id: str,
               records: Iterable[tuple[str, Sequence[str]]], msn_id: str = "") -> dict[str, Any]:
    """Give the app its node on the sandbox's tree and make each record type it declares
    beneath that node. Said again, it writes nothing.

    Refused, with the type's name: a declaration a tree would not keep; a type of that name
    the sandbox already holds with other fields (the records written under the old shape
    would not move); a type of that name and shape that hangs somewhere other than on this
    app's node, which is another part of the sandbox's and not the app's to be handed."""
    types, problems = declared(records)
    if problems:
        return _err("; ".join(problems))
    node, refused = _marketplace.place(store, sandbox_id=sandbox_id, app_id=app_id,
                                       group=RECORDS,
                                       msn_id=msn_id)
    if refused:
        return refused
    made: list[str] = []
    held: dict[str, str] = {}
    for kind in types:
        said = _tree.define_record_type(store, sandbox_id=sandbox_id, parent_node=node,
                                        label=kind.token, fields=kind.lines, msn_id=msn_id)
        if not said.get("ok"):
            return {**_err(f"record type {kind.token!r}: {said.get('error')}"),
                    "node": node, "types": held}
        where = as_text(said.get("node"))
        if not where:
            return {**_err(f"record type {kind.token!r} is already kept by another part of "
                           "this sandbox, under the same name and fields; an app is handed "
                           "only what hangs on its own node"),
                    "node": node, "types": held}
        held[kind.token] = where
        if said.get("created"):
            made.append(kind.token)
    return {"ok": True, "node": node, "types": held, "made": made}


def _specs(live: Mapping[str, Any], sandbox_id: str, msn_id: str) -> Mapping[str, Any]:
    """The record specs of the sandbox ``live`` was loaded from, for the instance that owns
    it: the one place this module settles a numbering, so what an app is handed and what
    its write is compared with are read the same way."""
    return specs_for(live, sandbox_id=sandbox_id, msn_id=msn_id)


def _field(field: Field, title_field: str) -> dict[str, Any]:
    return {"name": field.name, "label": field.display,
            "required": bool(field.required or field.name == title_field)}


def handed(store: Any, *, sandbox_id: str, app_id: str, container: str,
           records: Iterable[tuple[str, Sequence[str]]], title: str = "", version: str = "",
           msn_id: str = "", can_write: bool = False) -> dict[str, Any]:
    """The payload an app's frame is handed: the app, the sandbox it is opened on, and for
    each record type it declares the type's node, its fields and its records.

    It reads and writes nothing. A type the tree does not hold beneath the app's node is
    handed with no node and no rows, and ``problems`` says so in a sentence: the app is
    drawn either way, and whoever looks is told what to do."""
    types, problems = declared(records)
    payload: dict[str, Any] = {
        "schema": PAYLOAD_SCHEMA, "container": as_text(container),
        "title": as_text(title) or app_id,
        "app": {"id": app_id, "title": as_text(title) or app_id, "version": as_text(version)},
        "sandbox": {"id": as_text(sandbox_id), "msn_id": as_text(msn_id)},
        "can_write": bool(can_write), "records": {}, "problems": problems,
    }
    live, err = load_live(store, ("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        problems.append(as_text(err.get("error")) or "this sandbox keeps no tree")
        payload["can_write"] = False
        return payload
    msn = owner_msn(live, as_text(msn_id))
    payload["sandbox"]["msn_id"] = msn
    _node, containers = _containers(live, app_id)
    specs = _specs(live, sandbox_id, msn)
    for kind in types:
        where = containers.get(kind.token, "")
        spec = specs.get(kind.token) if where else None
        if spec is None:
            problems.append(f"record type {kind.token!r} is not made on this sandbox yet; "
                            "it is made when the app is initialised here")
            title_field = kind.fields[0].name
            payload["records"][kind.token] = {
                "type_node": "", "title_field": title_field,
                "fields": [_field(f, title_field) for f in kind.fields], "rows": []}
            continue
        rows = [{"node": node, "fields": values}
                for _address, node, values in record_rows(live.get(spec.document), spec)
                if node.rpartition("-")[0] == where]
        payload["records"][kind.token] = {
            "type_node": where, "title_field": spec.title_field,
            "fields": [_field(f, spec.title_field) for f in spec.fields], "rows": rows}
    return payload


def write_refusal(store: Any, *, sandbox_id: str, app_id: str, writes: Iterable[str],
                  action: str, body: Mapping[str, Any] | None, msn_id: str = "") -> str:
    """Why a write the shell made for the app is not the app's own; ``""`` when it is.

    ``sandbox_id`` is the sandbox the HOST opened the app on, never the body's word for
    it; ``writes`` are the writes the app's declaration lists. A save and a delete are
    refused when the record is no longer as the page last read it (``was``). The person's
    half (may whoever is signed in make this write) is not judged here."""
    name = as_text(action)
    posted = body if isinstance(body, Mapping) else {}
    if name not in ACTIONS:
        return f"no host makes the write {name!r} for an app; an app asks for one of {', '.join(WRITES)}"
    if f"{FAMILY}/{name}" not in {as_text(w) for w in writes}:
        return f"app {app_id!r} does not declare the write {FAMILY}/{name}"
    named = as_text(posted.get("sandbox_id"))
    if not sandbox_id or named != as_text(sandbox_id):
        return (f"app {app_id!r} is opened on sandbox {as_text(sandbox_id) or '(none)'!r}, "
                f"and the write names {named or '(none)'!r}")
    live, err = load_live(store, ("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return as_text(err.get("error")) or "this sandbox keeps no tree"
    _node, containers = _containers(live, app_id)
    own = set(containers.values())
    if name == "create_instance":
        target = as_text(posted.get("type_node"))
        if target not in own:
            return (f"{target or '(no type_node)'} is not a record type app {app_id!r} "
                    "keeps on this sandbox")
        return ""
    target = as_text(posted.get("node"))
    if not target or target.rpartition("-")[0] not in own:
        return (f"{target or '(no node)'} is not a record of a type app {app_id!r} keeps "
                "on this sandbox")
    return _not_as_read(live, containers, target, posted.get(WAS),
                        sandbox_id=sandbox_id, msn_id=owner_msn(live, as_text(msn_id)))


def _not_as_read(live: Mapping[str, Any], containers: Mapping[str, str], node: str,
                 was: Any, *, sandbox_id: str, msn_id: str) -> str:
    """Why the record at ``node`` is not the one the app's page last read; ``""`` when it is.

    A record is addressed by its node, and a node a record was deleted from is given to
    the next record made beside it. A page that read the tree before that would change or
    delete the newcomer under the old one's address. So a save and a delete carry ``was``,
    every field of the record as the page last read it, and the record must still say so.
    """
    if not isinstance(was, Mapping):
        return ("the write carries no `was`: a save and a delete send the record's fields as "
                "the page last read them, so a page that is out of date changes nothing")
    token = next((t for t, where in containers.items() if where == node.rpartition("-")[0]), "")
    spec = _specs(live, sandbox_id, msn_id).get(token)
    found = read_record(live.get(spec.document), spec, node) if spec is not None else None
    if found is None:
        return (f"{node} keeps no record now; it was deleted after this page read it. "
                "Read the page again")
    _address, now = found
    for field in spec.fields:
        if as_text(was.get(field.name)).strip() != as_text(now.get(field.name)).strip():
            return (f"{node} is not as this page last read it: {field.name} is now "
                    f"{as_text(now.get(field.name))!r}. Somebody changed or replaced the "
                    "record; read the page again")
    return ""


__all__ = ["ACTIONS", "FAMILY", "PAYLOAD_SCHEMA", "RECORDS", "WAS", "WRITES", "RecordType", "declared",
           "handed", "initialise", "undeclared_writes", "write_refusal"]
