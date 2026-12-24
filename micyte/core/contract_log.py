"""A contract's message log — one document per party per contract, rows only added.

The operator's decisions: only the two parties to a contract message each other; each side
keeps its OWN copy of the conversation (2026-11-19, M1); an entry is note-shaped — lines of
printable characters, a budget of 2048 (M3); and entries are LOCKED (2026-12-02): sealed at
rest with the contract's key, so a copy of the store shows who wrote an entry and when, and
never what it says or what kind of entry it is.

## The row

    [utc <stamp>] [msn_id <author>] [title <line>] [title <line>] ...

The lines are the sealed envelope in base64, 64 characters each — the width a title cell
holds (``labels.TITLE_BITS``) in the alphabet it holds. Every entry is this one shape, so the
archetype is one shape and an entry's kind cannot be read off its arity.

## Inside the seal

The entry's place in its log, a kind letter and the body, colon-separated::

    7:m:<text>     a message
    8:r:<n>        the author has read through entry <n> (their own copy)
    9:x:<n>        the author withdrew entry <n> from this copy
    10:c:          the author's account is closed

The place is sealed rather than read off the row's address, because an address here is not
an order: a row's value group is its tuple count, so a three-line message and a ten-line one
are numbered in different families. Sealed, the order cannot be rearranged by anyone who
cannot open the log, and two rows claiming one place are a problem, not a choice.

A withdrawal is an entry, not an edit: the log only grows, and a copy that showed a message
yesterday says today that it was withdrawn rather than silently lacking it. A withdrawal
written in one copy says nothing about the other party's copy — that copy is theirs.

## What is not here

The cipher. ``micyte.core.crypto.channel`` declares the port and a host supplies it; this
module takes the two functions a host's key for this contract gives it, so it stays pure and
installs where no cipher does.
"""

from __future__ import annotations

import base64
from collections.abc import Callable, Iterable
from dataclasses import dataclass

#: A message's budget, counted in UTF-8 bytes of the text (operator, M3: "the 2048 nominal
#: datum"). Sealing adds 28 bytes and base64 a third, so a full message is 44 lines.
MESSAGE_BYTES = 2048
#: One stored line: what a title cell holds.
LINE_CHARS = 64

MESSAGE = "m"
READ = "r"
WITHDRAWN = "x"
CLOSED = "c"
KINDS = frozenset({MESSAGE, READ, WITHDRAWN, CLOSED})


class ContractLogError(ValueError):
    """An entry that cannot be written, or a row that does not read as one."""


def refusal(text: str) -> str:
    """Why ``text`` cannot be sent as a message, or ``""``."""
    body = str(text or "")
    if not body.strip():
        return "A message needs some text."
    size = len(body.encode("utf-8"))
    if size > MESSAGE_BYTES:
        return f"A message holds {MESSAGE_BYTES} bytes; this one is {size}."
    return ""


def payload(seq: int, kind: str, body: str = "") -> bytes:
    """The plaintext entry ``seq`` of its log seals."""
    if int(seq) < 1:
        raise ContractLogError("an entry's place is counted from 1")
    if kind not in KINDS:
        raise ContractLogError(f"no entry kind {kind!r}")
    if kind == MESSAGE:
        refused = refusal(body)
        if refused:
            raise ContractLogError(refused)
    return f"{int(seq)}:{kind}:{body}".encode()


def read_payload(plain: bytes) -> tuple[int, str, str]:
    """``(seq, kind, body)`` from an opened entry."""
    seq, _sep, rest = plain.decode("utf-8").partition(":")
    kind, sep, body = rest.partition(":")
    if not sep or kind not in KINDS or not seq.isdigit() or int(seq) < 1:
        raise ContractLogError("an opened entry carries no place or no kind")
    return int(seq), kind, body


def lines_of(sealed: str) -> list[str]:
    """A sealed envelope (base64) as title lines."""
    text = str(sealed or "")
    if not text or set(text) - set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/="):
        raise ContractLogError("a sealed entry is base64 text")
    return [text[i:i + LINE_CHARS] for i in range(0, len(text), LINE_CHARS)]


def sealed_of(lines: Iterable[str]) -> str:
    """The sealed envelope back from its lines, checked as base64."""
    text = "".join(str(line or "") for line in lines)
    try:
        base64.b64decode(text.encode(), validate=True)
    except Exception:
        raise ContractLogError("an entry's lines are not one base64 envelope") from None
    return text


@dataclass(frozen=True)
class Entry:
    """One row of a log, opened."""

    seq: int
    address: str
    stamp: str
    author: str
    kind: str
    body: str


@dataclass(frozen=True)
class Message:
    """A message as a reader is shown it."""

    seq: int
    address: str
    stamp: str
    author: str
    text: str
    withdrawn: bool


def open_entries(rows: Iterable[tuple[str, str, str, list[str]]],
                 open_sealed: Callable[[str], bytes]) -> tuple[list[Entry], list[str]]:
    """``(entries, problems)`` from ``(address, stamp, author, lines)`` rows, in log order.

    ``open_sealed(envelope, author, stamp)`` opens one envelope; the row's visible cells are
    the host's to bind into the seal. A row that will not open is a PROBLEM named by its
    address, never a message with no text: an unopenable entry is a wrong key, a damaged row
    or a forgery, and showing it as blank would make all three look like silence. So is a
    second row claiming a place already taken.
    """
    entries: dict[int, Entry] = {}
    problems: list[str] = []
    for address, stamp, author, lines in rows:
        try:
            seq, kind, body = read_payload(open_sealed(sealed_of(lines), author, stamp))
        except Exception as exc:  # the cipher's refusal, a bad base64, a missing kind
            problems.append(f"{address}: {type(exc).__name__}")
            continue
        if seq in entries:
            problems.append(f"{address}: a second entry {seq}")
            continue
        entries[seq] = Entry(seq, address, stamp, author, kind, body)
    return [entries[seq] for seq in sorted(entries)], problems


def conversation(entries: Iterable[Entry], *, reader: str) -> tuple[list[Message], int, bool]:
    """``(messages, unread, closed)`` for ``reader`` from their own copy.

    Unread counts the other party's messages placed after the reader's furthest read
    marker. A withdrawn message stays in the list, marked, with no text.
    """
    listed = list(entries)
    withdrawn = {e.body for e in listed if e.kind == WITHDRAWN}
    read_through = 0
    for entry in listed:
        if entry.kind == READ and entry.author == reader and entry.body.isdigit():
            read_through = max(read_through, int(entry.body))
    messages: list[Message] = []
    unread = 0
    closed = False
    for entry in listed:
        if entry.kind == CLOSED:
            closed = True
        if entry.kind != MESSAGE:
            continue
        gone = str(entry.seq) in withdrawn
        messages.append(Message(entry.seq, entry.address, entry.stamp, entry.author,
                                "" if gone else entry.body, gone))
        if entry.author != reader and not gone and entry.seq > read_through:
            unread += 1
    return messages, unread, closed


__all__ = [
    "CLOSED", "KINDS", "LINE_CHARS", "MESSAGE", "MESSAGE_BYTES", "READ", "WITHDRAWN",
    "ContractLogError", "Entry", "Message",
    "conversation", "lines_of", "open_entries", "payload", "read_payload", "refusal",
    "sealed_of",
]
