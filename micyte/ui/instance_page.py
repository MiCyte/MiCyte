"""The local page's view of the instance it serves: its tree, and what a party wrote.

A store made by ``python -m micyte.ui init`` keeps the instance's own tree
(``micyte.domains.system_tree``): the instance, its sandboxes, the sources of each that
have an address, and the parties seated at them. The local host draws it as panels of a
kind the shell already has a renderer for (``record_table``, ``micyte.ui_contract``):

    index_panels(engine, …)     what the bare page draws above the tools: the whole tree
    node_panels(engine, …)      a source: its document, a table for each value group;
                                a sandbox: the tree at and beneath it, then every document
                                the sandbox holds, each opened from there;
                                any other node: the tree at and beneath it
    opening(engine, …)          where on this page a card's Open leads

Only a document that something outside its sandbox names has a node
(``docs/standards/mpi/system-tree.md`` §4). Every other document a sandbox holds, one made
on the sandbox's own graph included, is opened from the sandbox's node: its address and
the document's name (``HELD_PARAM``).

A document is read with ``micyte.core.msl.reading``, which names each value by the field
its datum references. So a document a party wrote over MPI draws with no archetype: what
it references says what it holds. ``python -m micyte.ui seats`` counts with the same
reader, so the page and the command line cannot disagree about how full a log is.

It reads and changes nothing. A store that keeps no system tree has no such panels, and
the page is then what it was: the tools.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from micyte.core import msl
from micyte.core.mpi import MpiFormatError, format_path, parse_path
from micyte.core.mpi.paths import ROOT, kind_of
from micyte.core.mpi.paths import node as check_node
from micyte.core.msl import reading
from micyte.domains import system_tree
from micyte.domains.system_tree import resolve as resolving
from micyte.engine import Engine

#: The query key that opens a node.
NODE_PARAM = "node"
#: Beside ``node`` naming a sandbox: the name of one document that sandbox holds.
HELD_PARAM = "held"
#: The most entries of one group a page lists. The tally still counts every one.
LISTED = 500

TREE_SCHEMA = "micyte.ui.instance.tree.v1"
DOCUMENT_SCHEMA = "micyte.ui.instance.document.v1"
HELD_SCHEMA = "micyte.ui.instance.held.v1"
PANEL_ID = "instance"

TREE_COLUMNS = ("Address", "Title", "Is", "Stored as", "Seat", "Entries")
HELD_COLUMNS = ("Document", "Is", "Stored as", "Address", "Datums")
#: The tool a sandbox's name opens: the sandbox's own tree, its graph and its node card.
TREE_TOOL = "lcl_editor"
ENTRY, TITLED = "Entry", "Titled"

Href = Callable[[Mapping[str, str]], str]


def load(engine: Engine, *, msn_id: str = "") -> tuple[system_tree.Held | None, str]:
    """The tree of the instance this page serves; or ``None``, with what the page should
    say about it. A store that keeps none (or none for the instance named) is an ordinary
    store and there is nothing to say; one that keeps several and was not told whose, or
    one whose tree cannot be read, is said."""
    if not engine.configured:
        return None, ""
    store, msn = engine.store, str(msn_id or "").strip()
    try:
        keepers = system_tree.keepers(store)
        if not keepers or (msn and msn not in keepers):
            return None, ""
        if not msn and len(keepers) > 1:
            return None, (f"This store keeps the trees of {len(keepers)} instances. Add msn_filter "
                          f"to the address to say whose is meant: {', '.join(keepers)}.")
        return system_tree.load(store, msl.load_base(), msn_id=msn or keepers[0]), ""
    except (system_tree.SystemTreeError, system_tree.NoSystemTree, msl.BaseError) as exc:
        return None, f"This instance's tree cannot be read: {exc}."


def _count(number: int) -> str:
    return f"{number:,}"


def _tally(entries: int, blank: int) -> str:
    if not entries:
        return ""
    if blank:
        return f"{_count(entries - blank)} of {_count(entries)} entries filled"
    return f"{_count(entries)} entr{'y' if entries == 1 else 'ies'}"


def _fill(entries: int, blank: int) -> str:
    """The same count as :func:`_tally`, for a cell whose column already says "entries"."""
    if not entries:
        return ""
    return f"{_count(entries - blank)} of {_count(entries)} filled" if blank else _count(entries)


def _stored_as(found: resolving.Resolved) -> str:
    if found.kind == "sandbox":
        return found.sandbox
    if found.kind == "source":
        return f"{found.sandbox} / {found.document}"
    if found.kind == "version":
        # The hash a version fixes, cut to the part a cite checks; the mark says it is cut.
        return f"{found.hash[:15]}…" if len(found.hash) > 16 else found.hash
    return ""


def _seats(engine: Engine, held: system_tree.Held) -> dict[tuple[int, ...], Any]:
    from micyte.engine import provision

    return {party.node: party for party in provision.parties(engine.store, msn_id=held.msn_id)}


def _with_trees(engine: Engine, held: system_tree.Held) -> set[str]:
    """The live sandboxes of this instance that hold a tree of their own, asked of the
    store: a sandbox's local domain is listed by the sandbox, and has no node in the
    instance's tree until something gives it an address."""
    from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES

    store, out = engine.store, set()
    for node in held.tree.children(ROOT):
        if held.tree.live(node.path) and any(
                store.document_id_for(tenant_id=system_tree.TENANT, sandbox=node.name,
                                      name=name, msn_id=held.msn_id)
                for name in LOCAL_DOMAIN_NAMES):
            out.add(node.name)
    return out


def _title(tree: Any, path: tuple[int, ...], seated: Mapping[tuple[int, ...], Any]) -> str:
    """What a node is called on the page.

    A sandbox is called what its node is titled: that title follows the name the sandbox
    gives itself, and the sandbox's own tree shows the same one. Whoever is seated at it
    is named in the Seat column (:func:`_seat`). Any other node is called by the party
    seated there, by the title it stated or was given; else by its own."""
    node = tree.node(path)
    own = node.title if node is not None else ""
    if kind_of(tuple(path)) == "sandbox":
        return own
    party = seated.get(tuple(path))
    return (party.title if party is not None and party.title else "") or own


def _seat(party: Any, shown: str) -> str:
    """The Seat column: the party's rank, its title where the line is not already called
    that, and whether it has stated a profile."""
    if party is None:
        return ""
    named = f" ({party.title})" if party.title and party.title != shown else ""
    return party.rank + named + (", profile stated" if party.profiled else "")


def tree_panel(engine: Engine, held: system_tree.Held, query: Mapping[str, str], href: Href, *,
               beneath: tuple[int, ...] = ()) -> dict[str, Any]:
    """Every node at and beneath ``beneath`` (the whole tree when empty), in tree order. A
    source's address is a link that opens its document and a sandbox's opens the documents
    it holds; a sandbox's name, when the sandbox has a tree of its own, opens that tree."""
    tree = held.tree
    seated = _seats(engine, held)
    with_trees = _with_trees(engine, held)
    rows = []
    for node in sorted(tree.nodes, key=lambda each: each.path):
        if node.path[:len(beneath)] != beneath:
            continue
        found = resolving.resolve(tree, node.path)
        address = format_path(node.path)
        party = seated.get(node.path)
        shown = _title(tree, node.path, seated)
        stored_as: Any = _stored_as(found)
        if found.kind == "sandbox" and found.sandbox in with_trees and tree.live(node.path):
            stored_as = {"text": stored_as, "href": href(
                {**query, "tool": TREE_TOOL, "sandbox_filter": found.sandbox})}
        rows.append({
            "Address": ({"text": address, "href": href({**query, NODE_PARAM: address})}
                        if found.kind in ("source", "sandbox") and node.path != beneath
                        else address),
            "Title": shown,
            "Is": found.kind + ("" if tree.live(node.path) else ", retired"),
            "Stored as": stored_as,
            "Seat": _seat(party, shown),
            "Entries": _fill(party.entries, party.blank) if party is not None else "",
        })
    top = _title(tree, beneath or ROOT, seated)
    return {
        "tool_id": PANEL_ID,
        "tool_label": "This instance",
        "panel_payload": {
            "container": "record_table",
            "schema": TREE_SCHEMA,
            "title": top or "This instance",
            "count_label": f"{_count(len(rows))} node{'' if len(rows) == 1 else 's'}",
            "columns": list(TREE_COLUMNS),
            "column_kinds": {"Address": "path", "Stored as": "path"},
            "rows": rows,
            "row_count": len(rows),
            "filter": False,
            "note": ("Each line is a node of this instance's own tree: the instance, a sandbox, "
                     "a source (a document of a sandbox that has an address) or a version of "
                     "a source. A seat is a party that calls as itself. A sandbox's address "
                     "opens the documents it holds; its name opens the sandbox's own tree."),
        },
    }


def _is(document: Any, source: Any) -> str:
    """What one document of a sandbox is, in the words the page uses."""
    from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES

    name = str(document.canonical_name)
    if getattr(document, "is_anchor", False):
        return "the anchor: what this sandbox's documents are read by"
    if name in LOCAL_DOMAIN_NAMES:
        return "the sandbox's own tree"
    return "a source" if source is not None else "a document"


def _titles(tree_document: Any) -> dict[str, str]:
    """``{name: title}`` for the documents a sandbox's own tree files on a slot: such a
    document is stored under its slot's address, and its title is the slot's label."""
    from micyte.core.datum_ops import local_domain

    if tree_document is None:
        return {}
    log = local_domain.read_log(tree_document)
    return {slot: log.label_of(slot) for slot in log.slots() if not log.is_reserved(slot)}


def _tree_of(engine: Engine, held: system_tree.Held, sandbox: str) -> Any:
    """The sandbox's own tree, as the store holds it, or ``None``."""
    from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES

    store = engine.store
    for name in LOCAL_DOMAIN_NAMES:
        document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox=sandbox,
                                            name=name, msn_id=held.msn_id)
        if document_id:
            return store.read_authoritative_document(tenant_id=system_tree.TENANT,
                                                     document_id=document_id)
    return None


def held_panel(engine: Engine, held: system_tree.Held, found: resolving.Resolved,
               query: Mapping[str, str], href: Href) -> dict[str, Any] | None:
    """Every document the store holds for the sandbox at ``found``, each a link that opens
    it: at its own address when it has one, else from this sandbox's. ``None`` for a
    sandbox the store holds nothing for."""
    from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES

    documents = sorted(
        engine.store.read_documents_by_sandbox(
            tenant_id=system_tree.TENANT, sandbox=found.sandbox, msn_id=held.msn_id),
        key=lambda each: str(each.canonical_name))
    if not documents:
        return None
    titles = _titles(next((each for each in documents
                           if str(each.canonical_name) in LOCAL_DOMAIN_NAMES), None))
    at = format_path(found.path)
    rows = []
    for document in documents:
        name = str(document.canonical_name)
        source = resolving.named(held.tree, found.path, name)
        address = format_path(source.path) if source is not None else ""
        opens = ({**query, NODE_PARAM: address} if address
                 else {**query, NODE_PARAM: at, HELD_PARAM: name})
        called = (source.title if source is not None else "") or titles.get(name) or name
        rows.append({
            "Document": {"text": called, "href": href(opens)},
            "Is": _is(document, source),
            "Stored as": name,
            "Address": address,
            "Datums": _count(len(document.rows)),
        })
    return {
        "tool_id": PANEL_ID,
        "tool_label": "This instance",
        "panel_payload": {
            "container": "record_table",
            "schema": HELD_SCHEMA,
            "title": f"Documents of {found.sandbox}",
            "count_label": f"{_count(len(rows))} document{'' if len(rows) == 1 else 's'}",
            "columns": list(HELD_COLUMNS),
            "column_kinds": {"Stored as": "path", "Address": "path"},
            "rows": rows,
            "row_count": len(rows),
            "filter": False,
            "note": ("Every document this sandbox holds, by its title where it has one. One "
                     "that something outside the sandbox names has an address of its own; "
                     "the others are opened from here."),
        },
    }


def opening(engine: Engine, held: system_tree.Held | None, *, sandbox: str,
            document_id: str = "") -> dict[str, str] | None:
    """The query that opens, on this page, what a card's Open names: the document
    ``document_id`` (a canonical id) of ``sandbox``, or with no id the sandbox's documents.

    ``None`` when the page cannot open it: the store keeps no instance's tree, the tree
    numbers no such sandbox, or the id is not one of this instance's for that sandbox. A
    document is opened by its name, so an id a later write has replaced still opens what
    the sandbox holds under that name now."""
    from micyte.engine.local_domain import keeping

    node = resolving.named(held.tree, ROOT, sandbox) if held is not None and sandbox else None
    if node is None:
        return None
    at = format_path(node.path)
    if not document_id:
        return {NODE_PARAM: at}
    msn, owner, name = keeping.own_of(document_id)
    if not name or owner != sandbox or msn != held.msn_id:
        return None
    source = resolving.named(held.tree, node.path, name)
    if source is not None:
        return {NODE_PARAM: format_path(source.path)}
    return {NODE_PARAM: at, HELD_PARAM: name}


def _said(message: str, *, title: str = "This instance") -> dict[str, Any]:
    return {
        "tool_id": PANEL_ID,
        "tool_label": title,
        "panel_payload": {"container": "record_table", "schema": DOCUMENT_SCHEMA, "title": title,
                          "notice": message, "columns": [], "rows": [], "row_count": 0,
                          "empty_text": message},
    }


def _labels(group: reading.Group, taken: set[str]) -> list[str]:
    """A header for each column, each one once: two fields that share a name are told
    apart by their addresses."""
    out: list[str] = []
    for column in group.columns:
        label = column.label
        if label in taken or label in out:
            label = f"{label} [{column.reference}]"
        out.append(label)
    return out


def _group_payload(group: reading.Group, *, title: str) -> dict[str, Any]:
    titled = any(entry.title for entry in group.entries)
    labels = _labels(group, {ENTRY, TITLED})
    filled = group.filled
    listed = filled[-LISTED:]
    rows = []
    for entry in listed:
        row: dict[str, Any] = {ENTRY: entry.address}
        if titled:
            row[TITLED] = entry.title or ""
        for label, column, value in zip(labels, group.columns, entry.values, strict=True):
            row[label] = reading.shown(column, value)
        rows.append(row)
    # What the base says each field is, once a field however many columns it fills.
    says = {column.name: column.says for column in group.columns if column.says}
    note = "; ".join(f"{name}: {what}" for name, what in says.items())
    if note:
        note += "."
    if any(column.field == reading.MOMENT for column in group.columns):
        note += " A moment is shown as its time."
    if any(column.field == reading.TITLE for column in group.columns):
        note += " A title is shown as its text."
    notice = ""
    if len(listed) < len(filled):
        notice = (f"The last {_count(len(listed))} of {_count(len(filled))} filled entries are "
                  f"listed; those before {listed[0].address} are not.")
    return {
        "container": "record_table",
        "schema": DOCUMENT_SCHEMA,
        "title": title,
        "count_label": _tally(len(group.entries), group.blank),
        "notice": notice,
        "note": note.strip(),
        "columns": [ENTRY, *([TITLED] if titled else []), *labels],
        "column_kinds": {ENTRY: "path", **{
            label: "date" for label, column in zip(labels, group.columns, strict=True)
            if column.field == reading.MOMENT}},
        "rows": rows,
        "row_count": len(rows),
        "empty_text": "No entry is filled yet." if group.entries else "This group holds no entry.",
    }


_OTHER = {reading.REFERS: "refers to", reading.EMPTY: "holds nothing",
          reading.UNSAYABLE: "a row no call can say"}


def index_panels(engine: Engine, held: system_tree.Held | None, why: str,
                 query: Mapping[str, str], href: Href) -> list[dict[str, Any]]:
    """What the bare page draws above the tools: the whole tree, or why it cannot be drawn;
    nothing over a store that keeps no system tree (:func:`load` gives ``held`` and ``why``)."""
    if held is not None:
        return [tree_panel(engine, held, query, href)]
    return [_said(why)] if why else []


def node_panels(engine: Engine, held: system_tree.Held | None, why: str, node: str,
                query: Mapping[str, str], href: Href, *,
                document: str = "") -> tuple[str, list[dict[str, Any]]]:
    """The page's title and panels for the node ``node`` names (its path, as text), or for
    the document called ``document`` that the sandbox at that node holds."""
    if held is None:
        return "This instance", [_said(why or "This store keeps no instance's tree, so it has "
                                              "no node to open.")]
    try:
        path = parse_path(node)
    except MpiFormatError:
        return "This instance", [_said(f"{node!r} is not an address in this instance's tree.")]
    tree = held.tree
    try:
        check_node(path)
    except MpiFormatError:
        # A node of the system sandbox's own arranging (its meta, its classes, its objects)
        # is in that sandbox's tree, and is opened there.
        return "This instance", [_said(
            f"{format_path(path)} is not the address of the instance, a sandbox, a source or "
            "a version.")]
    found = resolving.resolve(tree, path)
    if found is None:
        return "This instance", [_said(f"This instance has no node {format_path(path)}.")]
    title = _title(tree, path, _seats(engine, held)) or format_path(path)
    at = format_path(path)
    if document:
        if found.kind != "sandbox":
            return title, [_said(f"{at} is not a sandbox. A document with no address of its "
                                 "own is opened from the sandbox that holds it.", title=title)]
        called = _titles(_tree_of(engine, held, found.sandbox)).get(document) or document
        return called, _document_panels(
            engine, held, sandbox=found.sandbox, document=document, title=called,
            where=f"{found.sandbox} / {document}, opened from {at}",
            missing=f"The sandbox {found.sandbox!r} at {at} holds no document named "
                    f"{document!r}.")
    if found.kind == "sandbox":
        listed = held_panel(engine, held, found, query, href)
        return title, [tree_panel(engine, held, query, href, beneath=path),
                       *([listed] if listed is not None else [])]
    if found.kind != "source":
        return title, [tree_panel(engine, held, query, href, beneath=path)]
    return title, _document_panels(
        engine, held, sandbox=found.sandbox, document=found.document, title=title,
        where=f"{at}, {found.sandbox} / {found.document}",
        missing=f"{at} names the document {found.document!r} of the sandbox "
                f"{found.sandbox!r}, and the store holds no such document.")


def _document_panels(engine: Engine, held: system_tree.Held, *, sandbox: str, document: str,
                     title: str, where: str, missing: str) -> list[dict[str, Any]]:
    """One document, read as a party's log is read: a table for each value group, then the
    datums that are not entries. ``missing`` is said when the store holds no such document."""
    store = engine.store
    document_id = store.document_id_for(tenant_id=system_tree.TENANT, sandbox=sandbox,
                                        name=document, msn_id=held.msn_id)
    held_document = store.read_authoritative_document(
        tenant_id=system_tree.TENANT, document_id=document_id) if document_id else None
    if held_document is None:
        return [_said(missing, title=title)]
    read = reading.read(held_document.rows, msl.load_base())
    panels = []
    for group in read.groups:
        name = title if len(read.groups) == 1 else f"{title}: group {group.layer}-{group.group}"
        panels.append({"tool_id": PANEL_ID, "tool_label": title,
                       "panel_payload": _group_payload(group, title=f"{name} ({where})")})
    if read.others:
        rows = [{"Datum": other.address, "Titled": other.title,
                 "What it is": _OTHER[other.what] + (
                     " " + ", ".join(other.references) if other.references else "")}
                for other in read.others]
        panels.append({"tool_id": PANEL_ID, "tool_label": title, "panel_payload": {
            "container": "record_table", "schema": DOCUMENT_SCHEMA,
            "title": f"{title}: datums that are not entries" if read.groups else f"{title} ({where})",
            "count_label": _count(len(rows)),
            "columns": ["Datum", "Titled", "What it is"],
            "column_kinds": {"Datum": "path"},
            "rows": rows, "row_count": len(rows), "filter": False,
        }})
    if not panels:
        panels.append(_said(f"The document at {where} holds no datum.", title=title))
    return panels


__all__ = ["DOCUMENT_SCHEMA", "HELD_PARAM", "HELD_SCHEMA", "LISTED", "NODE_PARAM", "PANEL_ID",
           "TREE_SCHEMA", "held_panel", "index_panels", "load", "node_panels", "opening",
           "tree_panel"]
