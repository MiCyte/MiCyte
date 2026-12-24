"""AgNet's farm vocabulary and event logs — where they are, and the numbering they are written in.

The operator, 2026-11-30: "There is a ton of leftover farm-related material in the register.
That should only exist in Agnet", the way a trade directory's profiles are further expressed in
its own channel. A farm keeps its IDENTITY in the registrar (its msn node, its card, its legal
row), and everything AgNet says about it lives in AgNet's sandbox:

=========================  =================================================================
the ag types               ``objects / mycelium_classification / ag_profile`` in AgNet's tree
the event vocabulary       ``event_class`` (``event_kind`` its seventh child), ``cadence``,
                           ``chronology_structure``, ``time_unit``, beside it
the profiles               ``agnet/agnet_profiles`` (:mod:`agnet_profiles`)
the market hours, CSA      ``agnet/qc_log``, ``hc_log``, ``lc_log``
pickups and off seasons
=========================  =================================================================

Until then all four lived in the registrar, and AgNet's profiles cited the registrar's tree for
their type. The registrar's tree still names the entity classes (legal, informal,
administrative, natural): a reader that asks what KIND of party an msn is asks the registrar,
and a reader that asks what a farm grows or when its market opens asks AgNet.

A log is written in its sandbox's numbering. The registrar and AgNet number their fields
differently (the subject is ``rf.3-1-2`` in one and ``rf.3-1-4`` in the other), so a reader
takes the markers for the sandbox the log is in (:func:`markers_of`) rather than assuming one.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from micyte.core.datum_ops import field_registry as _fr
from micyte.core.datum_ops import local_domain as _ld
from micyte.core.datum_ops.event_vocabulary import LOG_BY_STRUCTURE_ORDINAL, EventVocabulary
from micyte.core.document_naming import document_in_sandbox
from micyte.core.instance_baseline import LOCAL_DOMAIN_NAMES

SANDBOX = "agnet"
#: The object AgNet's tree keeps its classification under — the registrar's own label for it,
#: so a node moved from one tree to the other keeps its label path.
CLASSIFICATION = "mycelium_classification"
#: The event logs, by chronology: qc (seasonal, by day), hc (weekly), lc (lunar, unused).
LOGS: tuple[str, ...] = tuple(LOG_BY_STRUCTURE_ORDINAL.values())


def _name(document: Any) -> str:
    parts = str(getattr(document, "document_id", "") or "").split(".")
    return parts[3] if len(parts) >= 5 else ""


def _sandbox(document: Any) -> str:
    parts = str(getattr(document, "document_id", "") or "").split(".")
    return parts[2] if len(parts) >= 5 else ""


def local_domain(documents: Iterable[Any], *, sandbox: str = SANDBOX) -> Any | None:
    """``sandbox``'s local domain among ``documents``, or ``None`` when it is not in hand."""
    return next((d for d in documents or ()
                 if document_in_sandbox(str(getattr(d, "document_id", "") or ""), sandbox)
                 and _name(d) in LOCAL_DOMAIN_NAMES), None)


def vocabulary_of(tree: Any) -> EventVocabulary:
    """The vocabulary a local domain holds, found by label. A tree that holds none answers
    with no category labels, so nothing it is asked about classifies."""
    return EventVocabulary.from_log(_ld.read_log(tree)) if tree is not None else EventVocabulary.from_labels({})


def vocabulary(documents: Iterable[Any], *, sandbox: str = SANDBOX) -> EventVocabulary:
    """AgNet's ag types and event vocabulary, from AgNet's own tree among ``documents``."""
    return vocabulary_of(local_domain(documents, sandbox=sandbox))


def event_logs(documents: Iterable[Any], *, sandbox: str = SANDBOX) -> list[Any]:
    """``sandbox``'s event logs among ``documents``, in chronology order."""
    held = {_name(d): d for d in documents or ()
            if document_in_sandbox(str(getattr(d, "document_id", "") or ""), sandbox)
            and _name(d) in LOGS}
    return [held[name] for name in LOGS if name in held]


@dataclass(frozen=True)
class EventMarkers:
    """The markers an event entry's cells are written under, in one sandbox's numbering."""

    msn_id: str
    #: Every local-domain reference (class scaffold, kind, structure, unit): ``rf.3-1-13``,
    #: the address every namespace reads as a TYPE — the registrar's ``lcl_id``, borrowed by
    #: farm under its other name, ``entity_kind``.
    lcl: str
    stamp: str
    span: str
    coordinate: str
    title: str


def event_markers(sandbox: str = SANDBOX) -> EventMarkers:
    """The event markers in the numbering ``sandbox`` speaks."""
    ns = _fr.namespace_for_sandbox(sandbox)
    return EventMarkers(
        msn_id=_fr.marker_in(ns, "msn_id"),
        lcl=_fr.marker_in(ns, "entity_kind"),
        stamp=_fr.marker_in(ns, "ic_stamp"),
        span=_fr.marker_in(ns, "tiu_magnitude"),
        coordinate=_fr.marker_in(ns, "coordinate"),
        title=_fr.marker_in(ns, "title"),
    )


#: The registrar's numbering: what every log was written in before 2026-11-30, and what a log
#: in a sandbox that claims no namespace is read in.
REGISTRAR_MARKERS = event_markers("registrar")


def markers_of(document: Any) -> EventMarkers:
    """The markers ``document``'s entries are written under, by the sandbox it is in."""
    sandbox = _sandbox(document)
    if not sandbox:
        return REGISTRAR_MARKERS
    try:
        return event_markers(sandbox)
    except (KeyError, ValueError):
        return REGISTRAR_MARKERS


__all__ = [
    "CLASSIFICATION", "LOGS", "REGISTRAR_MARKERS", "SANDBOX", "EventMarkers", "event_logs",
    "event_markers", "local_domain", "markers_of", "vocabulary", "vocabulary_of",
]
