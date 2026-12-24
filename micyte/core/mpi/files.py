"""A kept file's rows and the datums of a call are the same datums.

A kept file is a document whose rows ARE the file
(``micyte.core.datum_ops.artifact`` is the grammar):

    2-1-1   [the anchor's Boolean parent, size]    what the file is: so many octets
    3-1-1   [2-1-1, 1]                             one of those
    4-1-1   [3-1-1, 0]                             the 0 that makes it referencable
    5-1-N   [4-1-1, kind, magnitude, width]        the octets, a piece a row

A call says each of them as a tuple-bearing datum, so a ``read`` answers a kept file the
way it answers any document, with no grammar of its own:

    2-1-1, 3-1-1, 4-1-1    one tuple: the reference and the number
    5-1-N                  two tuples on the one reference: the piece as an integer (its
                           octets read big-endian), then its width in octets

The width is said because an integer forgets leading zeros: three octets ``00 00 07`` are
the integer 7, and 7 without its width is one octet. An integer has no upper bound on the
wire (``docs/standards/mpi/frame.md`` §5), so a piece needs no encoding of its own.

:func:`datums_of` reads a file's rows as those datums and :func:`bytes_of` reads a run of
pieces back as octets; ``bytes_of(size, pieces of datums_of(rows))`` is the file. Nothing
here writes a kept file: a kept file is only read.

Pure.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from micyte.core.mss.magnitude import MagnitudeError, decode_magnitude

from .call import Address, Datum, format_address, parse_address
from .paths import MpiFormatError

#: Where a kept file says its size, and the value group its pieces are iterations of.
SIZE = "2-1-1"
PIECES = (5, 1)


class NotAKeptFile(MpiFormatError):
    """Rows, or datums, that are not a kept file's."""


def piece_address(index: int) -> str:
    """The address of a file's ``index``-th piece, counted from 1."""
    return format_address((*PIECES, index))


def _whole(value: Any, what: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int | str):
        raise NotAKeptFile(f"{what} is not a whole number")
    try:
        number = int(value)
    except ValueError:
        raise NotAKeptFile(f"{what} is not a whole number") from None
    if number < 0:
        raise NotAKeptFile(f"{what} is below zero")
    return number


def _octets(piece: int, width: int) -> bytes:
    if width < 1:
        raise NotAKeptFile("a piece is one octet or more")
    try:
        return piece.to_bytes(width, "big")
    except OverflowError:
        raise NotAKeptFile(f"a piece does not fit the {width} octet(s) it says") from None


def datums_of(rows: Iterable[tuple[str, Sequence[Any]]]) -> dict[Address, Datum]:
    """The datums a kept file's rows hold, by address. ``rows`` is each row's address and
    its cells. A row of any other shape is refused: a file with a hole in it is not that
    file."""
    out: dict[Address, Datum] = {}
    for address, cells in rows:
        where = parse_address(str(address))
        cells = list(cells)
        if len(cells) == 2:
            reference = format_address(parse_address(str(cells[0])))
            out[where] = Datum(tuples=((reference, _whole(cells[1], f"the number at {address}")),))
        elif len(cells) == 4:
            reference = format_address(parse_address(str(cells[0])))
            try:
                piece = decode_magnitude(_whole(cells[1], "a kind"), _whole(cells[2], "a magnitude"))
            except MagnitudeError as exc:
                raise NotAKeptFile(f"the piece at {address} does not decode: {exc}") from None
            width = _whole(cells[3], f"the width at {address}")
            _octets(_whole(piece, f"the piece at {address}"), width)
            out[where] = Datum(tuples=((reference, piece), (reference, width)))
        else:
            raise NotAKeptFile(f"the row at {address} has {len(cells)} cells; a kept file's has "
                               "two or four")
    return out


def size_of(datum: Datum) -> int:
    """The size the datum at :data:`SIZE` says, in octets."""
    if not isinstance(datum, Datum) or len(datum.tuples) != 1:
        raise NotAKeptFile("a file's size is one reference and one number")
    return _whole(datum.tuples[0][1], "a file's size")


def octets_of(datum: Datum) -> bytes:
    """The octets one piece says."""
    if not isinstance(datum, Datum) or len(datum.tuples) != 2:
        raise NotAKeptFile("a piece is two values on one reference: its octets and its width")
    (first, piece), (second, width) = datum.tuples
    if first != second:
        raise NotAKeptFile("a piece's two values are on one reference")
    return _octets(_whole(piece, "a piece"), _whole(width, "a piece's width"))


def bytes_of(size: int, pieces: Iterable[Datum]) -> bytes:
    """The file a run of pieces says, refused unless it is ``size`` octets long."""
    blob = b"".join(octets_of(piece) for piece in pieces)
    if len(blob) != size:
        raise NotAKeptFile(f"the pieces hold {len(blob)} octets and the file says {size}")
    return blob


__all__ = ["PIECES", "SIZE", "NotAKeptFile", "bytes_of", "datums_of", "octets_of",
           "piece_address", "size_of"]
