"""The registrar's event vocabulary, found in its local domain BY LABEL.

An event entry names its class through the log's scaffold, and its kind, chronology
structure, time unit and cadence by local-domain references. Until 2026-09-09 those lived at
fixed addresses — classes ``1-3-K``, kinds ``1-3-8-K``, structures ``1-5-K``, units ``1-6-K``,
cadence ``1-4-*``, ag categories ``1-2-K`` — and four readers and writers keyed their tables on
them. The local-domain base structure migration moved the registrar's whole classification
under one object (``objects / mycelium_classification``: ``event_class``, ``event_kind`` as its
seventh child, ``chronology_structure``, ``time_unit``, ``cadence``, ``ag_profile``) and kept
the LEAF NUMBERING, so every reference changed its prefix and no table matched: on the live
network map every event drew the generic glyph in group "other" with no kind, the calendar's
cadence read as raw addresses, the registrar's event writer refused every class it was asked
for, and the micyte.com offering export skipped every entry as malformed (2026-09-25).

This module is the one place that knows the shape. The roots are found by their labels in
the tree (``from_log``), with the pre-migration addresses as the fallback for a tree that
predates them (``LEGACY``); a reference is classified by the root it sits under, and every
table keys on the reference's LEAF ORDINAL (``ordinal``), which the migration preserved and
which the offering's wire format already carries. A caller holding a pre-migration address
translates it to the tree's (``translate``).

**The ag categories are read by LABEL, not ordinal (2026-11-11).** The operator regrouped
``ag_profile`` into producer / hub / consumer: farmers_market_host, csa_operator and food_hub
moved under ``hub``, and a ``consumer`` branch was added — so the leaf numbering that the
2026-09-09 migration preserved is exactly what this one changes, and ``1-3-1-2-2`` stopped
meaning farmers market host. A category reference is therefore classified by its LABEL PATH
(``category_path``): the tree's own labels when the vocabulary was read from one, and the
pre-regroup shape's labels (``LEGACY_CATEGORY_LABELS``) for a ``1-2-*`` reference or a tree
that labels none of its categories. A legacy reference translates to the node of this tree
that wears its leaf label, wherever the regroup put it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: The labels the roots wear in the registrar's tree.
CLASS_LABEL = "event_class"
KIND_LABEL = "event_kind"
STRUCTURE_LABEL = "chronology_structure"
UNIT_LABEL = "time_unit"
CADENCE_LABEL = "cadence"
CATEGORY_LABEL = "ag_profile"
ENTITY_LABEL = "entity_class"

#: Asked in this order: a kind sits UNDER the class root; under the legacy shape the entity
#: root ``1-1`` is a prefix of nothing else, and under the migrated tree it is found by label.
ROLES = ("kind", "class", "structure", "unit", "cadence", "category", "entity")


def ordinal(ref: Any) -> int:
    """The leaf ordinal of a local-domain reference — ``1-3-1-3-4`` and ``1-3-4`` are both
    class 4. ``0`` for a blank or malformed reference."""
    text = str(ref or "").strip()
    tail = text.rsplit("-", 1)[-1] if text else ""
    return int(tail) if tail.isdigit() else 0


@dataclass(frozen=True)
class EventVocabulary:
    class_root: str
    kind_root: str
    structure_root: str
    unit_root: str
    cadence_root: str
    category_root: str
    entity_root: str = ""
    #: ``(node, label)`` for every node below the category root, from the tree; empty for
    #: :data:`LEGACY` and for a tree that labels none of them.
    category_labels: tuple[tuple[str, str], ...] = ()

    @classmethod
    def from_log(cls, log: Any) -> EventVocabulary:
        """The roots by label from a :class:`LocalDomainLog` (or anything with ``entries``
        of ``label``-bearing nodes); a root the tree lacks keeps its legacy address."""
        entries = getattr(log, "entries", None) or {}
        return cls.from_labels({str(node): str(getattr(entry, "label", "") or "")
                                for node, entry in entries.items()})

    @classmethod
    def from_labels(cls, labels: dict[str, str]) -> EventVocabulary:
        """The same reading from a plain ``{node: label}`` map — what a reader that already
        holds the tree's labels (the registrar Directory) has in hand."""
        # A ROOT HAS CHILDREN (2026-10-11). The registrar's tree names `ag_profile` twice: a
        # leaf in the list of archetype NAMES (classes / archetypes) and the classification
        # root whose children are producer, farmers_market_host, csa_operator, ... First
        # match took the leaf, every category read "organization", and the map lost its
        # classes. So a label resolves to the first node that heads a subtree, and only a
        # label no subtree carries falls back to its first leaf.
        nodes = list(labels)
        heads = {n for n in nodes if any(m.startswith(n + "-") for m in nodes)}
        by_label: dict[str, str] = {}
        leaf_only: dict[str, str] = {}
        for node, label in labels.items():
            if not label:
                continue
            if node in heads:
                by_label.setdefault(label, node)
            else:
                leaf_only.setdefault(label, node)
        for label, node in leaf_only.items():
            by_label.setdefault(label, node)
        category_root = by_label.get(CATEGORY_LABEL, LEGACY.category_root)
        category_labels = tuple(sorted(
            ((node, label) for node, label in labels.items()
             if node.startswith(category_root + "-") and label),
            key=lambda pair: [int(part) for part in pair[0].split("-") if part.isdigit()]))
        return cls(
            class_root=by_label.get(CLASS_LABEL, LEGACY.class_root),
            kind_root=by_label.get(KIND_LABEL, LEGACY.kind_root),
            structure_root=by_label.get(STRUCTURE_LABEL, LEGACY.structure_root),
            unit_root=by_label.get(UNIT_LABEL, LEGACY.unit_root),
            cadence_root=by_label.get(CADENCE_LABEL, LEGACY.cadence_root),
            category_root=category_root,
            entity_root=by_label.get(ENTITY_LABEL, LEGACY.entity_root),
            category_labels=category_labels if by_label.get(CATEGORY_LABEL) else (),
        )

    def root(self, role: str) -> str:
        return getattr(self, f"{role}_root")

    @staticmethod
    def _under(ref: str, root: str) -> bool:
        return bool(root) and (ref == root or ref.startswith(root + "-"))

    def role_of(self, ref: Any) -> str:
        """``"kind"``, ``"class"``, ``"structure"``, ``"unit"``, ``"cadence"``, ``"category"``
        or ``""``. Kinds sit UNDER the class root, so they are asked first."""
        text = str(ref or "").strip()
        if not text:
            return ""
        for role in ROLES:
            if self._under(text, self.root(role)):
                return role
        return ""

    def below(self, role: str, ref: Any) -> tuple[int, ...]:
        """The ordinals of ``ref`` below ``role``'s root — ``(1, 4)`` for the producer's
        fourth child — or ``()`` when ``ref`` is not under that root."""
        text = str(ref or "").strip()
        root = self.root(role)
        if not self._under(text, root):
            return ()
        tail = text[len(root):].strip("-")
        return tuple(int(part) for part in tail.split("-") if part.isdigit()) if tail else ()

    def is_(self, role: str, ref: Any) -> bool:
        return self.role_of(ref) == role

    def node(self, role: str, *ordinals: int) -> str:
        """The reference of ``ordinals`` under ``role``'s root in THIS tree."""
        return "-".join([self.root(role), *(str(int(o)) for o in ordinals)])

    def category_path(self, ref: Any) -> tuple[str, ...]:
        """The labels from the category root down to ``ref`` — ``("hub",
        "farmers_market_host")`` — or ``()`` when ``ref`` is no category.

        Read from the tree's labels when ``ref`` sits under this tree's category root and the
        tree labels every node on the way; otherwise from the pre-regroup shape's labels, by
        the ordinals below whichever root ``ref`` sits under (a ``1-2-*`` reference, or a tree
        that labels none of its categories)."""
        text = str(ref or "").strip()
        labels = dict(self.category_labels)
        below = self.below("category", text)
        if below and labels:
            node, path = self.category_root, []
            for part in below:
                node = f"{node}-{part}"
                path.append(labels.get(node, ""))
            if all(path):
                return tuple(path)
        if not below:
            below = LEGACY.below("category", text)
        path = [LEGACY_CATEGORY_LABELS.get(below[:depth], "") for depth in range(1, len(below) + 1)]
        return tuple(path) if path and all(path) else ()

    def category_node(self, label: str) -> str:
        """The one node below this tree's category root labelled ``label``, or ``""`` when
        none is, or more than one is (a label two branches share names neither)."""
        found = [node for node, own in self.category_labels if own == str(label or "").strip()]
        return found[0] if len(found) == 1 else ""

    def translate(self, ref: Any) -> str:
        """``ref`` as this tree spells it: a reference already under one of this tree's roots
        is returned as is; a LEGACY category reference becomes the node of this tree wearing
        its leaf label (the 2026-11-11 regroup moved them), and stays as it was when the tree
        labels its categories and no one node wears that label — keeping the ordinal would
        name whatever the regroup put there (``1-2-4``, a food hub, is ``1-3-1-2-4``, a seed
        supplier, in the regrouped tree), while the reference unchanged still reads by its
        own label (``category_path``); any other LEGACY reference is rebuilt under the same
        role here, keeping every ordinal below the root; anything else is returned
        unchanged."""
        text = str(ref or "").strip()
        if not text or self.role_of(text):
            return text
        role = LEGACY.role_of(text)
        if not role:
            return text
        if role == "category" and self.category_labels:
            path = self.category_path(text)
            return (self.category_node(path[-1]) if path else "") or text
        below = text[len(LEGACY.root(role)):].strip("-")
        return "-".join([self.root(role), *below.split("-")]) if below else self.root(role)


#: The pre-2026-09-09 shape, and the fallback for a tree that carries no such labels.
LEGACY = EventVocabulary(
    class_root="1-3", kind_root="1-3-8", structure_root="1-5", unit_root="1-6",
    cadence_root="1-4", category_root="1-2", entity_root="1-1",
)

#: The ag categories as every pre-regroup tree numbered them (and as every ``1-2-*`` reference
#: was written), by ordinal path below the category root.
LEGACY_CATEGORY_LABELS: dict[tuple[int, ...], str] = {
    (1,): "producer", (1, 1): "crop", (1, 2): "orchard", (1, 3): "pasture", (1, 4): "farmstand",
    (1, 5): "apiary", (1, 6): "vineyard", (1, 7): "micro_farm",
    (2,): "farmers_market_host", (3,): "csa_operator", (4,): "food_hub",
    (5,): "seed_supplier", (6,): "organization", (7,): "administrative_sponsor",
}

#: The chronology structures by leaf ordinal, and the log document each one's entries live in.
STRUCTURE_QC, STRUCTURE_HC, STRUCTURE_LC = 2, 3, 4
LOG_BY_STRUCTURE_ORDINAL = {STRUCTURE_QC: "qc_log", STRUCTURE_HC: "hc_log", STRUCTURE_LC: "lc_log"}
#: The event kinds and time units by leaf ordinal.
KIND_OPEN_HOURS, KIND_OFF_SEASON, KIND_HOLIDAY = 1, 2, 3
UNIT_DAY, UNIT_HOUR, UNIT_MINUTE = 1, 2, 3


def log_for_structure(ref: Any) -> str:
    """The log document for a chronology structure reference, by its ordinal; ``""`` when
    the ordinal names no chronology."""
    return LOG_BY_STRUCTURE_ORDINAL.get(ordinal(ref), "")


__all__ = [
    "CADENCE_LABEL", "CATEGORY_LABEL", "CLASS_LABEL", "ENTITY_LABEL", "KIND_HOLIDAY", "KIND_LABEL",
    "KIND_OFF_SEASON", "KIND_OPEN_HOURS", "LEGACY", "LEGACY_CATEGORY_LABELS",
    "LOG_BY_STRUCTURE_ORDINAL", "ROLES",
    "STRUCTURE_HC", "STRUCTURE_LABEL", "STRUCTURE_LC", "STRUCTURE_QC", "UNIT_DAY", "UNIT_HOUR",
    "UNIT_LABEL", "UNIT_MINUTE", "EventVocabulary", "log_for_structure", "ordinal",
]
