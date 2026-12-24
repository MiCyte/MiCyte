"""The rank of a taxon, inferred — and SAID to be inferred.

The ``txa`` tree carries a title per node and nothing else about its level: no column says
"family" or "species". Until 2026-10-19 the only rank knowledge was a pair of regexes in
``fnd_app/scripts/audit_txa_registry.py``, used to audit and never to label. The Almanac
(portal and micyte.com) labels every node's level, so the rule lives here once and every
reader imports it; a stored ``rank`` column on ``taxon_record`` is the side task that makes
the label a fact instead of a reading (a shape change over 4,119 documents, its own window).

**Every answer carries its source.** :func:`infer_ranks` returns ``(rank, "inferred")`` for
every node; when the column exists, the reader that holds it returns ``(rank, "stored")``
and these rules become the fallback. A surface that drops the source would present a
guess as a record, which is what this module exists to prevent.

## The rules, in the order they are tried

The tree is not a clean Linnaean ladder: its roots are cellular / acellular containers, the
virus realms sit beside Archaea, crop GROUPS ("garlic", "leek_storage") hang under families
in the genus position, and three thousand cultivars hang under species. Depth therefore says
nothing on its own; the rules read the NAME first and the NEIGHBOURS second.

1. a root (no parent) is a ``domain``;
2. the known kingdom names (plantae, animalia, fungi, protista, archaea, bacteria,
   eukaryotes as a container) are ``kingdom``;
3. a scientific suffix names its rank: ``-ales`` order, ``-aceae``/``-idae`` family,
   ``-oideae`` subfamily, ``-eae`` tribe, ``-opsida``/``-phyceae``/``-mycetes`` class,
   ``-phyta``/``-mycota`` phylum, ``-viria``/``-virae``/``-virales`` the virus ranks;
4. a binomial slug (``genus_species``) is a ``species`` — and its parent, if that parent's
   slug is the binomial's first word, is a ``genus``;
5. a node under a species is a ``variety`` (cultivars and varieties are not told apart by
   the data); a node under a variety is a ``selection``;
6. a lowercase slug under a family or order that is not a genus is a ``group`` — a crop
   group, the farmer's own grouping, which the tree keeps beside the Linnaean one;
7. a one-word name in a scaffold position (under a domain, kingdom, phylum, class
   or clade), or a capitalised Latin word nothing above matched, is a ``clade``;
8. anything else is ``unranked``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

RANKS: tuple[str, ...] = (
    "domain", "realm", "kingdom", "phylum", "class", "order", "family", "subfamily",
    "tribe", "genus", "species", "variety", "selection", "group", "clade", "unranked",
)

#: Why an answer says what it says. A reader holding a stored column says STORED.
INFERRED = "inferred"
STORED = "stored"

_KINGDOMS = frozenset({"plantae", "animalia", "fungi", "protista", "archaea", "bacteria",
                       "eukaryotes", "eubacteria", "archaebacteria"})
_SUFFIX_RANK: tuple[tuple[str, str], ...] = (
    ("virales", "order"), ("viridae", "family"), ("virae", "kingdom"), ("viria", "realm"),
    ("ales", "order"), ("aceae", "family"), ("oideae", "subfamily"), ("idae", "family"),
    ("ineae", "order"), ("eae", "tribe"), ("opsida", "class"), ("phyceae", "class"),
    ("mycetes", "class"), ("phyta", "phylum"), ("mycota", "phylum"), ("ota", "phylum"),
)
_BINOMIAL = re.compile(r"^[a-z]+_[a-z][a-z-]+$")
_LATIN_WORD = re.compile(r"^[A-Z][a-z]+$")


def _norm(title: Any) -> str:
    return str(title or "").strip()


def rank_of_title(title: Any) -> str:
    """The rank a title alone states, or ``""`` when the name says nothing (rules 2–4, 7)."""
    t = _norm(title)
    if not t:
        return ""
    low = t.lower()
    if low in _KINGDOMS:
        return "kingdom"
    for suffix, rank in _SUFFIX_RANK:
        if low.endswith(suffix) and len(low) > len(suffix) + 1:
            return rank
    if _BINOMIAL.match(t):
        return "species"
    if _LATIN_WORD.match(t):
        return "clade"
    return ""


def infer_ranks(nodes: Mapping[str, Mapping[str, Any]]) -> dict[str, tuple[str, str]]:
    """``addr -> (rank, source)`` for every node of a tree.

    ``nodes`` maps an address to a mapping with ``title`` and ``parent`` (``""`` at a root).
    Children are derived here from the parents, so a caller need not supply them. Pure.
    """
    children: dict[str, list[str]] = {}
    for addr, n in nodes.items():
        parent = str(n.get("parent") or "")
        if parent:
            children.setdefault(parent, []).append(addr)
    out: dict[str, tuple[str, str]] = {}

    def rank(addr: str) -> str:
        if addr in out:
            return out[addr][0]
        n = nodes[addr]
        title = _norm(n.get("title"))
        parent = str(n.get("parent") or "")
        if not parent or parent not in nodes:
            r = "domain"
        else:
            r = rank_of_title(title)
            if r == "species":
                # a binomial is a species only in a Linnaean position: under its genus, or
                # directly under a family-or-higher rank. Under a crop group, a species or
                # a variety, "german_red" is a cultivar that happens to be two words.
                low = title.lower()
                ptitle = _norm(nodes[parent].get("title")).lower()
                if ptitle != low.split("_", 1)[0] and rank(parent) not in (
                        "family", "subfamily", "tribe", "order", "class", "phylum",
                        "kingdom", "clade", "genus"):
                    r = ""
            if r in ("", "clade"):
                # the neighbours: a genus is the parent whose slug heads its children's
                # binomials; under a species sits a variety; under a variety a selection.
                low = title.lower()
                kids = [_norm(nodes[c].get("title")).lower() for c in children.get(addr, ())]
                if low and any(_BINOMIAL.match(k) and k.split("_", 1)[0] == low for k in kids):
                    r = "genus"
                else:
                    prank = rank(parent)
                    if prank == "species":
                        r = "variety"
                    elif prank == "variety":
                        r = "selection"
                    elif prank == "selection":
                        r = "selection"
                    elif prank in ("family", "subfamily", "tribe", "order", "genus", "group") \
                            and title and title == low:
                        r = "group"
                    elif r == "" and "_" not in title and prank in (
                            "domain", "realm", "kingdom", "phylum", "class", "clade"):
                        # a one-word name in a scaffold position (under a kingdom or a
                        # phylum, say "amoebozoa") is a taxon of unstated rank, not a crop
                        r = "clade"
                    elif r == "":
                        r = "clade" if _LATIN_WORD.match(title) else "unranked"
        out[addr] = (r, INFERRED)
        return r

    for addr in nodes:
        rank(addr)
    return out


__all__ = ["INFERRED", "RANKS", "STORED", "infer_ranks", "rank_of_title"]
