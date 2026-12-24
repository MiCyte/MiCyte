"""The system tree's rows: the nodes in a local domain document, the seats beside it.

**A node is a node of the tree.** The system tree is the local domain of the ``system``
sandbox, so a node beneath its sandboxes branch is one definition row of that document, as
every node of a local domain is: its address, its title, the glyph it wears. What it names
follows, each under the field the sandbox's numbering already has:

    a sandbox, a source    name           what it is stored under
    a version              source hash    what it fixes (the pair a source pin carries)
    any of them, retired   instant        when

The address is the arity (``micyte.core.mss.invariants``), so a retired node's row sits one
family higher than it did. Every reader of a local domain reads these rows as ordinary
nodes: it stops at the first pair after the glyph that is not a node reference
(``local_domain.trailing_refs``), and a writer that rewrites a row keeps such pairs
(``documents.write._trailing``). Nothing here is a second document or a second structure;
the anchor's ``lcl`` structure denotes the whole tree.

**A seat is a row of its own document**, ``seats``, in the same sandbox:

    4-7-k   the node, the party's title, the library it cites (instance, version, check),
            its type, when it was seated

The tree says what exists and the seats say who calls. A party's title is text of any
script (a frame's limit is the only one) and a node's is 64 characters a tree can draw, so
a stated title is the seat's. Empty is the empty text, as everywhere in a datum document.

A row this reader does not know is refused, never skipped: a node it dropped is an ordinal
the next mint would hand out again.

Pure: rows in, a tree out; and the seats' rows back. The markers are asked of the numbering
by field name. The rows of a node are WRITTEN by the engine
(``micyte.engine.local_domain.system_tree``), with the builder every verb of a tree mints
with.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from micyte.core.mpi import Cite, MpiFormatError, format_path, parse_path
from micyte.core.mpi.paths import check_cite, kind_of, node

from .tree import BRANCH_PATH, ROOT, Node, Path, Seat, SystemTreeError, Tree, check_tree

#: The document that keeps who is seated, beside the tree, in the system sandbox.
SEATS_DOCUMENT = "seats"
LAYER = 4
#: A seat row's value group: its seven pairs.
SEAT_GROUP = 7

_HASH_PREFIX = "sha256:"


@dataclass(frozen=True)
class Markers:
    """The reference each field is written under, in the numbering the sandbox speaks."""

    node: str
    title: str
    name: str
    hash: str
    instant: str
    msn: str
    number: str


#: The fields a tree's rows are written with, as the field registry names them and in the
#: order :class:`Markers` holds them.
FIELDS = ("lcl_id", "title", "name", "mss_source_binary", "instant", "msn_id", "nominal")


def markers_in(numbering: str) -> Markers:
    """The markers of ``numbering``. A numbering that lacks one of the fields cannot hold a
    system tree, and is refused by the field it lacks."""
    from micyte.core.datum_ops import field_registry as fr

    found = []
    for field in FIELDS:
        try:
            found.append(fr.marker_in(numbering, field))
        except KeyError:
            raise SystemTreeError(
                f"the numbering {numbering!r} has no {field} field, so a tree written in it "
                "cannot say what a system tree's nodes name") from None
    return Markers(*found)


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def bare_hash(digest: str) -> str:
    """A version's hash as its row holds it: the 64 hex digits."""
    text = _text(digest)
    bare = text[len(_HASH_PREFIX):] if text.startswith(_HASH_PREFIX) else text
    if len(bare) != 64 or bare.strip("0123456789abcdef"):
        raise SystemTreeError("a version's hash is 'sha256:' and 64 lowercase hex digits")
    return bare


def when(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise SystemTreeError(f"{what} is a whole number of seconds")
    return value


# --------------------------------------------------------------------------- #
# The nodes, in a local domain document
# --------------------------------------------------------------------------- #
def branch_of(lcl_document: Any) -> str:
    """The sandboxes branch of the tree ``lcl_document`` holds, as text; ``""`` when the
    tree has none, or is rooted anywhere but ``1``: a call's path starts at ``1`` and goes
    down the fourth branch, so a tree numbered otherwise is not an instance's own."""
    from micyte.core.datum_ops import local_domain as ld

    log = ld.read_log(lcl_document)
    wanted = format_path(BRANCH_PATH)
    return wanted if (log.root == format_path(ROOT) and log.sandbox_root == wanted) else ""


def definition(row: Any) -> tuple[str, list[Any]] | None:
    """``(node, head)`` when ``row`` defines a node, else ``None``."""
    from micyte.core.datum_ops import local_domain as ld

    raw = getattr(row, "raw", None)
    head = raw[0] if isinstance(raw, list) and raw and isinstance(raw[0], list) else None
    if head is None or not ld.is_definition_row(getattr(row, "datum_address", ""), head):
        return None
    return str(head[2]), list(head)


def _label(row: Any, head: list[Any]) -> str:
    from micyte.core.datum_ops.datum_resolve import decode_label

    raw = row.raw
    if len(raw) > 1 and isinstance(raw[1], list) and raw[1]:
        return _text(raw[1][0])
    return decode_label(head[4]) if len(head) >= 5 else ""


def _said(head: list[Any], where: str) -> list[tuple[str, Any]]:
    """The pairs a minted row carries after its title and the one glyph it may wear."""
    from micyte.core.datum_ops.refs import is_node_addr_reference, is_node_ref_marker

    pairs = [(str(head[i]), head[i + 1]) for i in range(5, len(head) - 1, 2)]
    if len(head) % 2 == 0:
        raise SystemTreeError(f"the row of {where} ends in half a pair")
    worn = [pair for pair in pairs
            if is_node_ref_marker(pair[0]) and is_node_addr_reference(pair[1])]
    if len(worn) > 1 or (worn and pairs[0] != worn[0]):
        raise SystemTreeError(f"the row of {where} points at more than the glyph it wears")
    return pairs[len(worn):]


def read_nodes(lcl_document: Any, markers: Markers) -> tuple[Node, ...]:
    """The instance and every node beneath the sandboxes branch, in tree order.
    :class:`SystemTreeError` for a tree that has no such branch."""
    if not branch_of(lcl_document):
        raise SystemTreeError("this tree has no sandboxes branch (1-4): it is a sandbox's "
                              "local domain, and not an instance's own tree")
    under = format_path(BRANCH_PATH) + "-"
    found: list[Node] = [Node(ROOT)]
    for row in getattr(lcl_document, "rows", ()) or ():
        defined = definition(row)
        if defined is None or not defined[0].startswith(under):
            continue
        where, head = defined
        try:
            path = node(parse_path(where))
            kind = kind_of(path)
        except MpiFormatError as exc:
            raise SystemTreeError(f"{where}: {exc}") from None
        said = _said(head, where)
        retired = None
        if said and said[-1][0] == markers.instant:
            retired = when(said[-1][1], f"when {where} was retired")
            said = said[:-1]
        wanted = markers.hash if kind == "version" else markers.name
        if len(said) != 1 or said[0][0] != wanted:
            raise SystemTreeError(
                f"the row of {where} does not say what a {kind} names, and only that")
        value = _text(said[0][1])
        found.append(Node(
            path, title=_label(row, head),
            name="" if kind == "version" else value,
            hash=_HASH_PREFIX + bare_hash(value) if kind == "version" else "",
            retired=retired))
    return tuple(sorted(found, key=lambda each: each.path))


# --------------------------------------------------------------------------- #
# The seats, in their own document
# --------------------------------------------------------------------------- #
def seat_rows(seats: Iterable[Seat], markers: Markers) -> tuple[Any, ...]:
    """The seats document's rows, each numbered in the order seated."""
    from micyte.core.datum_documents import AuthoritativeDatumDocumentRow

    order = (markers.node, markers.title, markers.msn, markers.node, markers.number,
             markers.number, markers.instant)
    rows = []
    for k, seat in enumerate(seats, start=1):
        address = f"{LAYER}-{SEAT_GROUP}-{k}"
        cite = seat.cite
        values = (format_path(seat.path), seat.title,
                  "" if cite is None or not cite.msn else format_path(cite.msn),
                  "" if cite is None else format_path(cite.node),
                  "" if cite is None else int(cite.check),
                  "" if cite is None else int(seat.type),
                  int(seat.seated))
        head: list[Any] = [address]
        for marker, value in zip(order, values, strict=True):
            head += [marker, value]
        rows.append(AuthoritativeDatumDocumentRow(
            datum_address=address, raw=[head, [f"seat {format_path(seat.path)}"]]))
    return tuple(rows)


def _seat_path(value: Any) -> Path:
    try:
        return node(parse_path(_text(value)))
    except MpiFormatError as exc:
        raise SystemTreeError(str(exc)) from None


def read_seats(rows: Iterable[Any], markers: Markers) -> tuple[Seat, ...]:
    """The seats the document's rows say, in the order seated. A row that is not a seat is
    refused, never skipped."""
    order = [markers.node, markers.title, markers.msn, markers.node, markers.number,
             markers.number, markers.instant]
    seats: list[tuple[int, Seat]] = []
    for row in rows:
        address = str(getattr(row, "datum_address", ""))
        parts = address.split("-")
        raw = getattr(row, "raw", None)
        head = raw[0] if isinstance(raw, list) and raw and isinstance(raw[0], list) else []
        if (len(parts) != 3 or not all(p.isdigit() for p in parts)
                or (int(parts[0]), int(parts[1])) != (LAYER, SEAT_GROUP)
                or [str(m) for m in head[1::2]] != order or len(head) != 2 * len(order) + 1):
            raise SystemTreeError(f"the row {address or '?'} is not a seat")
        path, title, msn, version, check, kind, seated = head[2::2]
        cite = None
        # A stated profile always names a version; its instance may be empty (this one).
        if version == "":
            if (msn, check, kind) != ("", "", ""):
                raise SystemTreeError(f"the seat row {address} states half a profile")
        else:
            if isinstance(check, bool) or not isinstance(check, int) \
                    or isinstance(kind, bool) or not isinstance(kind, int):
                raise SystemTreeError(f"the seat row {address} states half a profile")
            try:
                cite = check_cite(Cite(parse_path(_text(msn)) if msn else (),
                                       _seat_path(version), check))
            except MpiFormatError as exc:
                raise SystemTreeError(f"the seat row {address}: {exc}") from None
        if seated == "":
            raise SystemTreeError(f"the seat row {address} does not say when")
        seats.append((int(parts[2]), Seat(
            _seat_path(path), when(seated, "a seating"), _text(title), cite,
            kind if cite else 0)))
    return tuple(seat for _, seat in sorted(seats, key=lambda pair: pair[0]))


def read(lcl_document: Any, seat_rows_held: Iterable[Any], markers: Markers) -> Tree:
    """The tree a local domain document and a seats document say together, checked."""
    return check_tree(Tree(read_nodes(lcl_document, markers),
                           read_seats(seat_rows_held, markers)))


__all__ = ["FIELDS", "LAYER", "SEATS_DOCUMENT", "SEAT_GROUP", "Markers", "bare_hash", "branch_of",
           "definition", "markers_in", "read", "read_nodes", "read_seats", "seat_rows", "when"]
