"""The verbs that edit a sandbox's local domain: its types, its records and the tree itself.

Every verb here takes the STORE and the name of one sandbox in it. It loads that sandbox's
documents, changes rows, and commits every document of the act in one transaction, through
:mod:`micyte.engine.write_kernel`. None opens a store, and none decides who is asking: which
store this is, whose sandbox it is and whether the caller may write it are settled before the
call. Until 2026-12-09 these lived in a host's runtime and each opened the store from a path,
so they ran only where that host is installed.

**From a node of the tree: define a child TYPE, or create a RECORD under one.** The tree is
the navigation AND the selection for the editing surface, so the verbs it offers have to be
real write paths rather than one bespoke path per record type.

* :func:`define_type` mints a child on the TYPE marker. Fully generic — a type is nothing but a
  definition row, so this works at any type node in any sandbox. :func:`define_root_type` is
  the same act at the top of the tree.
* :func:`create_instance` mints a child on the INSTANCE marker AND appends the record row that
  gives it content. That second half cannot be generic without knowing the record's shape, and
  the shape comes from :func:`~micyte.core.datum_ops.record_spec.specs_for` — the built-in table
  plus whatever this sandbox's ``record_spec`` document declares.
* :func:`define_record_type` writes that declaration: a new container node carrying its VIEW
  marker, plus the field list, in data. It is what makes a new record type need no Python.
* :func:`save_instance` rewrites a record a node already has. It is the only verb of this
  family that mints nothing, so it touches a single document and leaves the tree and its
  anchor alone.
* :func:`delete_instance` removes that row, and the node too when dropping it leaves a valid
  tree. It asks for the record's title back and refuses outright when another row cites the node.
* :func:`delete_type` removes a type node, and with it the record type it declared when no other
  node still carries that token. ``define`` splits in two because minting a bare container and
  minting one that carries a VIEW marker plus a field list are different acts; deleting does not
  split, because what is removed is the NODE and the declaration follows it.

**The tree itself.** A node's ADDRESS is its parent chain, so a verb that reshapes the tree
re-keys every node it displaces, named or not.

* :func:`insert_node` puts a grouping node above a node; the node and its branch re-key
  beneath it.
* :func:`rename_node` retitles a node in place and moves nothing. :func:`retitled_tree` and
  :func:`retitled_slots` plan the same change without writing it, for a caller that commits a
  document beside the title.
* :func:`move_node` re-parents a node and :func:`delete_node` removes one. Each is told what
  becomes of the branch beneath, and neither has a default.

One function carries what follows a re-key (:func:`_restructure`): the anchor is recompiled,
the documents written against the tree are re-cited in the same write, and the writings and
files named by a slot that moved are renamed after it.

**Why the refusals are the interesting part.** A generic create path is only as safe as what it
declines to do:

* a parent that is not a TYPE gets nothing. An instance is a record, not a container, and an
  ``unmarked`` node is one the corpus has never classified — minting under either is how records
  end up somewhere nothing can read them back.
* a type with no ``rf.3-1-8`` VIEW marker takes no record. The VIEW marker is the corpus's own
  declaration that a node is an instance container and names the table the record appears in; a
  type without one has nowhere to put a record and no way to show it.
* a view whose records another verb already owns is refused BY NAME rather than reimplemented
  (:data:`~micyte.core.datum_ops.record_spec.OWNED_ELSEWHERE`). Those rows carry date stamps,
  minted batch nodes, amount nominals or a fixed positional shape that their own writers build;
  writing them generically here would be a second, subtly different writer for the same
  document.

The record shape itself lives in :mod:`micyte.core.datum_ops.record_spec`, shared with the
editor surface that builds the form from it — a form offering a field this writer would reject
is the class of bug that placement removes.
"""

from __future__ import annotations

import dataclasses
from typing import Any

from micyte.agro.doc_lib import (
    TENANT,
    LclBuilder,
    _as_rows,
    _encode_label_bits,
    _make_new_doc,
    _rebuild_document,
    _row,
)
from micyte.core.datum_ops import field_registry as _fr
from micyte.core.datum_ops import local_domain as _ld
from micyte.core.datum_ops.artifact import artifact_identity
from micyte.core.datum_ops.datum_resolve import (
    NODE_KIND_INSTANCE,
    NODE_KIND_TYPE,
    Markers,
    cited_cells,
    decode_label,
    iter_marker_pairs,
    node_kind_index,
    references_to_node,
    rekeyed_references,
    view_token_index,
)
from micyte.core.datum_ops.labels import retitled_raw
from micyte.core.datum_ops.node_addrs import parent_of

# The record shape lives in core so the writer here and the editor form in micyte.tools cannot
# disagree about it.
from micyte.core.datum_ops.record_spec import (
    OWNED_ELSEWHERE,
    RESERVED_DOCUMENTS,
    SPEC_DOCUMENT,
    SPEC_FIELD_FAMILY,
    SPEC_TYPE_FAMILY,
    Field,
    RecordSpec,
    build_record_head,
    build_spec_rows,
    load_specs,
    parse_field_lines,
    read_record,
    record_addresses,
    record_rows,
    reserved_token,
    spec_from_declaration,
    specs_for,
    validate_values,
)
from micyte.core.datum_ops.refs import is_title_blob
from micyte.core.document_naming import (
    is_canonical_document_id,
    parse_canonical_document_id,
)
from micyte.core.instance_baseline import LCL_DOCUMENT
from micyte.engine.write_kernel import (
    confirmation_ok,
    expected_confirmation,
)
from micyte.engine.write_kernel import hard_delete_safe as _hard_delete_safe
from micyte.engine.write_kernel import load_live as _load_live
from micyte.engine.write_kernel import next_idx as _next_idx
from micyte.engine.write_kernel import node_label as _lcl_label
from micyte.engine.write_kernel import numbering_of as _numbering_of
from micyte.engine.write_kernel import own_name as _own_name
from micyte.engine.write_kernel import owner_msn as _owner_msn
from micyte.engine.write_kernel import persist as _persist
from micyte.engine.write_kernel import recompiled_anchor as _recompiled_anchor
from micyte.engine.write_kernel import refusal as _err

#: The FALLBACK type/title pair — what a tree with no rows yet is written with. A tree that
#: already has rows is written with ITS markers (``LclBuilder.type_marker`` /
#: ``.title_marker``), because which ref spells a type is a fact about the anchor and the
#: only reader that can settle it is the document. `RF_TYPE`/`RF_TITLE` survive as the
#: farm-stack default and as the tokens two tests name.
RF_TYPE = _fr.marker_in(_fr.FARM, "txa_id")    # rf.3-1-1 — a node that other things hang off
#: A node that IS a record. Deliberately NOT discovered: the registrar numbering has no
#: instance marker at all (its ``lcl`` is a pure vocabulary, every node a type), so a
#: sandbox on that stack takes no records and `create_instance` there is refused earlier,
#: by the missing VIEW marker, rather than by inventing a ref for it here.
RF_INSTANCE = _fr.marker_in(_fr.FARM, "lcl_id")  # rf.3-1-5 — a node that IS a record
RF_TITLE = _fr.marker_in(_fr.FARM, "title")    # rf.3-1-2

#: Every family a definition row can live in — ``4-2`` a node, ``4-3`` a node carrying one
#: further lcl reference, ``4-4`` a node carrying both. One statement, read by every scan
#: here and by ``LclBuilder``; a scan that names only two goes blind to the third.

_MAX_LABEL_CHARS = 64  # TITLE_BITS // 8 — a longer title would be truncated on encode


# --------------------------------------------------------------------------- #
# Shared validation
# --------------------------------------------------------------------------- #
def _slug(text: Any) -> str:
    """``text`` as a node's name: lower case, an underscore for anything that is not a letter
    or a digit. It is not cut: a name too long to keep is refused (:func:`_too_long`)."""
    out = "".join(c if str(c).isalnum() else "_" for c in str(text or "").strip().lower())
    while "__" in out:
        out = out.replace("__", "_")
    return out.strip("_")


def _too_long(name: str) -> str:
    """Why ``name`` is too long to be a node's name, or the empty string.

    A node's name is kept in one title cell: 64 characters. Until 2026-12-24 ``_slug`` cut a
    longer one to 64 and the verb answered that it had made the node, under a name nobody
    typed. It is refused as a document's title is (``local_domain.checked_title``), with
    the overage named.
    """
    over = len(name) - _MAX_LABEL_CHARS
    if over <= 0:
        return ""
    return (f"this name is {len(name)} characters; a name holds at most {_MAX_LABEL_CHARS}. "
            f"Trim {over}.")


def _unnameable(name: str) -> str:
    """Why a node cannot be called ``name``, or the empty string: every verb that names a
    node asks here, so none keeps a name another would refuse."""
    return _too_long(name) or _not_plain(name)


def _not_plain(name: str) -> str:
    """Why ``name`` cannot be a node's name, or the empty string.

    A title is stored eight bits a character (``labels.encode_label_bits``), and ``_slug``
    keeps an accented letter because ``str.isalnum`` calls it a letter. Until 2026-12-24 such
    a name reached the encoder and the verb raised ``UnicodeEncodeError``: the page showed a
    programmer's error and the route answered 500. A name the store cannot hold is refused
    here, in a sentence that names the letters.
    """
    odd = sorted({c for c in name if not c.isascii()})
    if not odd:
        return ""
    return ("a name is kept in plain letters, digits and underscores, and this one holds "
            + ", ".join(odd) + "; spell it without")


def _unique_child_label(builder: LclBuilder, parent: str, base: str) -> str:
    """``base``, or ``base_2``/``base_3``… when the PARENT already has a child so titled.

    Scoped to the parent for the same reason `mint_child`'s reuse is: two contact lists in
    one tree may both hold an `acme_seeds`, and disambiguating against the whole tree would
    rename one of them for no reason.
    """
    if (parent, base.lower()) not in builder.child_label_to_node:
        return base
    index = 2
    while (parent, f"{base}_{index}".lower()) in builder.child_label_to_node:
        index += 1
    return f"{base}_{index}"


def _resolve_target(live: dict[str, Any], node: str, *, verb: str) -> tuple[Any, str, dict[str, str]]:
    """``(lcl_doc, error, kinds)`` — the node must exist and be a TYPE to take a child."""
    lcl = live[LCL_DOCUMENT]
    kinds = node_kind_index(lcl)
    if not node:
        return lcl, f"{verb} needs a node", kinds
    kind = kinds.get(node)
    if kind is None:
        return lcl, f"{node} is not a defined lcl node", kinds
    if kind != NODE_KIND_TYPE:
        return lcl, (f"{node} is marked {kind!r}; only a type node can take a "
                     f"{'child type' if verb == 'define_type' else 'record'}"), kinds
    # A CHILD IS READ BY WHERE IT HANGS (2026-12-11). The rule is the log's, and the card
    # that offers Child reads the same one: until then a child could be defined under the
    # root, under meta, in a listing or on the sandbox's own name, and each was read as
    # something nothing had made.
    return lcl, _ld.read_log(lcl).takes_no_child(node), kinds


def _write(store: Any, live: dict[str, Any], builder: LclBuilder,
           extra: list[tuple[str, Any, str, bool]] | None = None) -> None:
    """The two-document lcl write: rebuild the document, recompile the anchor, persist both."""
    new_lcl, lcl_hash = _rebuild_document(existing=live[LCL_DOCUMENT], overlay=builder.overlay,
                                          name=_own_name(live[LCL_DOCUMENT]))
    new_anchor, anchor_hash = _recompiled_anchor(live["anchor"], builder.node_set)
    _persist(store, live,
             [(LCL_DOCUMENT, new_lcl, lcl_hash, False),
              ("anchor", new_anchor, anchor_hash, True), *(extra or [])])


# --------------------------------------------------------------------------- #
# define_type
# --------------------------------------------------------------------------- #
def define_type(store: Any, *, sandbox_id: str, parent_node: str, label: str,
                msn_id: str = "", unique: bool = False) -> dict[str, Any]:
    """Mint a child TYPE under ``parent_node`` — how a vocabulary grows from the tree.

    Idempotent by LABEL by default: a vocabulary word already there is returned rather than
    minted twice, because a second definition row "makes a node's label order-dependent and
    its kind ambiguous".

    ``unique=True`` asks for the opposite and means it: the child is minted at a
    disambiguated label (``john_smith_2``) even when the parent already has one so
    titled. A vocabulary wants the reuse; an IDENTITY cannot have it — two contacts called
    John Smith are two people, and handing the second one the first one's node would merge
    them in every reader that resolves the node to a name. The caller says which it is
    doing, because nothing about a label tells them apart.
    """
    name = _slug(label)
    if not name:
        return _err("a type needs a label")
    if why := _unnameable(name):
        return _err(why)
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    _lcl, problem, _kinds = _resolve_target(live, parent_node, verb="define_type")
    if problem:
        return _err(problem)

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    if unique:
        name = _unique_child_label(builder, parent_node, name)
    existing = builder.child_label_to_node.get((parent_node, name.lower()))
    node = builder.mint_child(parent_node, name, builder.type_marker)
    if existing is not None:
        # Idempotent: the type is already there, so there is nothing to write.
        return {"ok": True, "node": node, "label": name, "created": False}

    _write(store, live, builder)
    return {"ok": True, "node": node, "label": name, "created": True}


def define_root_type(store: Any, *, sandbox_id: str, label: str,
                     msn_id: str = "") -> dict[str, Any]:
    """Mint a TOP-LEVEL type node — a second branch of the tree, beside ``1``.

    ``define_type`` grows a tree downward from a classified parent, and ``insert_node``
    grows it upward from anywhere except the root. Neither could grow it SIDEWAYS, so a
    tree seeded with one root had exactly one root forever — even though the corpus's
    largest lcl document, ``taxonomy/txa``, has four (``1 cytota``, ``2``, ``3``, ``4``).
    The shape was legal, live, and unwritable.

    **Refuses on an empty tree.** The first root is the BASELINE's to decide
    (``instance_baseline.seeded_local_domain_rows``, which reads its own row back through
    ``node_kind_index`` before shipping it and refuses a namespace that cannot express
    one). A verb that would happily create root ``1`` here would be a second, unchecked
    answer to a question one place already answers carefully.

    Idempotent by label among the roots, like ``define_type`` is within a parent.
    """
    name = _slug(label)
    if not name:
        return _err("a top-level branch needs a label")
    if why := _unnameable(name):
        return _err(why)
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    if not builder.node_set:
        return _err(
            "this local domain has no root yet, so there is no tree to add a branch to. "
            "Its first root is seeded when the sandbox is provisioned.")

    # The marker must be the one THIS anchor's namespace spells a type with — farm says
    # `txa_id`, registrar says `lcl_id` — and the honest way to learn it is to read what
    # the existing roots were written with, not to guess from the sandbox name.
    marker, problem = _root_type_marker(live[LCL_DOCUMENT], builder)
    if problem:
        return _err(problem)

    if builder.canonical:
        # ONE root (2026-09-08). "A top-level branch" on a canonical tree is a child of
        # `objects` — the same act the operator means, filed where the base structure
        # keeps the operator's tree. Same idempotency, under that parent.
        parent = builder.object_root
        if not parent:
            return _err("this local domain has no objects branch, so a top-level "
                        "branch has nowhere to go — rectify the base structure first")
        existing = builder.child_label_to_node.get((parent, name.lower()))
        node = builder.mint_child(parent, name, marker)
        if existing is not None:
            return {"ok": True, "node": node, "label": name, "created": False}
        _write(store, live, builder)
        return {"ok": True, "node": node, "label": name, "created": True, "under": parent}

    existing = builder.child_label_to_node.get((LclBuilder.ROOT_PARENT, name.lower()))
    node = builder.mint_root(name, marker)
    if existing is not None:
        return {"ok": True, "node": node, "label": name, "created": False}

    _write(store, live, builder)
    return {"ok": True, "node": node, "label": name, "created": True}


def _root_type_marker(lcl: Any, builder: LclBuilder) -> tuple[str, str]:
    """``(marker, error)`` — the field ref this tree's existing roots use for a TYPE.

    Read off the document rather than derived from the namespace, for the reason the
    baseline gives about its own seed: a marker that is defined but reads as the wrong
    KIND produces a node the editor cannot classify, and the only reader that can settle
    it is ``node_kind_index``. So the answer is "whatever the roots that already read as
    types were written with".
    """
    kinds = node_kind_index(lcl)
    roots = sorted(n for n in builder.node_set if "-" not in n)
    for row in _as_rows(lcl):
        node = _defined_node(row)
        if node in roots and kinds.get(node) == NODE_KIND_TYPE:
            head = list(row.raw[0])
            if len(head) >= 2:
                return str(head[1]), ""
    return "", (
        "no top-level node in this tree reads as a type, so there is nothing to copy the "
        "type marker from. Rectify the tree first (audit_lcl_node_kinds).")


# --------------------------------------------------------------------------- #
# create_instance
# --------------------------------------------------------------------------- #
def create_instance(store: Any, *, sandbox_id: str, type_node: str,
                    fields: dict[str, Any] | None = None, msn_id: str = "") -> dict[str, Any]:
    """Mint a RECORD under ``type_node`` and append the row that carries its content."""
    values = {str(k): str(v or "").strip() for k, v in (fields or {}).items()}
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    lcl, problem, _kinds = _resolve_target(live, type_node, verb="create_instance")
    if problem:
        return _err(problem)

    view = view_token_index(lcl).get(type_node, "")
    if not view:
        return _err(f"{type_node} carries no view marker, so it is not an instance container")
    if view in OWNED_ELSEWHERE:
        return _err(f"records of view {view!r} are written by {OWNED_ELSEWHERE[view]}, not here")
    # Built-ins plus whatever this sandbox's record_spec document declares, so a tenant-defined
    # container is created by the same path and refused by the same rules as a built-in one.
    spec = specs_for(live, sandbox_id=sandbox_id, msn_id=_owner_msn(live, msn_id)).get(view)
    if spec is None:
        return _err(f"no record spec for view {view!r}")

    problem = validate_values(spec, values)
    if problem:
        return _err(f"{view} {problem}")
    # A record's node is called by its title. `validate_values` has refused a title left out
    # or left blank; what is left is a type that declares no field at all, and a title with
    # nothing in it a node can be called by. Until 2026-12-09 the first raised `KeyError`
    # and the second minted a node labelled with nothing.
    if spec.title_field not in values:
        return _err(f"{view} declares no field that names a record, so none can be made")
    base = _slug(values[spec.title_field])
    if not base:
        return _err(f"{view} {spec.title_field} needs a letter or a digit to name the "
                    "record's node")

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    node, label, adopted = _adopt_or_mint(builder, live, spec, type_node=type_node, base=base)

    record, record_hash, document_name = _record_row(live, spec, node=node, label=label, values=values)
    _write(store, live, builder, [(document_name, record, record_hash, False)])
    return {"ok": True, "node": node, "label": label, "view": view, "adopted": adopted,
            "document": document_name, "datum_address": _last_address(record, spec)}


# --------------------------------------------------------------------------- #
# define_record_type — the field spec becomes data
# --------------------------------------------------------------------------- #
def define_record_type(store: Any, *, sandbox_id: str, parent_node: str, label: str,
                       fields: Any = "", msn_id: str = "") -> dict[str, Any]:
    """Declare a record type in DATA: a new container node plus its field list.

    This is what makes a new record type need no Python. It mints a child TYPE node carrying
    the ``rf.3-1-8`` VIEW marker in its own definition row — so the container declares itself
    the way every built-in one already does — and writes the shape into the ``record_spec``
    document, where :func:`create_instance` and the editor's form both read it back.

    The container is MINTED rather than stamped onto an existing node deliberately. Adding a
    pair to a live definition row mutates denoted data, and the operator flow this serves
    ("declare a record type here") wants a new container anyway.

    What it refuses is again the load-bearing part:

    * a parent that is not a TYPE — same gate as the other two verbs;
    * a token a bespoke reader already owns. ``contacts`` rows are read POSITIONALLY by
      the record-spec declared table; a tenant redeclaring that shape would leave the reader reading the
      right document with the wrong columns, which looks like corrupt data rather than a
      rejected write;
    * a token whose document name is already taken in this sandbox — a type named ``lcl``
      would otherwise write records into the node tree itself;
    * a redeclaration whose fields differ from the live one. Identical is idempotent; different
      is refused, because the rows already written under the old shape do not move.
    """
    token = _slug(label)
    if not token:
        return _err("a record type needs a name")
    if why := _unnameable(token):
        return _err(why)
    why = reserved_token(token)
    if why:
        return _err(f"cannot declare {token!r}: {why}")

    declared, problems = (parse_field_lines(fields) if isinstance(fields, str)
                          else _fields_from_list(fields))
    if problems:
        return _err("; ".join(problems))
    if not declared:
        return _err("a record type needs at least one field")

    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    _lcl, problem, _kinds = _resolve_target(live, parent_node, verb="define_record_type")
    if problem:
        return _err(problem)

    # Through the RESOLVER, not the name-keyed dict: the resolver consults (msn, sandbox)
    # first, which is the only thing that tells one instance's `system` sandbox from
    # another's. The declaration and the one already held are read in the SAME numbering,
    # or an identical re-declaration reads as a different one.
    namespace = _sandbox_namespace(live, sandbox_id, msn_id)
    spec = spec_from_declaration(token, declared, namespace=namespace)
    if spec.document in RESERVED_DOCUMENTS:
        return _err(f"{token!r} would write records into the {spec.document!r} document")

    existing_specs, _read_problems = load_specs(live.get(SPEC_DOCUMENT), namespace=namespace)
    if token in existing_specs:
        if existing_specs[token] != spec:
            return _err(f"{token!r} is already declared with different fields; "
                        "records already written under the old shape would not move")
        return {"ok": True, "token": token, "created": False,
                "node": _node_with_view(live[LCL_DOCUMENT], parent_node, token)}
    # A document that HOLDS something blocks the name; one holding nothing but its header is
    # what `delete_type` leaves behind (the store replaces documents, it has no delete), and
    # redeclaring reuses it. Without that narrowing the delete would be a one-way door.
    existing_document = live.get(spec.document)
    if existing_document is not None and not _document_is_empty(existing_document):
        return _err(f"this sandbox already has a {spec.document!r} document, "
                    "so a record type of that name would write into it")

    builder = LclBuilder(_as_rows(live[LCL_DOCUMENT]))
    node = builder.mint_child(parent_node, token, builder.type_marker,
                              extra=[(Markers.VIEW, _encode_label_bits(token))])

    spec_document, spec_hash = _spec_document(live, spec, token)
    _write(store, live, builder, [(SPEC_DOCUMENT, spec_document, spec_hash, False)])
    return {"ok": True, "token": token, "node": node, "created": True,
            "document": spec.document, "fields": [f.name for f in spec.fields]}


def _fields_from_list(fields: Any) -> tuple[tuple[Field, ...], list[str]]:
    """Accept an already-structured field list, so callers need not go through the text form."""
    lines = []
    for item in fields or ():
        if isinstance(item, str):
            lines.append(item)
            continue
        name = str((item or {}).get("name", "")).strip()
        lines.append(f"{name}{'*' if (item or {}).get('required') else ''} | "
                     f"{str((item or {}).get('label', '')).strip()}")
    return parse_field_lines("\n".join(lines))


def _node_with_view(lcl: Any, parent_node: str, token: str) -> str:
    """The child of ``parent_node`` already carrying this VIEW token, or ``""``."""
    views = view_token_index(lcl)
    return next((node for node, view in views.items()
                 if view == token and node.rpartition("-")[0] == parent_node), "")


def _spec_document(live: dict[str, Any], spec: RecordSpec, token: str) -> tuple[Any, str]:
    """Append this declaration to the sandbox's record_spec document, creating it when absent."""
    document = live.get(SPEC_DOCUMENT)
    rows = list(_as_rows(document)) if document is not None else []
    new_rows = build_spec_rows(
        spec, token,
        type_start=_next_idx(rows, SPEC_TYPE_FAMILY + "-"),
        field_start=_next_idx(rows, SPEC_FIELD_FAMILY + "-"),
    )
    rows += [_row(address, raw) for address, raw in new_rows]
    if document is not None:
        return _finalized(document, rows, SPEC_DOCUMENT)
    parsed = parse_canonical_document_id(str(live["anchor"].document_id))
    return _make_new_doc(SPEC_DOCUMENT, rows, metadata={},
                         sandbox=parsed.sandbox, msn_id=parsed.msn_id)


def _adopt_or_mint(builder: LclBuilder, live: dict[str, Any], spec: RecordSpec, *,
                   type_node: str, base: str) -> tuple[str, str, bool]:
    """Reuse an existing RECORD-LESS instance of this name, else mint a new one.

    The tree can promise a record no document holds — one sandbox was found carrying three
    suppliers under ``contacts`` with no contacts document at all. Without adoption, entering
    "Acme Seeds" again would mint a SECOND node beside the empty one and label it
    ``acme_seeds_2``, leaving the original orphaned forever and the tree showing two
    suppliers where there is one.

    Adoption is deliberately narrow. The candidate must be a child of this exact container,
    carry the same label, already be marked an INSTANCE, and have no row in the view's record
    document — so the only node that can be adopted is one that is already, unambiguously, this
    record with its content missing. Anything else mints, and the caller is told which happened.
    """
    existing = builder.child_label_to_node.get((type_node, base.lower()))
    if existing is not None and node_kind_index(live[LCL_DOCUMENT]).get(existing) == NODE_KIND_INSTANCE \
            and not record_addresses(live.get(spec.document), spec).get(existing):
        return existing, base, True
    label = _unique_child_label(builder, type_node, base)
    return builder.mint_child(type_node, label, RF_INSTANCE), label, False


def _record_row(live: dict[str, Any], spec: RecordSpec, *, node: str, label: str,
                values: dict[str, str]) -> tuple[Any, str, str]:
    """Append one record row to the spec's document, creating the document when absent.

    The head leads with the id-pair naming the lcl node, so the record is reachable FROM the
    tree; every reader of these documents already keys on that pair. Built by the core format
    so that this row and the one :func:`save_instance` rewrites cannot differ.
    """
    document = live.get(spec.document)
    rows = list(_as_rows(document)) if document is not None else [
        _row("0-0-1", [["0-0-1"], [spec.document]])
    ]
    address = f"{spec.row_family}-{_next_idx(rows, spec.row_family + '-') + 1}"
    rows.append(_row(address, [
        build_record_head(spec, address=address, node=node, values=values), [label]]))

    if document is not None:
        return (*_finalized(document, rows, spec.document), spec.document)
    parsed = parse_canonical_document_id(str(live["anchor"].document_id))
    made, made_hash = _make_new_doc(spec.document, rows, metadata={},
                                    sandbox=parsed.sandbox, msn_id=parsed.msn_id)
    return made, made_hash, spec.document


# --------------------------------------------------------------------------- #
# save_instance — editing a record that already exists
# --------------------------------------------------------------------------- #
def save_instance(store: Any, *, sandbox_id: str, node: str,
                  fields: dict[str, Any] | None = None, msn_id: str = "") -> dict[str, Any]:
    """Rewrite the record row a node already has, in place.

    Keyed by the lcl NODE, never by datum address. The node is the record's identity; the
    address is only where its row happens to sit, and letting a client name the address would
    make a stale cached position a write target.

    **A save touches exactly one document.** No node is minted, so the lcl document is not
    rebuilt and the anchor is not recompiled — which is what makes editing materially cheaper
    than creating, and keeps a routine edit away from the two documents that carry the tree.

    **A save never renames the node.** The record's node label is minted once and is what
    ``(parent, label)`` reuse, adoption and sibling-uniqueness key on; the DISPLAYED title is a
    field in the head, so editing it changes what every reader renders without touching the
    tree. Renaming here could collide with a sibling and would strand the adoption map.

    The refusals: a node that is not an INSTANCE, a container with no view or no spec, a view a
    bespoke route owns, an unknown or missing-required field, a node with no row yet (creating
    is ``create_instance``'s job — adoption already handles the record-less node, and inventing
    a row here would bypass it), and a node carrying MORE than one row, which is a corruption a
    blind rewrite would deepen rather than reveal.
    """
    values = {str(k): str(v or "").strip() for k, v in (fields or {}).items()}
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    lcl = live[LCL_DOCUMENT]
    kind = node_kind_index(lcl).get(node)
    if kind is None:
        return _err(f"{node} is not a defined lcl node")
    if kind != NODE_KIND_INSTANCE:
        return _err(f"{node} is marked {kind!r}; only a record can be saved")

    container = parent_of(node)
    view = view_token_index(lcl).get(container, "")
    if not view:
        return _err(f"{container} carries no view marker, so {node} has no record shape")
    if view in OWNED_ELSEWHERE:
        return _err(f"records of view {view!r} are edited by {OWNED_ELSEWHERE[view]}, not here")
    spec = specs_for(live, sandbox_id=sandbox_id, msn_id=_owner_msn(live, msn_id)).get(view)
    if spec is None:
        return _err(f"no record spec for view {view!r}")

    document = live.get(spec.document)
    found = read_record(document, spec, node)
    if found is None:
        return _err(f"{node} has no {view} record yet; create it from its container first")
    address, current = found
    duplicates = sum(1 for _a, found_node, _v in record_rows(document, spec) if found_node == node)
    if duplicates > 1:
        return _err(f"{node} has {duplicates} {view} rows; refusing to rewrite one of them")

    problem = validate_values(spec, values)
    if problem:
        return _err(f"{view} {problem}")

    changed = {name: value for name, value in values.items() if current.get(name, "") != value}
    original = next(r for r in _as_rows(document) if str(r.datum_address) == address)
    tail = original.raw[1] if isinstance(original.raw, list) and len(original.raw) > 1 else []
    rows = [_row(address, [build_record_head(spec, address=address, node=node, values=values), tail])
            if str(r.datum_address) == address else r
            for r in _as_rows(document)]
    updated, updated_hash = _finalized(document, rows, spec.document)
    _persist(store, live, [(spec.document, updated, updated_hash, False)])
    return {"ok": True, "node": node, "view": view, "document": spec.document,
            "datum_address": address, "changed": sorted(changed)}


# --------------------------------------------------------------------------- #
# delete_instance — retiring a record, and sometimes its node
# --------------------------------------------------------------------------- #
def _noted_nodes(store: Any, nodes: set[str], *, sandbox: str, msn_id: str,
                 lcl: Any = None) -> list[str]:
    """The nodes in ``nodes`` that hold a writing — whichever way this sandbox says so.

    The delete verbs ask before removing a node: a writing whose node is gone sits
    under a name a future insert can re-mint, which is an orphan wearing a valid name.

    The question is a cell in a document already loaded: does the node's definition row
    name a slot. A tree with no documents branch holds no writings, which is the honest
    answer rather than a fallback — the name-carried convention it used to check for went
    with the 2026-08-20 migration.
    """
    del store, sandbox, msn_id
    log = _ld.read_log(lcl) if lcl is not None else None
    if log is None or not log.meta_root:
        return []
    return [n for n in sorted(nodes) if log.slot_of(n)]


def delete_instance(store: Any, *, sandbox_id: str, node: str,
                    confirm: str = "", msn_id: str = "") -> dict[str, Any]:
    """Delete the record a node holds — and the node itself when the tree can spare it.

    **The row always goes; the node goes only if dropping it leaves a valid tree.** The
    lcl-SAMRAS magnitude requires child ordinals contiguous from 1 under every parent, so only a
    TAIL leaf can be removed: dropping an interior one leaves its container with ordinals
    ``[1, 3]`` and the recompile rejects the whole set. A node kept for that reason is not a
    leftover — it is exactly the record-less state :func:`create_instance` ADOPTS, so re-entering
    the record refills the node it already had. Which of the two happened is in the result,
    because a delete that sometimes leaves a node behind must not leave the operator guessing.

    **A node anything else cites is refused, not retired.** Retiring records would mean teaching
    every record reader to filter retired rows — a corpus-wide change, not a delete verb — so the
    honest answer is to stop and name the rows that point here.

    **The operator types the record's own title back.** This is the one verb here that destroys:
    the store replaces a document in place, so there is no earlier version to restore. Typed
    confirmation also fails closed on a stale pane, since a record renamed elsewhere no longer
    matches what the form asked for.
    """
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    lcl = live[LCL_DOCUMENT]
    kind = node_kind_index(lcl).get(node)
    if kind is None:
        return _err(f"{node} is not a defined lcl node")
    if kind != NODE_KIND_INSTANCE:
        return _err(f"{node} is marked {kind!r}; only a record can be deleted")

    container = parent_of(node)
    view = view_token_index(lcl).get(container, "")
    if not view:
        return _err(f"{container} carries no view marker, so {node} has no record shape")
    if view in OWNED_ELSEWHERE:
        return _err(f"records of view {view!r} are managed by {OWNED_ELSEWHERE[view]}, not here")
    spec = specs_for(live, sandbox_id=sandbox_id, msn_id=_owner_msn(live, msn_id)).get(view)
    if spec is None:
        return _err(f"no record spec for view {view!r}")

    document = live.get(spec.document)
    mine = [(address, values) for address, found, values in record_rows(document, spec)
            if found == node]
    if not mine:
        return _err(f"{node} has no {view} record to delete")
    if len(mine) > 1:
        return _err(f"{node} has {len(mine)} {view} rows; refusing to delete one of them")
    address, values = mine[0]

    builder = LclBuilder(_as_rows(lcl))
    beneath = sorted(n for n in builder.node_set if n.startswith(node + "-"))
    if beneath:
        return _err(f"{node} has {len(beneath)} node(s) beneath it ({beneath[0]} …); "
                    "delete those first")

    # Everything pointing at this node, minus the row being deleted (which names it by design).
    cited = [(name, cite) for name, cite in references_to_node(live, node)
             if (name, cite) != (spec.document, address)]
    if cited:
        shown = _listed((f"{name} {cite}" for name, cite in cited), sep=", ")
        return _err(f"{node} is referenced by {len(cited)} other row(s) — {shown}. "
                    "Delete those first.")

    expected = _confirm_text(spec, values, lcl, node)
    if not confirmation_ok(confirm, expected):
        return _err(f"type {expected!r} to confirm deleting this record")

    kept = [r for r in _as_rows(document) if str(r.datum_address) != address]
    trimmed, trimmed_hash = _finalized(document, kept, spec.document)
    updates = [(spec.document, trimmed, trimmed_hash, False)]

    node_removed, note = False, ""
    noted = _noted_nodes(
        store, {node}, sandbox=str(sandbox_id), msn_id=str(msn_id or ""), lcl=lcl)
    if noted:
        # The record goes; the NODE stays, because its writing lives under its id and
        # a removed node would orphan it — the same kept-node state the contiguity
        # rule produces, for the same reason: something still hangs off the address.
        note = (f"{node} keeps its place in the tree — it holds a note. The record is "
                "gone; delete the note to let the node go too.")
    elif _hard_delete_safe(builder.node_set, {node}):
        new_lcl_rows = [r for r in _as_rows(lcl) if _defined_node(r) != node]
        new_lcl, lcl_hash = _finalized(lcl, new_lcl_rows)
        new_anchor, anchor_hash = _recompiled_anchor(live["anchor"], builder.node_set - {node})
        updates += [(LCL_DOCUMENT, new_lcl, lcl_hash, False),
                    ("anchor", new_anchor, anchor_hash, True)]
        node_removed, note = True, f"{node} was removed from the tree"
    else:
        # Said to a person at the page, who is shown it (2026-12-24): what was kept, why in
        # the tree's own terms, and what the empty node is good for.
        note = (f"{node} is not the last child of {container}, so the node was kept: taking "
                f"it out would leave a gap in the numbering under {container}. The record is "
                "gone and the node is empty. Entering a record of this name again takes the "
                "node back.")

    _persist(store, live, updates)
    return {"ok": True, "node": node, "view": view, "document": spec.document,
            "datum_address": address, "node_removed": node_removed, "note": note}


def _confirm_text(spec: RecordSpec, values: dict[str, str], lcl: Any, node: str) -> str:
    """What the operator has to type: the record's title, else its node label, else the node.

    The record's own title is what the pane shows them, so it is what the form asks for. Built by
    the SAME helper the Objects panel's delete uses, so the two surfaces cannot drift into two
    similar-but-different confirmation rules — one of which would end up being the weak one.
    """
    return expected_confirmation(values.get(spec.title_field, ""), _lcl_label(lcl, node), node)


# --------------------------------------------------------------------------- #
# delete_type — undeclaring a record type, and removing the container it lived on
# --------------------------------------------------------------------------- #
def delete_type(store: Any, *, sandbox_id: str, node: str,
                confirm: str = "", msn_id: str = "") -> dict[str, Any]:
    """Remove a type node — and the record type it declared, when it was the last to carry it.

    :func:`define_record_type` refuses to redeclare a token with different fields, because rows
    written under the old shape do not move. That is the right refusal and it is also why this
    verb has to exist: without it, a type declared with the wrong fields is permanent.

    **The node must be one the tree can spare, or the whole delete is refused.** This is where a
    type differs from a record. For a record, "row gone, node kept" is a real half — the record no
    longer exists and the node is exactly the slot :func:`create_instance` adopts. A type has no
    such half: keeping the node with its VIEW marker and its declaration means nothing was
    deleted, while removing the declaration and keeping the marker would leave a container
    pointing at a shape nothing defines, which ``create_instance`` then refuses. So the
    lcl-SAMRAS contiguity rule becomes a refusal here rather than a partial success, and it names
    the later siblings that would have to go first.

    **Content is a CITATION, so "is it empty?" is one question rather than four.** A record row,
    an ``object_profiles`` row and a ``farm_profile`` feature all name their node on a
    ``Markers.NODE_REF`` marker — that is what "organized foremost by lcl node address" means in
    practice. So a descendant is an empty husk iff it is an INSTANCE nothing cites, and those are
    swept with the container: they are the record-less slots :func:`delete_instance` leaves
    behind, and a slot inside a container that is going away has nothing left to refill it.
    Anything else — a child type, an unclassified node, a node something cites — is NAMED and
    refused, because sweeping it would destroy data the operator never asked about.

    **The declaration goes only when no node still carries the token.** The spec is keyed by VIEW
    token rather than by node precisely so two containers can share one declaration, so the last
    carrier is the one that takes it. That also makes the built-in floor safe by construction:
    ``contacts`` is declared in Python, so there are no rows to remove and the built-in survives
    its container.
    """
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    lcl = live[LCL_DOCUMENT]
    kinds = node_kind_index(lcl)
    kind = kinds.get(node)
    if kind is None:
        return _err(f"{node} is not a defined lcl node")
    if kind != NODE_KIND_TYPE:
        return _err(f"{node} is marked {kind!r}; only a type node can be deleted here"
                    + (" — a record is deleted by delete_instance"
                       if kind == NODE_KIND_INSTANCE else ""))
    if not parent_of(node):
        return _err(f"{node} is the root of this tree, not a type inside it")

    views = view_token_index(lcl)
    view = views.get(node, "")
    if view in OWNED_ELSEWHERE:
        return _err(f"{view!r} containers are managed by {OWNED_ELSEWHERE[view]}, not here")

    builder = LclBuilder(_as_rows(lcl))
    husks, blocked = _husks_and_blockers(live, builder.node_set, kinds, node)
    if blocked:
        return _err(f"{node} still holds {len(blocked)} node(s) — {_listed(blocked)}. "
                    "Delete those first.")

    cited = references_to_node(live, node)
    if cited:
        shown = _listed((f"{name} {address}" for name, address in cited), sep=", ")
        return _err(f"{node} is referenced by {len(cited)} row(s) — {shown}. "
                    "Delete those first.")

    drop = {node, *husks}
    noted = _noted_nodes(store, drop, sandbox=str(sandbox_id),
                         msn_id=str(msn_id or ""), lcl=lcl)
    if noted:
        # A deleted node's writing would be ORPHANED under a name a future insert can
        # re-mint — refused rather than swept, because a writing is the operator's.
        return _err(f"{', '.join(noted)} hold(s) a note — delete the note(s) first")
    if not _hard_delete_safe(builder.node_set, drop):
        later = _later_siblings(builder.node_set, node)
        return _err(
            f"{node} is not the last child of {parent_of(node)}"
            + (f" ({len(later)} after it: {_listed(later, sep=', ')})" if later else "")
            + f", so taking it out would leave a gap in the numbering under {parent_of(node)}. "
              "Delete those first, or leave this one in place.")

    # The declaration is this token's only if nothing that SURVIVES still carries it.
    declared, _problems = load_specs(live.get(SPEC_DOCUMENT))
    spec = declared.get(view) if view else None
    still_carried = sorted(n for n, token in views.items() if token == view and n not in drop)

    updates: list[tuple[str, Any, str, bool]] = []
    notes: list[str] = []
    declaration_removed = False
    if spec is not None and not still_carried:
        stray = [address for address, _n, _v in record_rows(live.get(spec.document), spec)]
        if stray:
            return _err(f"the {spec.document} document still holds {len(stray)} row(s) "
                        f"({_listed(stray, sep=', ')}) naming nodes outside this container; "
                        "delete those records first")
        gone = _declaration_rows(live.get(SPEC_DOCUMENT), view)
        if gone:
            kept = [r for r in _as_rows(live[SPEC_DOCUMENT])
                    if str(r.datum_address) not in gone]
            trimmed, trimmed_hash = _finalized(live[SPEC_DOCUMENT], kept, SPEC_DOCUMENT)
            updates.append((SPEC_DOCUMENT, trimmed, trimmed_hash, False))
            declaration_removed = True
            notes.append(f"the {view!r} record type is no longer declared")
            if spec.document in live:
                notes.append(f"the {spec.document} document is left empty — declaring {view!r} "
                             "again will reuse it rather than mint a second one")
    elif spec is not None:
        notes.append(f"{view!r} is still declared: {', '.join(still_carried)} carries it")

    expected = expected_confirmation(_lcl_label(lcl, node), node)
    if not confirmation_ok(confirm, expected):
        return _err(f"type {expected!r} to confirm deleting this type")

    new_lcl_rows = [r for r in _as_rows(lcl) if _defined_node(r) not in drop]
    new_lcl, lcl_hash = _finalized(lcl, new_lcl_rows)
    new_anchor, anchor_hash = _recompiled_anchor(live["anchor"], builder.node_set - drop)
    updates += [(LCL_DOCUMENT, new_lcl, lcl_hash, False), ("anchor", new_anchor, anchor_hash, True)]

    if husks:
        notes.insert(0, f"{len(husks)} record-less node(s) beneath it went with it "
                        f"({_listed(husks, sep=', ')})")
    _persist(store, live, updates)
    return {"ok": True, "node": node, "view": view, "swept": husks,
            "declaration_removed": declaration_removed,
            "document": spec.document if spec is not None else "",
            "note": "; ".join(notes)}


# --------------------------------------------------------------------------- #
# Restructuring: one re-key, and the writings that follow it
# --------------------------------------------------------------------------- #
#: Verbs that RESHAPE the tree state which of the nodes below move with the one being
#: acted on. The operator asked to be asked (2026-08-19): "if moving or deleting a pop up
#: should ask if the user wishes the nodes below it to follow or shift up/be deleted".
#: The dialog is the affordance; these constants are the contract, and the verbs below
#: refuse a request that names neither — a default here would decide the destructive
#: question on the operator's behalf, silently, in the one place that cannot be undone.
DESCENDANTS_FOLLOW = "follow"
DESCENDANTS_PROMOTE = "promote"
DESCENDANTS_DELETE = "delete"

MOVE_DESCENDANTS = (DESCENDANTS_FOLLOW, DESCENDANTS_PROMOTE)
DELETE_DESCENDANTS = (DESCENDANTS_DELETE, DESCENDANTS_PROMOTE)


def _subtree(node_set: set[str], node: str) -> list[str]:
    """``node`` and everything beneath it, shallowest first."""
    return sorted((n for n in node_set if n == node or n.startswith(node + "-")),
                  key=lambda n: (n.count("-"), n))


def _ordinal(address: str) -> int:
    try:
        return int(address.rpartition("-")[2] or address)
    except ValueError:
        return 0


def _next_child_ordinal(node_set: set[str], parent: str) -> int:
    """The first free ordinal under ``parent`` — where a moved branch lands."""
    used = [_ordinal(n) for n in node_set if parent_of(n) == parent]
    return (max(used) + 1) if used else 1


def _child(parent: str, ordinal: int) -> str:
    """``parent-ordinal``, or the bare ordinal when the parent is the tree itself."""
    return f"{parent}-{ordinal}" if parent else str(ordinal)


def _reslot(node_set: set[str], parent: str, *, removed: int, inserted: int) -> dict[str, str]:
    """Where ``parent``'s later children move when the one at ``removed`` is replaced by
    ``inserted`` nodes.

    The lcl-SAMRAS magnitude compiles from contiguous child ordinals, so a node cannot
    simply vanish from the middle of a row of siblings: everything after it (with its whole
    subtree) shifts. ``inserted=0`` closes the gap — the "shift up" the operator named.
    ``inserted=c`` is what promoting a node's ``c`` children into its place costs the
    siblings that follow.

    This is why these verbs exist beside ``delete_type`` rather than inside it: that verb has
    no re-key, so the only honest answer it can give about a middle sibling is no.
    """
    delta = inserted - 1
    mapping: dict[str, str] = {}
    if delta == 0:
        return mapping
    for sibling in sorted((n for n in node_set if parent_of(n) == parent), key=_ordinal):
        index = _ordinal(sibling)
        if index <= removed:
            continue
        moved = _child(parent, index + delta)
        for member in _subtree(node_set, sibling):
            mapping[member] = moved + member[len(sibling):]
    return mapping


def _promoted(node_set: set[str], node: str) -> dict[str, str]:
    """Where ``node``'s children land when they take its place among its own siblings.

    The second half of the operator's question: the branch does not follow and it is not
    destroyed — it rises. ``2-1``'s children become ``2-1``, ``2-2``… and what was ``2-2``
    moves out of their way (:func:`_reslot`).
    """
    parent = parent_of(node)
    base = _ordinal(node)
    mapping: dict[str, str] = {}
    for offset, child in enumerate(sorted(
            (n for n in node_set if parent_of(n) == node), key=_ordinal)):
        landing = _child(parent, base + offset)
        for member in _subtree(node_set, child):
            mapping[member] = landing + member[len(child):]
    return mapping


def _retitled(row: Any, label: str) -> Any:
    """``row`` with its TITLE magnitude and its tail label rewritten.

    BOTH, because the two are read by different consumers: the tree picture decodes the
    head's title cell, while ``_lcl_label`` and ``LclBuilder`` read the tail. Writing one
    and not the other gives a node two names and makes "type what you see" a coin toss —
    the same trap ``_object_name`` documents one document over.
    """
    head = list(row.raw[0])
    # Slot 3 by POSITION, not by marker name: a definition head is
    # ``[self, node_marker, node, title_marker, bits, ...]``, and which ref spells the
    # title varies by anchor (`rf.3-1-2` in the farm stack, `rf.3-1-3` in the registrar's).
    # Matching on the farm constant silently retitled nothing in a registrar-numbered
    # sandbox while still rewriting the tail — a node with two names, which is the exact
    # trap this function exists to close.
    if len(head) >= 5 and is_title_blob(head[4]):
        head[4] = _encode_label_bits(label)
    # The tail's first element becomes the label; the rest of the tail and any sidecar are kept.
    # One rule with the workbook's RenameNode, which dropped both until 2026-11-03
    # (labels.retitled_raw).
    return dataclasses.replace(row, raw=retitled_raw(row.raw, head, label))


def _rekeyed_rows(lcl: Any, *, mapping: dict[str, str], dropped: set[str]) -> list[Any]:
    """The lcl's definition rows with ``mapping`` applied and ``dropped`` removed.

    The SAME scan the builder reads and the anchor recompiles from, for the reason
    :func:`_defined_node` states: a removal computed over a different set of rows than the
    magnitude is computed from is how the two stop agreeing.

    THREE cells can move, not one:

    * the node's own address (``head[2]``) — what a re-key has always meant;
    * the POINTER (``head[6]``) — a node denoting a document names a slot, and a re-key
      that moved the slot while leaving the pointer would leave the node denoting a
      document that no longer has that address;
    * an ANSWER's TITLE — an answer's slot is titled ``<node> <option>``, so when the node
      moves the title has to move with it or the answer stops being about anything.
    """
    out: list[Any] = []
    for row in _as_rows(lcl):
        defined = _defined_node(row)
        if defined and defined in dropped:
            continue
        if defined:
            head = list(row.raw[0])
            changed = False
            if defined in mapping and mapping[defined] != defined:
                head[2] = mapping[defined]
                changed = True
            # EVERY trailing reference, not the first: a `4-4` row carries a glyph at
            # index 6 and the document it denotes at index 8, and following only one of
            # them leaves the other pointing at an address that has moved.
            for index in range(6, len(head), 2):
                cell = str(head[index])
                if cell in mapping and mapping[cell] != cell:
                    head[index] = mapping[cell]
                    changed = True
            if changed:
                row = dataclasses.replace(row, raw=[head, *list(row.raw[1:])])
            row = _reanswered(row, mapping)
        out.append(row)
    return out


def _reanswered(row: Any, mapping: dict[str, str]) -> Any:
    """``row`` retitled when it is an ANSWER whose node moved, else ``row`` untouched.

    An answer is a document slot titled ``<node> <option>`` — the operator's own naming,
    carried in the title cell rather than in a filename since the local domain log. It is
    the one label in the tree that MEANS an address, so it is the one label a re-key has to
    rewrite. Prose is left alone by construction: :func:`parse_slot_title` refuses anything
    whose left half is not a bare address and whose right half is not one word.
    """
    tail = row.raw[1] if isinstance(row.raw, list) and len(row.raw) > 1 else []
    label = str(tail[0]).strip() if isinstance(tail, list) and tail else ""
    node, option = _ld.parse_slot_title(label)
    if not node or node not in mapping or mapping[node] == node:
        return row
    return _retitled(row, _ld.slot_title(mapping[node], option))


def _sandbox_documents(store: Any, *, sandbox: str, msn_id: str) -> dict[str, str]:
    """``{name: document_id}`` for every document in one sandbox. See
    :func:`micyte.tools._sandboxes.sandbox_document_names`, which owns the query."""
    from micyte.host import sandbox_document_names

    return sandbox_document_names(
        store, tenant_id=TENANT, sandbox=sandbox, msn_id=msn_id)


def _document_moves(
    names: Any, *, mapping: dict[str, str], dropped: set[str], log: Any,
) -> tuple[dict[str, str], list[str]]:
    """``(renames, deletions)`` over document NAMES, for a node re-key.

    A document is named by the SLOT it hangs on, so it moves only when the slot moves — a
    node being re-keyed changes nothing about the document it denotes, only about the
    pointer, which :func:`_rekeyed_rows` has already rewritten.

    The name-carried convention (``note_2-1-3`` / ``note_2-1-3_yes``) was the other half
    of this function for one day. It is gone with the 2026-08-20 migration, which left no
    document named that way anywhere on the corpus.
    """
    renames: dict[str, str] = {}
    deletions: list[str] = []
    if not getattr(log, "meta_root", ""):
        return renames, deletions
    for name in names:
        if not _ld.is_node_address(name):
            continue
        if name in dropped:
            deletions.append(name)
        elif name in mapping and mapping[name] != name:
            renames[name] = mapping[name]
    return renames, sorted(deletions)


def _rename_conflicts(existing: Any, renames: dict[str, str], deletions: Any) -> list[str]:
    """Names a batch of renames would land on that nothing frees. Empty is the good case.

    ``insert_node`` got away with "deepest first" because its mapping only ever pushes
    names further down. A move or a delete shifts siblings sideways, so the general
    question has to be answered — and the answer is that ORDER is the wrong frame: the
    renames are applied in one transaction against the planned END STATE, so a name freed
    by any step in the batch is free for every step in it. What is left to check is a name
    held by a document that is NOT moving, which no amount of ordering could free.
    """
    freed = set(renames) | set(deletions)
    settled = set(existing) - freed
    return sorted(new for new in renames.values() if new in settled)


def _follow_references(
    store: Any, *, sandbox: str, msn_id: str, mapping: dict[str, str], documents: dict[str, str],
) -> tuple[list[str], list[str]]:
    """Rewrite every writing that IS a re-keyed address. Returns what moved, and what did not.

    A writing whose whole text is a node address is a REFERENCE — that is what makes the
    ``actions`` vocabulary work, and it is why a triage decision is an address rather than
    a word. Nothing followed those across a re-key: `_restructure` moved the definition
    rows and renamed the documents, and a writing saying ``3-1`` went on saying ``3-1``
    after ``3 actions`` became ``4 actions``. Measured as the reason the root migration
    could not have been run safely before this existed.

    Only an EXACT match is rewritten. "3-1, because the survey said so" is prose with an
    address at the top, and rewriting it would be editing somebody's sentence.

    ``msn_id`` is whose sandbox this is, and the writings are read with THAT instance in
    scope, whoever called. A sandbox numbered by a claim its own instance made is read in
    that numbering only there; read with nobody in scope, or with a host's operator, none
    of its writings is an address and nothing follows (measured on a working store: three
    references in one sandbox, found only with its instance in scope).

    A writing that could not be rewritten is said in the second list. It was counted as
    rewritten when the writer's answer went unread.
    """
    from micyte.core import archetypes as arc
    from micyte.engine.local_domain.notes import save_note, scoped
    from micyte.tools.note_books import NOTE_ARCHETYPE, note_text

    moved: list[str] = []
    left: list[str] = []
    if not mapping:
        return moved, left
    library = store.read_documents_by_sandbox(
        tenant_id=TENANT, sandbox=arc.ARCHETYPE_SANDBOX)
    archetype = arc.registry_for(library).get(NOTE_ARCHETYPE)
    wanted = set(documents)
    with scoped(msn_id):
        for document in store.read_documents_by_sandbox(
                tenant_id=TENANT, sandbox=sandbox, msn_id=msn_id,
                max_payload_bytes=_REFERENCE_SCAN_BUDGET):
            try:
                name = parse_canonical_document_id(str(document.document_id)).name
            except Exception:
                continue
            if name not in wanted:
                continue
            target = note_text(document, sandbox=sandbox, archetype=archetype).strip()
            if not _ld.is_node_address(target):
                continue
            if target not in mapping or mapping[target] == target:
                continue
            answer = save_note(store, sandbox_id=sandbox, msn_id=msn_id, name=name,
                               text=mapping[target], tenant_id=TENANT)
            if answer.get("ok"):
                moved.append(f"{name}: {target} -> {mapping[target]}")
            else:
                left.append(f"{name} still says {target}, which is {mapping[target]} now: "
                            f"{answer.get('error')}")
    return sorted(moved), sorted(left)


#: A document read for the reference scan is skipped over this budget rather than loaded —
#: the same reason `list_notes` caps: a sandbox may hold a 27 MB address table, and reading
#: it to discover it is not a one-line reference would cost 27 MB to say so.
_REFERENCE_SCAN_BUDGET = 2_000_000


def _follow_writings(
    store: Any, *, sandbox: str, msn_id: str, mapping: dict[str, str], dropped: set[str],
    log: Any = None,
) -> dict[str, Any]:
    """Move and remove the documents a re-key implies. Run AFTER the structure persists.

    A failure here is REPORTED, not rolled back — the same posture ``insert_node`` took and
    for the same reason: the structure is already authoritative, and a document under a
    stale name still exists and can be renamed by hand, while an unwound tree cannot be
    un-unwound.
    """
    from micyte.engine.documents.rename import rename_documents

    documents = _sandbox_documents(store, sandbox=sandbox, msn_id=msn_id)
    renames, deletions = _document_moves(
        documents, mapping=mapping, dropped=dropped, log=log)
    report: dict[str, Any] = {"renamed": [], "deleted": [], "failures": [],
                              "rereferenced": []}
    for name in deletions:
        try:
            store.delete_single_document_efficient(
                tenant_id=TENANT, document_id=documents[name])
            report["deleted"].append(name)
        except Exception as exc:  # pragma: no cover - defensive
            report["failures"].append(f"{name}: {exc}")
    # ONE pass for every document that moves. Renaming them one at a time re-read and
    # rewrote the whole catalog per document — measured at 6-8 seconds and ~300 MB each
    # on a copy of a working store, so a branch carrying ten writings would have cost
    # a minute and a gigabyte. `_rename_conflicts` has already proved no target is held by
    # something that is not moving, which is what makes one transaction safe.
    blocked = _rename_conflicts(documents, renames, deletions)
    if blocked:
        report["failures"].append(
            "these names are held by documents that are not moving: " + ", ".join(blocked))
        return report
    try:
        outcomes = rename_documents(
            store, tenant_id=TENANT,
            renames=[(documents[old], new) for old, new in sorted(renames.items())])
        report["renamed"] = [{"from": entry["from"], "to": entry["to"]}
                             for entry in outcomes]
    except (ValueError, KeyError) as exc:
        report["failures"].append(f"{', '.join(sorted(renames))}: {exc}")
    survivors = {renames.get(name, name): document_id
                 for name, document_id in documents.items() if name not in deletions}
    try:
        report["rereferenced"], left = _follow_references(
            store, sandbox=sandbox, msn_id=msn_id, mapping=mapping, documents=survivors)
        report["failures"] += left
    except Exception as exc:  # pragma: no cover - defensive
        report["failures"].append(f"references: {exc}")
    return report


def _holds_a_document(store: Any, lcl: Any, *, sandbox: str, msn_id: str, node: str) -> bool:
    """The LEAF RULE's one question: does ``node`` say something of its own?

    A node holding a writing takes no children — a node either GROUPS or SAYS. The answer
    is a cell in a document already loaded.
    """
    del store, sandbox, msn_id
    return bool(_ld.read_log(lcl).slot_of(node))


def _documents_on(store: Any, lcl: Any, *, sandbox: str, msn_id: str, nodes: Any) -> list[str]:
    """Every document NAME a delete of ``nodes`` would destroy, sorted.

    The list the confirmation names, so the dialog asks for exactly what the gate expects.
    Under the log a node's document is its slot — and deleting the node does NOT delete the
    document, because the slot lives on the meta branch and survives its pointer. What a
    delete destroys there is any SLOT inside the dropped subtree.
    """
    del store, sandbox, msn_id
    dropped = set(nodes)
    return sorted(slot for slot in _ld.read_log(lcl).slots() if slot in dropped)


def _sandbox_namespace(live: dict[str, Any], sandbox_id: str, msn_id: str) -> str:
    """The numbering this sandbox's rows are written in, as the writers resolve it.

    `namespace_for_sandbox` answers the (msn, sandbox) claim — the hand table OR one an
    install or the provisioner registered from the instance's config — and then the name.
    Only when nothing names the sandbox (a fixture's) is it FARM. The guard this replaced
    asked the two static tables directly and so missed every REGISTERED claim: a sandbox
    provisioned since (registrar-numbered) was read as FARM, its `lcl_id` cells
    (`rf.3-1-13`) went unseen, and a delete re-pointed its profiles silently (2026-11-21,
    on a copy of a working store).

    Asked through the kernel since 2026-12-09, which asks for the PAIR the tree was loaded
    from. With the msn as the caller gave it, a caller that named none and had nobody in
    scope was answered for the sandbox's NAME: the same miss, by another door.
    """
    try:
        return _numbering_of(live, sandbox=str(sandbox_id), msn_id=str(msn_id or ""))
    except KeyError:
        return _fr.FARM


def _local_markers(live: dict[str, Any], sandbox_id: str, msn_id: str) -> frozenset[str]:
    """The markers this sandbox's numbering spells a LOCAL citation by.

    `lcl_id`, `status_ref` and `lead_ref` (`local_domain.LOCAL_CITATION_FIELDS`) as THIS
    sandbox numbers them — a marker names a field, and the same marker in another numbering
    is another field, so the union every numbering uses is right for refusing and wrong for
    rewriting. A field the numbering only reserves is spelled by its reservation.
    """
    namespace = _sandbox_namespace(live, sandbox_id, msn_id)
    out: set[str] = set()
    for field in _ld.LOCAL_CITATION_FIELDS:
        try:
            out.update(_fr.markers_in(namespace, (field,)).values())
        except KeyError:  # neither defined nor reserved: this numbering cannot cite by it
            continue
    return frozenset(out)


def _recitation(
    live: dict[str, Any], log: Any, *, sandbox_id: str, msn_id: str,
    mapping: dict[str, str], dropped: Any = (), named: Any = (),
) -> tuple[dict[str, Any], list[str], list[str]]:
    """What a re-key does to the rows that cite the nodes it RE-ADDRESSES.

    Returns ``(recited, named_strands, side_strands)``:

    * ``recited`` — :func:`rekeyed_references` of the documents that FOLLOW the tree
      (`local_domain.follows_the_tree`: filed on it, of an archetype whose writer checked
      each cited node against it), under the sandbox's own local markers. These are
      rewritten in the same write as the tree.
    * ``named_strands`` — rows in any OTHER document citing a node the operator NAMED (the
      moved branch, the branch a group is inserted above), and rows in any document citing
      one on a marker that is not a local citation here. Refused as they always were.
    * ``side_strands`` — rows in a non-following document citing, on a local marker, a node
      the edit re-addresses only as a SIDE EFFECT: the later siblings that close up after a
      delete or a move. Nothing checked these before 2026-11-20, and a profile describing
      `driveway` then read as describing `siding`. Refused with the rows named.

    A RECORD's row is a strand in every numbering. It leads with the record format's own
    marker and the node the record is (`RF_INSTANCE`), which is a local citation only where
    the farm's numbering is spoken. Anywhere else the passes over the sandbox's own markers
    never saw it, and until 2026-12-09 a re-key that re-addressed a record's node as a side
    effect was performed and left the row naming the address the node had had: the record
    was then nobody's, or the record of whichever node moved into that address. A document
    that follows the tree is left to the rewrite only where the rewrite reaches that cell,
    which is where the marker is a local citation.

    A document about to be deleted (its own name is dropped) is neither checked nor recited.
    """
    gone = set(dropped)
    moved = {old: new for old, new in mapping.items() if old != new and old not in gone}
    if not moved:
        return {}, [], []
    local = _local_markers(live, sandbox_id, msn_id)
    following = {name for name, document in live.items()
                 if name not in gone and _ld.follows_the_tree(
                     log, name, getattr(document, "document_metadata", None))}
    named_moved = set(named) & set(moved)
    named_strands: list[str] = []
    side_strands: list[str] = []
    for name, address, node in cited_cells(live, moved, markers=local):
        if name in gone or name in following:
            continue
        (named_strands if node in named_moved else side_strands).append(
            f"{name} {address} -> {node}")
    rewritten = following if RF_INSTANCE in local else set()
    for name, address, node in cited_cells(live, moved, markers=(RF_INSTANCE,), leading=True):
        line = f"{name} {address} -> {node}"
        if name in gone or name in rewritten or line in named_strands or line in side_strands:
            continue
        (named_strands if node in named_moved else side_strands).append(line)
    other = {marker.lower() for marker in Markers.NODE_REF} - {marker.lower() for marker in local}
    for name, address, node in cited_cells(live, named_moved, markers=other):
        line = f"{name} {address} -> {node}"
        if name not in gone and line not in named_strands:
            named_strands.append(line)
    recited = rekeyed_references({name: live[name] for name in sorted(following)}, moved,
                                 markers=local)
    return recited, sorted(named_strands), side_strands


def _listed(items: Any, *, sep: str = "; ", limit: int = 4) -> str:
    """The first ``limit`` of ``items`` joined by ``sep``, and ``…`` when there are more:
    how every refusal here names what stands in its way."""
    items = [str(item) for item in items]
    return sep.join(items[:limit]) + (f"{sep}…" if len(items) > limit else "")


def _named_refusal(strands: list[str]) -> dict[str, Any]:
    return _err(
        f"{len(strands)} row(s) cite nodes in this subtree — {_listed(strands)}. A re-key "
        "would strand them, so move "
        "or delete those rows first.")


def _side_refusal(strands: list[str]) -> dict[str, Any]:
    return _err(
        f"{len(strands)} row(s) cite nodes this would re-address — {_listed(strands)}. "
        "Delete or move those rows first.")


def _artifact_refile_plan(
    store: Any, live: dict[str, Any], *, sandbox: str, msn_id: str,
    mapping: dict[str, str], dropped: set[str],
) -> tuple[dict[str, Any], str]:
    """``(plan, refusal)`` — which filed artifacts a re-key renames and which it drops, each
    new id checked, decided BEFORE the tree is written.

    An artifact slot is the n-th file of its kind, so deleting one re-addresses every later
    file, and a file is found by the slot its NAME carries (`artifact.filed_name`). Left
    alone, the deleted file would go on answering for the address the next file moved into
    and every later file would answer for its neighbour's. The refile is its own transaction
    (`refile_artifact_documents`), committed after the tree's; so everything that can be
    known in advance is checked here, and a plan that cannot run refuses the re-key rather
    than leaving the tree moved and the files behind (2026-11-23).
    """
    plan: dict[str, Any] = {"renames": {}, "doomed": [], "filed": {}}
    moved = {old: new for old, new in mapping.items() if old != new and old not in dropped}
    if not moved and not dropped:
        return plan, ""
    msn = _owner_msn(live, msn_id)
    try:
        filed = store.artifacts_filed_in(tenant_id=TENANT, msn_id=msn, sandbox=sandbox)
    except Exception as exc:  # pragma: no cover - defensive
        return plan, f"the files this re-key would move could not be listed: {exc}"
    renames = {slot: moved[slot] for slot in filed if slot in moved}
    for old, new in sorted(renames.items()):
        old_id = str(filed[old].get("document_id") or "")
        if not old_id:
            return plan, f"the file at {old} is listed without a document id"
        try:
            parsed = parse_canonical_document_id(old_id)
            new_id = artifact_identity(parsed.msn_id, sandbox, new,
                                       parsed.version_hash)["document_id"]
        except Exception as exc:
            return plan, f"the file at {old} cannot be re-filed at {new}: {exc}"
        if not is_canonical_document_id(new_id):
            return plan, f"the file at {old} would be re-filed under a non-canonical id {new_id}"
    plan.update(renames=renames, doomed=sorted(slot for slot in filed if slot in dropped),
                filed=filed)
    return plan, ""


def _follow_artifacts(store: Any, *, sandbox: str, plan: dict[str, Any]) -> dict[str, Any]:
    """Carry out :func:`_artifact_refile_plan` in ONE transaction, after the tree persists.
    What could not be known in advance (the store failing mid-write) is reported, not
    rolled back.

    The documents are a generator, so one file's bytes are held at a time however many
    follow (40 files of 400 KB: 2.5 s, +3 MB).
    """
    out: dict[str, Any] = {"renamed": [], "deleted": [], "failures": []}
    renames, doomed, filed = plan["renames"], plan["doomed"], plan["filed"]
    if not renames and not doomed:
        return out

    def refiled() -> Any:
        for old, new in sorted(renames.items()):
            old_id = str(filed[old]["document_id"])
            document = store.read_artifact_document(tenant_id=TENANT, document_id=old_id)
            if document is None:
                raise LookupError(f"{old_id} is listed and not stored")
            parsed = parse_canonical_document_id(old_id)
            yield dataclasses.replace(
                document, **artifact_identity(parsed.msn_id, sandbox, new, parsed.version_hash),
                # A legacy bare-named file is qualified by the move, and says whose it is.
                document_metadata={**dict(document.document_metadata or {}), "sandbox": sandbox})

    try:
        store.refile_artifact_documents(
            tenant_id=TENANT, documents=refiled(),
            remove=[str(filed[slot]["document_id"]) for slot in (*sorted(renames), *doomed)])
    except Exception as exc:
        out["failures"].append(f"files: {exc}")
        return out
    out["renamed"] = [{"from": old, "to": new} for old, new in sorted(renames.items())]
    out["deleted"] = doomed
    return out


def _restructure(
    store: Any, live: dict[str, Any], *,
    sandbox_id: str, msn_id: str, mapping: dict[str, str], dropped: set[str],
    node_set: set[str], added_rows: Any = (), recited: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist one re-key: the lcl, its anchor and the documents written against the tree,
    then the writings and the files that follow.

    The one implementation of "the tree moved". Every verb that reshapes the tree goes
    through here so that the anchor recompile, the contiguity of what is left and the
    writings' rename can never be done three slightly different ways.

    ``recited`` is :func:`_recitation`'s first answer: each following document's rows as
    they read after the re-key. They persist in the SAME write as the lcl and the anchor,
    under the names they hold now, so no reader ever sees a profile describing the node
    that moved into its old node's address. A document whose own slot moved is then
    renamed by the writings' follow like any other.
    """
    # Read BEFORE the write: which convention this sandbox names its documents by is a
    # fact about the tree as it stands, and asking the rebuilt one would answer about a
    # tree the documents have not moved to yet.
    log = _ld.read_log(live[LCL_DOCUMENT])
    files_plan, refused = _artifact_refile_plan(store, live, sandbox=str(sandbox_id),
                                                msn_id=str(msn_id or ""), mapping=mapping,
                                                dropped=dropped)
    if refused:
        return {"refused": refused}
    new_rows = [*_rekeyed_rows(live[LCL_DOCUMENT], mapping=mapping, dropped=dropped), *added_rows]
    survivors = {mapping.get(n, n) for n in node_set if n not in dropped}
    survivors |= {_defined_node(row) for row in added_rows if _defined_node(row)}
    new_lcl, lcl_hash = _finalized(live[LCL_DOCUMENT], new_rows)
    new_anchor, anchor_hash = _recompiled_anchor(live["anchor"], survivors)
    updates = [(LCL_DOCUMENT, new_lcl, lcl_hash, False), ("anchor", new_anchor, anchor_hash, True)]
    lines: list[str] = []
    for name in sorted(recited or {}):
        rows, changes = recited[name]
        document, digest = _finalized(live[name], rows)
        updates.append((name, document, digest, False))
        lines += [f"{name} {address}: {old} -> {new}" for address, old, new in changes]
    _persist(store, live, updates)
    # Whose sandbox it is, not what the caller typed: a caller may leave the msn out for a
    # name one instance holds, and what follows the tree is that instance's all the same.
    report = _follow_writings(
        store, sandbox=str(sandbox_id), msn_id=_owner_msn(live, msn_id),
        mapping=mapping, dropped=dropped, log=log)
    report["recited"] = lines
    files = _follow_artifacts(store, sandbox=str(sandbox_id), plan=files_plan)
    report["artifacts_renamed"] = files["renamed"]
    report["artifacts_deleted"] = files["deleted"]
    report["failures"] = [*report["failures"], *files["failures"]]
    return report


def _restructure_result(node: str, report: dict[str, Any], **fields: Any) -> dict[str, Any]:
    """The shared answer shape, with a loud line when a writing did not follow — or the
    refusal, when the re-key was refused before anything was written."""
    if report.get("refused"):
        return _err(report["refused"])
    result: dict[str, Any] = {"ok": True, "node": node,
                              "renamed_notes": report["renamed"],
                              "deleted_notes": report["deleted"],
                              # What FOLLOWED the re-key, in full: renames, deletes, and
                              # the reference writings rewritten to name the new address.
                              # The last one has no legacy key because nothing followed
                              # references before, and a surface that reported "moved" with
                              # a stranded reference would be reporting a half-move.
                              "writings": report, **fields}
    if report["failures"]:
        result["note"] = ("the tree moved but these writings kept their OLD names — rename "
                          "them by hand: " + "; ".join(report["failures"]))
    return result


def _cited_in(live: dict[str, Any], members: Any) -> list[str]:
    """``document address -> node`` for every row citing one of ``members``.

    Used for the nodes a verb DROPS, which nothing can follow. What a re-key merely
    re-addresses is :func:`_recitation`'s, which lets the documents written against this
    tree follow and refuses the rest. Citations of a dropped node REFUSE — the txa-cascade rule ``insert_node``
    states. A row in another document naming a node that is about to be re-keyed would
    dangle, and rewriting other documents' rows is a cascade these verbs do not own.
    """
    out: list[str] = []
    for member in members:
        for doc_name, address in references_to_node(live, member):
            out.append(f"{doc_name} {address} -> {member}")
    return out


def insert_node(store: Any, *, sandbox_id: str, node: str, label: str,
                msn_id: str = "") -> dict[str, Any]:
    """Insert a grouping TYPE node ABOVE ``node`` — the SAMRAS re-address verb.

    The name-first tree (operator, 2026-08-15): once a node holds a writing it is a
    LEAF, and the way to extend beneath it is to insert a grouping node — "those id's
    can [be] updated per SAMRAS logic … from the UI". The new node takes the SELECTED
    node's address X; the selection and its whole subtree re-key by prefix (X becomes
    X-1, X-N becomes X-1-N, …), which preserves contiguity by construction, and the
    anchor magnitude recompiles from the re-keyed set.

    **Citations refuse, except where the document follows the tree.** A row in another
    document citing a subtree node would dangle after the re-key, and rewriting other
    documents' rows is a cascade this verb does not own (the txa-cascade lesson) — so it
    refuses with the citing rows named. The exception is a document written AGAINST this
    tree (a profile, a project, a job filed on it — `local_domain.follows_the_tree`): its
    local citations are rewritten in the same write (:func:`_recitation`). NODE NOTES are the one referrer that FOLLOWS: ``note_<old>``
    re-keys to ``note_<new>`` (a hash-stable rename), DEEPEST FIRST, because
    ``note_X → note_X-1`` collides with a live ``note_X-1`` unless the deeper rename
    frees that name before it is needed. The lcl and anchor persist before the
    renames; a rename failure is reported loudly rather than rolled back silently —
    the note still exists, under a name one insertion behind.
    """
    name = _slug(label)
    if not name:
        return _err("the inserted node needs a label")
    if why := _unnameable(name):
        return _err(why)
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    lcl = live[LCL_DOCUMENT]
    kinds = node_kind_index(lcl)
    kind = kinds.get(node)
    if kind is None:
        return _err(f"{node} is not a classified lcl node, so there is nothing to "
                    "insert above")
    if not parent_of(node):
        return _err(f"{node} is the root of this tree — a group above the root would "
                    "re-root the whole structure, which is not this verb's to do")
    # THE BASE STRUCTURE IS STRUCTURE (2026-09-08). Its branches are found by label, and
    # the meta branches and the class kinds hold LISTINGS — a slot is the n-th document,
    # a glyph the n-th drawing, a source the n-th pin — so a group inserted above one
    # would turn a listing into a tree and re-key every pointer at the entries after it.
    # Refused by name, like moving or deleting a branch. `objects` is the exception on
    # purpose: its children are the operator's own free-form tree.
    log = _ld.read_log(lcl)
    if log.is_minted(node):
        return _err(_minted_refusal(node, log, "given a group above it"))
    if log.is_structural(node):
        return _err(f"{node} ({log.label_of(node)}) is part of the local domain's base "
                    "structure and takes no group above it")
    listings = {log.glyph_root, log.document_root, log.source_root, log.artifact_root,
                log.class_root, *log.artifact_kinds(), *log.class_kinds()} - {""}
    if parent_of(node) in listings:
        return _err(f"{node} is an entry of the {log.label_of(parent_of(node))!r} branch, "
                    "which is a listing, not a tree — a group cannot be inserted above it")

    builder = LclBuilder(_as_rows(lcl))
    subtree = sorted(n for n in builder.node_set
                     if n == node or n.startswith(node + "-"))
    if node not in subtree:
        # Defined per node_kind_index but invisible to the builder: the two readers
        # disagree about this document, which is a fact to surface, not paper over.
        return _err(f"{node} is defined but not in the builder's 4-2-* definition "
                    "rows — this lcl document needs rectifying before restructuring")

    mapping = {member: node + "-1" + member[len(node):] for member in subtree}
    recited, named_strands, side_strands = _recitation(
        live, log, sandbox_id=sandbox_id, msn_id=msn_id, mapping=mapping, named=subtree)
    if named_strands:
        return _named_refusal(named_strands)
    if side_strands:  # pragma: no cover - an insert re-addresses only what it names
        return _side_refusal(side_strands)
    # The inserted row is minted THROUGH the builder rather than as a literal `4-2-`
    # head, so it wears the sandbox's default glyph like every other node (the floor,
    # 2026-09-08) and lands in the family its arity requires. The builder's overlay is
    # exactly that one row: nothing else has been minted on it.
    builder._add_row(node, name, builder.type_marker)
    added = list(builder.overlay.values())
    report = _restructure(
        store, live, sandbox_id=sandbox_id, msn_id=msn_id,
        mapping=mapping, dropped=set(), node_set=builder.node_set, added_rows=added,
        recited=recited)
    return _restructure_result(
        node, report, label=name, moved=len(subtree), first_child=mapping[node])


def rename_node(store: Any, *, sandbox_id: str, node: str, label: str,
                msn_id: str = "") -> dict[str, Any]:
    """Retitle a node in place — the inline edit on the domain card.

    The one verb here that moves nothing: the ADDRESS is the identity and the label is the
    gloss, so renaming touches neither the anchor magnitude nor any writing. That is also
    why it is safe to offer inline while everything else asks first.

    **A record's row is titled by its node, and follows it.** ``create_instance`` writes the
    node's label as the row's own title, beside the head that carries the fields, and the
    page that draws a record document lists each row under that title. The tree is where a
    name is given and changed, so the row holds a COPY: a rename that left it showed the
    record under its old name in its type's document for good (2026-12-24). It is rewritten
    here, in the transaction that renames the node.

    A sibling's label is refused rather than silently disambiguated. ``mint_child`` reuses
    by ``(parent, label)``, so two children of one parent sharing a name would make a later
    ``define_type`` return the wrong node — and a rename that quietly became ``forward_2``
    would look like it worked.

    **A document SLOT is retitled, not slugged.** A node's label is a vocabulary token and
    is slugged to stay one; a slot's label is the document's TITLE, which is prose a person
    wrote and reads back. Slugging it would turn "Driveway cleaning" into
    ``driveway_cleaning`` on the picker the operator asked to show titles. Two siblings may
    also honestly share a title, so the uniqueness check is skipped there for the same
    reason ``mint_new_child`` skips reuse.
    """
    live, new_lcl, result = retitled_tree(store, sandbox_id=sandbox_id, node=node, label=label,
                                          msn_id=msn_id)
    if new_lcl is not None:
        carried = _record_row_retitled(live, node, was=result["was"], name=result["label"],
                                       sandbox_id=sandbox_id, msn_id=msn_id)
        _persist(store, live, [(LCL_DOCUMENT, new_lcl, "", False), *carried])
        if carried:
            result["document"] = carried[0][0]
    return result


def _record_row_retitled(live: dict[str, Any], node: str, *, was: str, name: str,
                         sandbox_id: str, msn_id: str) -> list[tuple[str, Any, str, bool]]:
    """What ``_persist`` is handed so that the record ``node``'s row carries its new name:
    the record document with that row's title rewritten, or nothing.

    Nothing unless ``node`` is a record whose type this module writes (the conditions
    ``save_instance`` refuses on, here a reason to leave the row alone: a record another
    writer owns is that writer's to title), and nothing for a row whose title is not the
    name the node had. Such a title was not copied from this node, and a rename has no
    business deciding what it should say.
    """
    lcl = live[LCL_DOCUMENT]
    if node_kind_index(lcl).get(node) != NODE_KIND_INSTANCE:
        return []
    view = view_token_index(lcl).get(parent_of(node), "")
    if not view or view in OWNED_ELSEWHERE:
        return []
    spec = specs_for(live, sandbox_id=sandbox_id, msn_id=_owner_msn(live, msn_id)).get(view)
    document = live.get(spec.document) if spec is not None else None
    if document is None:
        return []
    mine = {address for address, found, _values in record_rows(document, spec) if found == node}
    rows: list[Any] = []
    retitled = False
    for row in _as_rows(document):
        raw = row.raw
        if (str(row.datum_address) in mine and isinstance(raw, list) and len(raw) > 1
                and raw[1] == [was]):
            row = _row(str(row.datum_address), [raw[0], [name]])
            retitled = True
        rows.append(row)
    if not retitled:
        return []
    updated, updated_hash = _finalized(document, rows, spec.document)
    return [(spec.document, updated, updated_hash, False)]


def retitled_tree(store: Any, *, sandbox_id: str, node: str, label: str,
                  msn_id: str = "") -> tuple[dict[str, Any], Any, dict[str, Any]]:
    """``(live, the retitled lcl or None, rename_node's answer)`` — the rename PLANNED and not
    written, so a door that changes a document beside its title (a profile's save, say)
    commits both in one transaction. ``None`` with an ``ok`` answer means nothing to rename;
    with a refusal, nothing may be written."""
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return {}, None, err

    lcl = live[LCL_DOCUMENT]
    if node_kind_index(lcl).get(node) is None:
        return live, None, _err(f"{node} is not a defined lcl node")
    log = _ld.read_log(lcl)
    if log.is_minted(node):
        return live, None, _err(_minted_refusal(node, log, "renamed"))
    # THE STRUCTURE IS FOUND BY ITS NAMES (2026-12-11). Until then the root could be
    # renamed, after which the tree read as one with no structure and every refusal that
    # protects a structure (this one's sandboxes branch included) stopped being made.
    if node in log.named_structure():
        return live, None, _err(
            f"{node} ({log.label_of(node)}) is part of this tree's base structure, which "
            "is found by its names, so it is not renamed")
    # A sandbox's (or its channel's) own node is TITLED too: its label is the name every
    # surface shows, and slugged, `WoodShop` would read `woodshop` (2026-11-24).
    is_slot = log.is_document_node(node) or log.is_identity(node)
    if is_slot and log.is_reserved(node):
        return live, None, _err(_reserved_refusal(node, log, "retitled"))
    name, refused = (_ld.checked_title(label) if is_slot
                     else (_slug(label), _unnameable(_slug(label))))
    if refused:
        return live, None, _err(refused)
    if not name:
        return live, None, _err("a document needs a title" if is_slot else "a node needs a label")
    builder = LclBuilder(_as_rows(lcl))
    parent = parent_of(node)
    taken = None if is_slot else builder.child_label_to_node.get((parent, name.lower()))
    if taken is not None and taken != node:
        # Why, for whoever reads the code: `mint_child` reuses by ``(parent, label)``, so a
        # second child of that name would be the node a later add of it answers with. What
        # the person is told is the rule and what to do (2026-12-24: it named the verb).
        return live, None, _err(f"{taken} is already called {name!r} under "
                                f"{parent or 'the tree'}. Two nodes under one parent cannot "
                                "share a name; choose another.")
    was = _lcl_label(lcl, node)
    if was == name:
        return live, None, {"ok": True, "node": node, "label": name, "renamed": False}

    rows = [_retitled(row, name) if _defined_node(row) == node else row
            for row in _as_rows(lcl)]
    new_lcl, _lcl_hash = _finalized(lcl, rows)
    return live, new_lcl, {"ok": True, "node": node, "label": name, "was": was, "renamed": True}


def retitled_slots(store: Any, *, sandbox_id: str, titles: dict[str, str],
                   msn_id: str = "") -> tuple[dict[str, Any], Any, dict[str, Any]]:
    """:func:`retitled_tree` for SEVERAL document slots, as one planned tree: ``(live, the
    retitled lcl or None, {"ok", "renamed": [slot, …]})``. One re-hash however many are
    named, so a door that re-says many documents' titles commits the tree once beside them.
    Every node must be a document's slot that is not reserved and every title a title; one
    refusal and nothing may be written."""
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return {}, None, err
    lcl = live[LCL_DOCUMENT]
    log = _ld.read_log(lcl)
    wanted: dict[str, str] = {}
    for node, label in titles.items():
        if node_kind_index(lcl).get(node) is None or not log.is_document_node(node):
            return live, None, _err(f"{node} is not a document's slot on this tree")
        if log.is_reserved(node):
            return live, None, _err(_reserved_refusal(node, log, "retitled"))
        name, refused = _ld.checked_title(label)
        if refused:
            return live, None, _err(f"{node}: {refused}")
        if _lcl_label(lcl, node) != name:
            wanted[node] = name
    if not wanted:
        return live, None, {"ok": True, "renamed": []}
    rows = [_retitled(row, wanted[_defined_node(row)]) if _defined_node(row) in wanted else row
            for row in _as_rows(lcl)]
    new_lcl, _lcl_hash = _finalized(lcl, rows)
    return live, new_lcl, {"ok": True, "renamed": sorted(wanted)}


def move_node(store: Any, *, sandbox_id: str, node: str, new_parent: str,
              descendants: str = "", msn_id: str = "") -> dict[str, Any]:
    """Re-parent a node, and say what happens to the branch beneath it.

    ``descendants="follow"`` takes the whole branch; ``descendants="promote"`` moves the
    node alone and lifts its children into the slot it vacated. Neither is a default: the
    two produce different trees and the operator is the one who knows which was meant.

    Everything else is the re-key the tree already knows how to do — the old parent's later
    children close up, the moved branch lands at the first free ordinal under its new
    parent, and every writing follows its node. Citations refuse, except in a document
    written against this tree, which follows (:func:`_recitation`) — and that is checked
    for the old parent's later children too, which move without being named.
    """
    if descendants not in MOVE_DESCENDANTS:
        return _err("move_node needs `descendants`: 'follow' takes the branch with it, "
                    "'promote' leaves the children where they are and lifts them into "
                    "this node's place")
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    lcl = live[LCL_DOCUMENT]
    kinds = node_kind_index(lcl)
    if kinds.get(node) is None:
        return _err(f"{node} is not a defined lcl node")
    builder = LclBuilder(_as_rows(lcl))
    log = _ld.read_log(lcl)
    if log.is_minted(node):
        return _err(_minted_refusal(node, log, "moved"))
    if new_parent and log.is_minted(new_parent):
        return _err(_minted_refusal(new_parent, log, "given a node from the tree"))
    if log.meta_root and log.is_structural(node):
        # What the node IS comes before where it is asked to go. The root, the meta root
        # and every branch of the base structure stay where the structure puts them.
        if node in (log.meta_root, log.document_root):
            return _err(f"{node} is part of the {_ld.DOCUMENT_ROOT_LABEL} branch. Moving "
                        "it into the tree would file every document under a topic, and "
                        "the branch is where they are filed.")
        return _err(f"{node} is part of this tree's base structure, and the structure is "
                    "not moved.")
    target = str(new_parent or "")
    if not target and builder.canonical and builder.object_root:
        # ONE root (2026-09-08). "The top level" of a canonical tree is the top of
        # `objects`, as it is for `define_root_type`: the base structure keeps the
        # operator's tree there, and a second root beside it is outside that structure.
        target = builder.object_root
    if target:
        if kinds.get(target) is None:
            return _err(f"{target} is not a defined lcl node")
        if kinds.get(target) != NODE_KIND_TYPE:
            return _err(f"{target} is marked {kinds[target]!r}; only a type node can take "
                        "a child")
        if target == node or target.startswith(node + "-"):
            return _err(f"{target} is inside {node}, so moving {node} there would make the "
                        "branch its own ancestor")
        if _holds_a_document(store, lcl, sandbox=str(sandbox_id), msn_id=str(msn_id or ""),
                             node=target):
            return _err(f"{target} holds a writing, and a node with a writing takes no "
                        "children. Move the writing off it first, or insert a group above "
                        "it.")
    # The DOCUMENT branch is not a place to file topics, and a document is not a topic.
    # Both directions are refused: a slot moved off the branch stops being listed by
    # `log.slots()` and vanishes from every surface while its document sits there
    # perfectly intact, and a topic moved ONTO it becomes a slot with nothing behind it.
    if log.meta_root:
        # Each rule below names the ONE place it means. They were once written as "is the
        # target structural", when structure was the meta root and its two branches; the
        # canonical tree then made the root, `objects`, `classes` and the rest structural
        # too, and the same words came to mean that a slot could be filed under any of
        # them (the anchor's own slot under `objects`, after which the sandbox could take
        # no document) while a topic could not be named to the top of `objects` at all.
        filed = log.is_slot_node(node) or log.is_icon_node(node)
        if filed and parent_of(node) != target:
            if log.is_icon_node(node):
                return _err(f"{node} is a glyph on the {parent_of(node)} branch. A glyph "
                            "is filed there, not organised into the tree.")
            return _err(f"{node} is a document on the {log.slot_root} branch. Detach it "
                        "from whatever denotes it instead — a document is filed there, "
                        "not organised into the tree.")
        if not filed and target:
            if target == log.slot_root:
                return _err(f"{target} holds this sandbox's documents, and {node} is "
                            "not one. Add a document there, or move this somewhere in the "
                            "tree.")
            if target == log.icon_root:
                return _err(f"{target} holds this sandbox's glyphs, and {node} is not "
                            "one. Move this somewhere in the tree.")
            if log.is_document_node(target):
                what = "glyph" if log.is_icon_node(target) else "document"
                return _err(f"{target} is a {what}, and a {what} takes no children. "
                            "Move this somewhere in the tree.")
            if log.is_structural(target) and target != log.object_root:
                return _err(f"{target} is part of this tree's base structure, and nothing "
                            f"is moved under it. Move {node} to the top level, or under a "
                            "node of your own.")
    if parent_of(node) == target:
        return {"ok": True, "node": node, "new_node": node, "moved": False}

    node_set = builder.node_set
    subtree = _subtree(node_set, node)
    if node not in node_set:
        return _err(f"{node} is defined but not in the builder's 4-2-* definition rows — "
                    "this lcl document needs rectifying before restructuring")

    children = [n for n in node_set if parent_of(n) == node]
    landing_ordinal = _next_child_ordinal(node_set, target)
    promoting = descendants == DESCENDANTS_PROMOTE and bool(children)
    mapping: dict[str, str] = {}
    mapping.update(_reslot(node_set, parent_of(node), removed=_ordinal(node),
                           inserted=len(children) if promoting else 0))
    if promoting:
        mapping.update(_promoted(node_set, node))
    # The new parent may itself have shifted when the old parent closed up — they can be
    # siblings. Its post-shift address is what the branch lands under, which is why the
    # landing is computed AFTER the reslot rather than from the address the caller sent.
    landing = _child(mapping.get(target, target), landing_ordinal)
    moving = [node] if promoting else subtree
    for member in moving:
        mapping[member] = landing + member[len(node):]
    recited, named_strands, side_strands = _recitation(
        live, log, sandbox_id=sandbox_id, msn_id=msn_id, mapping=mapping, named=subtree)
    if named_strands:
        return _named_refusal(named_strands)
    if side_strands:
        return _side_refusal(side_strands)

    report = _restructure(
        store, live, sandbox_id=sandbox_id, msn_id=msn_id,
        mapping=mapping, dropped=set(), node_set=node_set, recited=recited)
    return _restructure_result(
        node, report, new_node=landing, new_parent=mapping.get(target, target),
        descendants=descendants, moved=len(moving), promoted=len(children) if promoting else 0)


def delete_node(store: Any, *, sandbox_id: str, node: str, descendants: str = "",
                confirm: str = "", msn_id: str = "") -> dict[str, Any]:
    """Remove a node, and say what happens to the branch beneath it.

    ``descendants="delete"`` takes the branch and every writing on it;
    ``descendants="promote"`` keeps the children and lifts them into this node's place.
    The node's OWN writing and its options always go — the node they hang on is gone — and
    every document destroyed is NAMED in the answer rather than counted. A FILE deleted
    with its slot asks for the same typed confirmation a writing does.

    The later siblings close up, so a delete RE-ADDRESSES nodes it never names. A document
    written against this tree follows them; any other row citing one refuses the delete
    (:func:`_recitation`), and so does a node still denoting a file or a source, or still
    wearing a glyph, that is being deleted — after the close-up it would denote the next.

    This is not ``delete_type``. That verb also removes a record-type DECLARATION and is
    separately granted, and it refuses exactly where this one re-keys. A node carrying a
    VIEW token is therefore refused here BY NAME: a container whose declaration this verb
    does not understand is not something to half-delete.
    """
    if descendants not in DELETE_DESCENDANTS:
        return _err("delete_node needs `descendants`: 'delete' takes everything beneath it, "
                    "'promote' keeps the children and lifts them into this node's place")
    live, err = _load_live(store, needed=("anchor", LCL_DOCUMENT), sandbox=sandbox_id, msn_id=msn_id)
    if err:
        return err

    lcl = live[LCL_DOCUMENT]
    kinds = node_kind_index(lcl)
    if kinds.get(node) is None:
        return _err(f"{node} is not a defined lcl node")
    view = view_token_index(lcl).get(node, "")
    if view:
        return _err(f"{node} is a record type ({view}), and its declaration goes when it "
                    "does, so it is not deleted as a plain node. Delete it as a type, with "
                    "Delete type on its card.")

    builder = LclBuilder(_as_rows(lcl))
    node_set = builder.node_set
    if node not in node_set:
        return _err(f"{node} is defined but not in the builder's 4-2-* definition rows — "
                    "this lcl document needs rectifying before restructuring")
    if not parent_of(node) and len([n for n in node_set if not parent_of(n)]) == 1:
        return _err(f"{node} is this tree's only root — deleting it would leave the sandbox "
                    "with no structure at all, which is not a delete, it is a reset")
    _log = _ld.read_log(lcl)
    if _log.is_minted(node):
        return _err(_minted_refusal(node, _log, "deleted"))
    if _log.is_structural(node):
        return _err(f"{node} is part of the {_ld.DOCUMENT_ROOT_LABEL} branch, and every "
                    "document in this sandbox is filed under it. Delete the documents you "
                    "mean, one slot at a time.")
    if _log.is_reserved(node):
        return _err(_reserved_refusal(node, _log, "deleted"))

    subtree = _subtree(node_set, node)
    children = [n for n in node_set if parent_of(n) == node]
    promoting = descendants == DESCENDANTS_PROMOTE
    dropped = {node} if promoting else set(subtree)
    cited = _cited_in(live, sorted(dropped) if promoting else subtree)
    # `status_ref` and `lead_ref` are local citations outside the node-reference union.
    cited += [line for line in (f"{name} {address} -> {member}" for name, address, member
                                in cited_cells(live, dropped,
                                               markers=_local_markers(live, sandbox_id,
                                                                      msn_id)))
              if line not in cited]
    if cited:
        return _err(
            f"{len(cited)} row(s) cite nodes here — {_listed(cited)}. "
            "Delete or move those rows first.")
    # The lcl's OWN citations, which `_cited_in` cannot see: `references_to_node` skips
    # `lcl` by design (a definition row carries its node on a node-ref marker, which is
    # what MAKES it a definition, not a reference), and the pointer to a document slot is
    # the first cell in that document that genuinely is one. Deleting a slot something
    # denotes would leave a node pointing at nothing — so the refusal NAMES the nodes.
    # A file or a source pointer is the same case, and `_rekeyed_rows` leaves a pointer to
    # a dropped address as it is — so after the close-up it would name the NEXT file.
    holders = sorted(node for node, entry in _log.entries.items()
                     if node not in dropped
                     and {entry.slot, entry.artifact, entry.source} & dropped)
    if holders:
        return _err(
            f"{_listed(holders, sep=', ')} still denote "
            "document(s) or file(s) here. Detach them first, or delete those nodes too.")
    wearers = sorted(node for node, entry in _log.entries.items()
                     if node not in dropped and entry.icon in dropped)
    if wearers:
        return _err(
            f"{_listed(wearers, sep=', ')} still wear a "
            "glyph deleted here. Give them another glyph first, or delete those nodes too.")

    mapping = _reslot(node_set, parent_of(node), removed=_ordinal(node),
                      inserted=len(children) if promoting else 0)
    if promoting:
        mapping.update(_promoted(node_set, node))
    recited, _named, side_strands = _recitation(
        live, _log, sandbox_id=sandbox_id, msn_id=msn_id, mapping=mapping, dropped=dropped)
    if side_strands:
        return _side_refusal(side_strands)

    doomed = _documents_on(store, lcl, sandbox=str(sandbox_id), msn_id=str(msn_id or ""),
                           nodes=dropped)
    # The gate, not the dialog. Anything irreversible beyond an unwritten childless leaf
    # asks for the node's own label back, checked HERE — this verb is reachable without a
    # dialog, and a confirmation the client alone enforces is a formality.
    doomed_files = sorted(slot for slot in _log.artifacts() if slot in dropped)
    destroys = bool(doomed) or bool(doomed_files) or (not promoting and len(subtree) > 1)
    if destroys:
        expected = expected_confirmation(_lcl_label(lcl, node), node)
        if not confirmation_ok(confirm, expected):
            return _err(f"type {expected!r} to confirm: this removes "
                        + (f"{len(subtree)} node(s)" if not promoting else f"{node}")
                        + (f" and {len(doomed)} writing(s) ({_listed(doomed, sep=', ')})"
                           if doomed else "")
                        + (f" and {len(doomed_files)} file(s) ("
                           + _listed((_log.label_of(slot) or slot for slot in doomed_files),
                                     sep=", ") + ")"
                           if doomed_files else "")
                        + ". It cannot be undone.")

    report = _restructure(
        store, live, sandbox_id=sandbox_id, msn_id=msn_id,
        mapping=mapping, dropped=dropped, node_set=node_set, recited=recited)
    return _restructure_result(
        node, report, descendants=descendants, removed=sorted(dropped),
        promoted=sorted(mapping.get(child, child) for child in children) if promoting else [],
        destroyed_writings=doomed, destroyed_files=doomed_files)


def _husks_and_blockers(live: dict[str, Any], node_set: set[str], kinds: dict[str, str],
                        node: str) -> tuple[list[str], list[str]]:
    """``(sweepable husks, reasons the rest are not)`` for everything beneath ``node``.

    One question, asked of the whole sandbox: does anything CITE this node? A record row, an
    object profile and a geometry feature all name their node on a node-ref marker, so a
    descendant that nothing cites is an empty slot and a descendant something cites is content.
    """
    husks: list[str] = []
    blocked: list[str] = []
    for child in sorted(n for n in node_set if n.startswith(node + "-")):
        child_kind = kinds.get(child)
        if child_kind != NODE_KIND_INSTANCE:
            blocked.append(f"{child} is a {child_kind or 'unclassified'} node")
            continue
        held = references_to_node(live, child)
        if held:
            blocked.append(f"{child} is held by {held[0][0]} {held[0][1]}")
        else:
            husks.append(child)
    return husks, blocked


def _later_siblings(node_set: set[str], node: str) -> list[str]:
    """Siblings of ``node`` with a higher ordinal — what would be left non-contiguous."""
    parent = parent_of(node)

    def ordinal(address: str) -> int:
        try:
            return int(address.rpartition("-")[2] or address)
        except ValueError:
            return 0

    mine = ordinal(node)
    return sorted((n for n in node_set if parent_of(n) == parent and ordinal(n) > mine),
                  key=ordinal)


def _declaration_rows(spec_document: Any, token: str) -> set[str]:
    """The ``record_spec`` addresses declaring ``token`` — its header row and its field rows.

    The inverse of :func:`~micyte.core.datum_ops.record_spec.build_spec_rows`, and deliberately
    keyed on the same leading VIEW pair that function writes: the row's ADDRESS says which family
    it is in, never which token it belongs to, so removing a declaration by address arithmetic
    would take a neighbouring type's fields with it.
    """
    out: set[str] = set()
    for row in _as_rows(spec_document) if spec_document is not None else ():
        address = str(getattr(row, "datum_address", ""))
        if not address.startswith((SPEC_TYPE_FAMILY + "-", SPEC_FIELD_FAMILY + "-")):
            continue
        head = row.raw[0] if isinstance(row.raw, list) and row.raw else None
        if not isinstance(head, list):
            continue
        pairs = list(iter_marker_pairs(head))
        if pairs and pairs[0][0] == Markers.VIEW and decode_label(pairs[0][1]).strip() == token:
            out.add(address)
    return out


def _document_is_empty(document: Any) -> bool:
    """True when a document holds nothing but its ``0-0-1`` name header.

    What :func:`delete_type` leaves behind once a record type's rows are gone. The store replaces
    documents and has no delete, so this state has to be readable rather than avoidable — and
    :func:`define_record_type` treats it as a slot to reuse rather than a name that is taken.
    """
    return all(str(r.datum_address) == "0-0-1" for r in _as_rows(document))


def _defined_node(row: Any) -> str:
    """The lcl node a definition row defines, or ``""`` — the same rows LclBuilder reads.

    Deliberately the SAME scan the builder uses rather than a shape test over every family: the
    anchor magnitude is recompiled from ``builder.node_set``, and a removal computed over a
    different set of rows than the magnitude is computed from is how the two stop agreeing.

    BOTH families, since 2026-08-19. A node that denotes a document lives at ``4-3-*``
    because the value_group IS the tuple count, and a scan that saw only ``4-2-*`` would
    compute a node set with every such node missing — the anchor would then be recompiled
    without them and the tree would lose exactly the nodes that hold the documents.
    """
    address = str(getattr(row, "datum_address", ""))
    head = getattr(row, "raw", None)
    head = head[0] if isinstance(head, list) and head else None
    if not _ld.is_definition_row(address, head):
        return ""
    return str(head[2])




def _minted_refusal(node: str, log: Any, verb: str) -> str:
    """Why a node at or beneath a system tree's sandboxes branch is not ``verb``.

    There the instance mints: an address is given out once and kept, because other parties
    hold it (``docs/standards/mpi/system-tree.md`` §4). Every verb of the tree would break
    one of those rules or say something the store does not hold, so each names this one
    reason instead of its own.
    """
    return (f"{node} is on this instance's {_ld.SANDBOX_BRANCH_LABEL} branch "
            f"({log.sandbox_root}), where the instance mints and an address is kept for "
            f"good: a node there is not {verb}")


def _reserved_refusal(node: str, log: Any, verb: str) -> str:
    """Why a reserved slot cannot be ``verb``.

    ``1-1`` is the sandbox's anchor and ``1-2`` is its local domain log. Both keep their
    reserved FILENAMES, and every reader of a sandbox finds them by those names — so the
    slot is a statement about which lcl id names them, not a title somebody chose. Moving,
    retitling or deleting one would leave the id space claiming something untrue about two
    documents that would go on existing regardless.
    """
    which = "the anchor" if node.endswith(f"-{_ld.ANCHOR_SLOT_ORDINAL}") else "this "\
        "sandbox's local domain log"
    return (f"{node} is a RESERVED slot — it names {which}, which keeps its own filename. "
            f"A reserved slot is not {verb}: the two documents every sandbox holds are "
            "found by name, and the slot only records which lcl id each one has.")


def _finalized(document: Any, rows: list[Any], name: str = "") -> tuple[Any, str]:
    """Re-hash a document after a row change, under its OWN name unless told otherwise.

    The name rides the canonical id, so passing a literal here is a rename — which is what
    every call site was quietly doing with ``"lcl"``. Harmless while the document was
    called that; a rename back to the legacy name on the first write after the migration
    otherwise. A re-finalize is not a rename, so the default is the document's own name and
    the literal is reserved for the writers that genuinely mean to move one.
    """
    from micyte.agro.doc_lib import _finalize
    from micyte.core.document_naming import parse_canonical_document_id

    if not name:
        name = parse_canonical_document_id(str(document.document_id)).name
    return _finalize(dataclasses.replace(document, rows=tuple(rows)), name)


def _last_address(document: Any, spec: RecordSpec) -> str:
    addresses = [str(r.datum_address) for r in _as_rows(document)
                 if str(r.datum_address).startswith(spec.row_family + "-")]
    return addresses[-1] if addresses else ""


__all__ = [
    "DELETE_DESCENDANTS",
    "MOVE_DESCENDANTS",
    "create_instance",
    "define_record_type",
    "define_root_type",
    "define_type",
    "delete_instance",
    "delete_node",
    "delete_type",
    "insert_node",
    "move_node",
    "rename_node",
    "retitled_slots",
    "retitled_tree",
    "save_instance",
]
