"""What a taxon is marked as, beside the tree, and what a reader may say because of it.

The ``txa`` tree says where a taxon sits and what it is called. Some things true of a taxon
are neither: that everything beneath it can interbreed, or that it is a group a study found
among breeds rather than a rank a taxonomist named. Those are CLASSIFIERS. Each is a class
node of the sandbox's own tree, and one row of a document beside the tree attaches it::

    taxon_classifiers      txa_id = the taxon, lcl_id = the classifier's node     [<taxon>.<classifier>]

A taxon row never takes the cell itself. A row's family is its pair count, rows are cited by
address from other sandboxes, and a row that gained a pair would move; a row beside the tree
moves nothing. ``taxon_seasons`` is the precedent (a taxon, its stages, its occupancy).

TWO CLASSIFIERS ARE READ HERE, and a third costs a constant:

``crossbreeding_group``
    Everything beneath the taxon can interbreed. Two taxa cross when one marked taxon is at
    or above both; a taxon under no mark is said to cross with nothing, which is what an
    unmarked taxon means and not a finding about it.

``breed_group``
    The taxon is a group of breeds. It is a LEVEL, so it is handed to
    :func:`micyte.domains.taxonomy.rank.infer_ranks` as a stored level and comes back
    saying ``stored``.

THE ATTACHED VIEW. A crossbreeding group is the one kind of node that carries a view of what
is beneath it (:func:`attached_view`): its members, and where a member is divided into groups
of breeds, those groups, each with what it holds. A node that is not such a group carries
none, whatever is beneath it.

Pure: every function takes what was read and returns what follows. No store is opened here.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .rank import RANKS

#: The document that holds the rows, in the taxonomy sandbox.
CLASSIFIER_DOCUMENT = "taxon_classifiers"
#: The label of the branch of the sandbox's tree the classifiers hang under.
CLASSIFIER_BRANCH = "taxon_classifiers"
CROSSBREEDING_GROUP = "crossbreeding_group"
BREED_GROUP = "breed_group"
#: Every classifier this module gives a meaning. A row naming another class node is kept in
#: :func:`read_marks`'s answer and read by nothing here.
CLASSIFIERS: tuple[str, ...] = (CROSSBREEDING_GROUP, BREED_GROUP)


def _pairs(raw: Any) -> list[tuple[str, str]]:
    head = raw[0] if isinstance(raw, list) and raw and isinstance(raw[0], list) else []
    return [(str(head[i]), str(head[i + 1])) for i in range(1, len(head) - 1, 2)]


def read_marks(rows: Iterable[Any], *, txa_marker: str, lcl_marker: str,
               labels: Mapping[str, str]) -> dict[str, frozenset[str]]:
    """``{taxon: {classifier label, ...}}`` from the classifier document's rows.

    ``rows`` are the document's rows (anything with ``raw``, or the raw lists themselves);
    the markers are the sandbox's own for ``txa_id`` and ``lcl_id``; ``labels`` maps a node
    of the sandbox's tree to its label. A row naming no taxon, or a node the tree does not
    label, says nothing and is skipped: a mark is never guessed from a row's own label.
    """
    out: dict[str, set[str]] = {}
    for row in rows:
        pairs = _pairs(getattr(row, "raw", row))
        taxon = next((value for marker, value in pairs if marker == txa_marker), "")
        if not taxon:
            continue
        for marker, value in pairs:
            label = str(labels.get(value, "") or "") if marker == lcl_marker else ""
            if label:
                out.setdefault(taxon, set()).add(label)
    return {taxon: frozenset(found) for taxon, found in out.items()}


def marked_as(marks: Mapping[str, Iterable[str]], classifier: str) -> frozenset[str]:
    """The taxa ``marks`` attaches ``classifier`` to."""
    return frozenset(taxon for taxon, found in marks.items() if classifier in found)


def stored_levels(marks: Mapping[str, Iterable[str]]) -> dict[str, str]:
    """``{taxon: level}`` for every taxon marked with a classifier that IS a level word
    (:data:`micyte.domains.taxonomy.rank.RANKS`). Two level words on one taxon is a
    contradiction and that taxon is left to the rule: a record that says two things has
    stated neither."""
    out: dict[str, str] = {}
    for taxon, found in marks.items():
        levels = sorted(label for label in found if label in RANKS)
        if len(levels) == 1:
            out[taxon] = levels[0]
    return out


def crossing_roots(parents: Mapping[str, str], marked: Iterable[str]) -> dict[str, str]:
    """``{taxon: root}`` for every taxon at or beneath a crossbreeding group.

    ``parents`` maps each taxon to its parent (``""`` at a root). The root is the HIGHEST
    marked taxon at or above: a group marked inside a group is part of the wider one, and
    the widest true statement is the one a reader is shown. A taxon under no mark is absent
    from the answer.
    """
    marks = {str(taxon) for taxon in marked}
    out: dict[str, str] = {}

    def root_of(taxon: str) -> str:
        chain: list[str] = []
        current, found = taxon, ""
        while current and current in parents and current not in out and len(chain) <= len(parents):
            chain.append(current)
            current = str(parents.get(current) or "")
        found = out.get(current, "") if current else ""
        # walk back down: the highest mark met first is the root of everything below it
        for node in reversed(chain):
            if not found and node in marks:
                found = node
            if found:
                out[node] = found
        return out.get(taxon, "")

    for taxon in parents:
        if taxon not in out:
            root_of(taxon)
    return out


def can_cross(a: str, b: str, roots: Mapping[str, str]) -> bool:
    """Whether two taxa can interbreed, by the marks alone: one marked taxon is at or above
    both. ``roots`` is :func:`crossing_roots`'s answer. Symmetric; ``False`` for a taxon
    under no mark, whichever side it is on."""
    root = roots.get(a, "")
    return bool(root) and root == roots.get(b, "")


def crossing_name(title: str, *, root_title: str, family_title: str = "") -> str:
    """How a crossbreeding group and its members are written (the operator, 2026-12-28:
    ``Dog (Canis Canidae)``, ``Coyote (Canis Canidae.latrans)``).

    The group is its own name and its family's; a member whose name is the group's with one
    more word is the group, a full stop, and that word. Anything else beneath the group has
    no such name and is written as it always was (``""``).
    """
    root, own = str(root_title or "").strip().lower(), str(title or "").strip().lower()
    if not root or not own:
        return ""
    family = str(family_title or "").strip()
    group = root.capitalize() + (" " + family.capitalize() if family else "")
    if own == root:
        return group
    if own.startswith(root + "_") and "_" not in own[len(root) + 1:]:
        return f"{group}.{own[len(root) + 1:]}"
    return ""


def attached_view(root: str, children: Mapping[str, Sequence[str]],
                  marks: Mapping[str, Iterable[str]]) -> list[dict[str, Any]]:
    """What is shown at a crossbreeding group: ``[{"of", "group", "taxa"}, ...]``.

    ``children`` maps a taxon to its children, in the order they are to be shown. The first
    part is the group's own members (``of`` and ``group`` empty). A member divided into
    groups of breeds (children marked ``breed_group``) is then shown as those groups, each
    naming the member it divides (``of``) and holding its own children, and last whatever
    that member holds in no group (``group`` empty). Breed groups directly beneath the root
    are shown the same way, with ``of`` empty. A part that would hold nothing is left out.

    One level is read: a group's taxa are its children, and what lies beneath them is theirs
    to show.
    """
    sets = marked_as(marks, BREED_GROUP)

    def split(parent: str) -> tuple[list[str], list[str]]:
        kids = [str(kid) for kid in children.get(parent, ())]
        return [k for k in kids if k in sets], [k for k in kids if k not in sets]

    def part(of: str, group: str, taxa: Sequence[str]) -> list[dict[str, Any]]:
        return [{"of": of, "group": group, "taxa": list(taxa)}] if taxa else []

    own_sets, members = split(str(root))
    out = part("", "", members)
    for group in own_sets:
        out += part("", group, [str(kid) for kid in children.get(group, ())])
    for member in members:
        member_sets, loose = split(member)
        if not member_sets:
            continue
        for group in member_sets:
            out += part(member, group, [str(kid) for kid in children.get(group, ())])
        out += part(member, "", loose)
    return out


__all__ = [
    "BREED_GROUP", "CLASSIFIERS", "CLASSIFIER_BRANCH", "CLASSIFIER_DOCUMENT",
    "CROSSBREEDING_GROUP", "attached_view", "can_cross", "crossing_name", "crossing_roots",
    "marked_as", "read_marks", "stored_levels",
]
