"""Whose a photograph is, and on what terms it may be shown.

A photograph kept for a taxon is an artifact of the sandbox: a slot under the tree's
``artifacts > image`` branch whose ``art.`` document is the bytes. A photograph somebody else
took is shown on that person's terms, so the terms are kept with it, as cells, one row per
slot in a document beside the tree::

    photo_credits    lcl_id = the slot, title = who made it, nominal = the licence's short
                     name, title = where it came from (a link), title = the licence (a link)
                                                                        [<slot label>.credit]

Three title cells, read in the order they are written: the maker, then the links, of which
the first is the source and the second the licence. A link is told from a name by how it
begins, so a row with no licence link still reads.

THE RULE THIS MODULE HOLDS is which licences a photograph may be kept under
(:func:`reusable`): the ones that let anybody show the picture provided its maker and its
licence are named, which is all a page can promise. A licence that forbids commercial use or
changes is refused, and so is one that asks for the licence's whole text beside every copy.
A writer asks before it files a photograph somebody else took, and writes the row before
anything shows the picture. A reader repeats a credit only when it is complete
(:meth:`Credit.complete`): a maker, a licence, a source link.

A PICTURE WITH NO ROW is shown with no credit line. The rows are what a host owes to other
people; a picture a host made for its own pages has nobody to name, and a reader never
invents a maker for it. So the rule is kept where a photograph is filed, not by hiding
every picture that has no row.

Pure: no store is read here.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

#: The document that holds the rows, in the sandbox that holds the photographs.
CREDITS_DOCUMENT = "photo_credits"
#: A ``title`` cell holds 64 plain characters and a ``nominal`` cell 17.
TEXT_CHARS = 64
LICENCE_CHARS = 17

#: Licence short names a photograph may be kept under, as a pattern over the name the source
#: states. Attribution and share-alike are terms a page can meet; the public domain asks for
#: nothing. Anything else, a name not listed here included, is not kept.
_REUSABLE = re.compile(
    r"^(?:CC0(?: 1\.0)?|Public domain|PDM(?: 1\.0)?|"
    r"CC BY(?:-SA)? [1-4]\.[0-9](?: [A-Za-z]{2,5})?)$")
#: What a short name may NOT contain whatever else it says: no commercial use, no changes.
_REFUSED = re.compile(r"(?:^|[ -])(?:NC|ND)(?:[ -]|$)")


def reusable(licence: Any) -> bool:
    """Whether a photograph under ``licence`` (the source's short name for it, such as
    ``CC BY-SA 4.0``) may be kept and shown."""
    name = " ".join(str(licence or "").split())
    return bool(name) and not _REFUSED.search(name.upper()) and bool(_REUSABLE.fullmatch(name))


#: Letters that are not a plain letter with a mark, and so do not come apart into one, with
#: the plain spelling a reader of the name already knows. Without this table such a letter
#: would be DROPPED, and a name with a letter missing is a name mis-stated.
_SPELLED = str.maketrans({
    "\u00f8": "o", "\u00d8": "O",                                    # o with a stroke
    "\u0142": "l", "\u0141": "L",                                    # l with a stroke
    "\u0111": "d", "\u0110": "D", "\u00f0": "d", "\u00d0": "D",      # d with a stroke, eth
    "\u00fe": "th", "\u00de": "Th",                                  # thorn
    "\u00df": "ss",                                                  # sharp s
    "\u00e6": "ae", "\u00c6": "AE", "\u0153": "oe", "\u0152": "OE",  # joined letters
    "\u0131": "i",                                                   # i without its dot
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',      # curved quotation marks
    "\u2013": "-", "\u2014": "-",                                    # dashes
})


def plain(text: Any, limit: int = TEXT_CHARS) -> str:
    """``text`` as a cell can hold it: plain characters, single spaces, at most ``limit``.

    A letter with a mark is written without it, a letter with a plain spelling of its own
    is written that way (``o`` for o with a stroke, ``ss`` for sharp s), and a character
    with neither is dropped. So a name is shortened and never mis-stated; the source link
    carries it whole.
    """
    import unicodedata

    folded = unicodedata.normalize("NFKD", str(text or "").translate(_SPELLED))
    kept = "".join(ch for ch in folded if " " <= ch <= "~")
    return " ".join(kept.split())[:limit].rstrip()


@dataclass(frozen=True)
class Credit:
    """What one photograph is owed: who made it, under which licence, and where it is from."""

    slot: str
    by: str = ""
    licence: str = ""
    source: str = ""
    licence_url: str = ""

    def complete(self) -> bool:
        """The three things a reader must be shown: a maker, a licence, a source link."""
        return bool(self.by and self.licence and _is_link(self.source))

    def problems(self) -> list[str]:
        """Why this credit may not be written, as sentences. Empty is the only pass."""
        out: list[str] = []
        if not self.slot:
            out.append("a credit names no photograph")
        if not self.by:
            out.append("a credit names no maker")
        if not reusable(self.licence):
            out.append(f"the licence {self.licence!r} does not let the photograph be reused")
        if not _is_link(self.source):
            out.append("a credit gives no link to where the photograph came from")
        if self.licence_url and not _is_link(self.licence_url):
            out.append("the licence link is not a link")
        for what, text, limit in (("maker", self.by, TEXT_CHARS), ("licence", self.licence, LICENCE_CHARS),
                                  ("source link", self.source, TEXT_CHARS),
                                  ("licence link", self.licence_url, TEXT_CHARS)):
            if text != plain(text, limit):
                out.append(f"the {what} does not fit its cell ({limit} plain characters)")
        return out

    def to_dict(self) -> dict[str, str]:
        out = {"by": self.by, "licence": self.licence, "source": self.source}
        if self.licence_url:
            out["licence_url"] = self.licence_url
        return out


def _is_link(text: str) -> bool:
    return str(text or "").startswith("https://") and " " not in str(text)


def _pairs(raw: Any) -> list[tuple[str, Any]]:
    head = raw[0] if isinstance(raw, list) and raw and isinstance(raw[0], list) else []
    return [(str(head[i]), head[i + 1]) for i in range(1, len(head) - 1, 2)]


def credit_head(credit: Credit, *, markers: Mapping[str, str], encode_title: Any,
                encode_nominal: Any) -> list[Any]:
    """The cells of ``credit``'s row after its address, in the order :func:`read_credits`
    reads them. ``markers`` names the sandbox's own ``lcl_id``, ``title`` and ``nominal``;
    the two encoders write a title cell and a nominal cell as that sandbox holds them."""
    head: list[Any] = [markers["lcl_id"], credit.slot, markers["title"], encode_title(credit.by),
                       markers["nominal"], encode_nominal(credit.licence),
                       markers["title"], encode_title(credit.source)]
    if credit.licence_url:
        head += [markers["title"], encode_title(credit.licence_url)]
    return head


def read_credits(rows: Iterable[Any], *, markers: Mapping[str, str], decode_title: Any,
                 decode_nominal: Any) -> dict[str, Credit]:
    """``{slot: Credit}`` from the credit document's rows; the first row for a slot wins.

    A row naming no slot says nothing. Each credit is returned as written: whether it is
    enough to show a picture by is :meth:`Credit.complete`'s to say.
    """
    out: dict[str, Credit] = {}
    for row in rows:
        pairs = _pairs(getattr(row, "raw", row))
        slot = next((str(value) for marker, value in pairs if marker == markers["lcl_id"]), "")
        if not slot or slot in out:
            continue
        titles = [str(decode_title(value) or "").strip() for marker, value in pairs
                  if marker == markers["title"]]
        links = [text for text in titles if _is_link(text)]
        names = [text for text in titles if text and not _is_link(text)]
        licence = next((str(decode_nominal(value) or "").strip() for marker, value in pairs
                        if marker == markers["nominal"]), "")
        out[slot] = Credit(slot=slot, by=names[0] if names else "", licence=licence,
                           source=links[0] if links else "",
                           licence_url=links[1] if len(links) > 1 else "")
    return out


__all__ = ["CREDITS_DOCUMENT", "LICENCE_CHARS", "TEXT_CHARS", "Credit", "credit_head", "plain",
           "read_credits", "reusable"]
