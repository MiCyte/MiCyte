"""Test vectors for MPI v0, generated FROM the Python reference.

    python -m micyte.core.mpi.vectors --write   # (re)write docs/standards/mpi/vectors/*.json
    python -m micyte.core.mpi.vectors --check   # exit 1 if a file differs from this build's

The specification is ``docs/standards/mpi/``; these are its test vectors. They are made
here, by the codec they describe, so a vector cannot disagree with the reference;
``--check`` (and ``micyte/tests/unit/test_the_mpi_vectors_are_the_reference.py``) fails when
the committed files are not what this build makes.

``paths.json``: SAMRAS paths in text and in bits, what a path of the system tree names, the address
among instances, and library cites; with the spellings a reader must refuse.

``frames.json``: call frames and answer frames. Each has its bits, its packed bytes, the
fields it is made of in order, and the call or answer it says (in the JSON spelling). A
frame with an ``active_set`` indexes the table its receiver holds: it is decoded with that
set, and refused without one. ``refused`` lists bit strings a decoder must refuse.

``calls.json``: the JSON spelling. Each call with the frame the reference makes of it when
the frame carries its own table; other spellings a reader accepts and what each is read as;
and JSON a reader must refuse.

``hardware.json``: the hardware tree, a draft (``hardware-tree.md``). A small tree of devices
with each node's route key and Ethernet addresses, what every junction of it does with a
frame for every node, and the paths, keys and addresses a reader must refuse.

The addresses are invented: the msn below is under a county that does not exist.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from ..mss.document_codec import _g_encode
from . import hardware
from .call import (
    DONE,
    STATUS_NAMES,
    VERBS,
    Answer,
    Call,
    Datum,
    Profile,
    Target,
    TupleEdit,
    answer_from_json,
    answer_to_json,
    call_from_json,
    call_to_json,
)
from .frame import (
    ANSWER_CODE,
    PARTS_MAX,
    VERSION,
    answer_fields,
    call_fields,
    decode,
    decode_answer,
    decode_call,
    encode_call,
    pack,
    unpack,
)
from .paths import (
    BRANCH,
    FIELD_MAX,
    ROOT,
    Cite,
    MpiFormatError,
    address,
    check_of,
    decode_path,
    encode_cite,
    encode_path,
    fixed,
    format_check,
    format_path,
    g,
    kind_of,
    node,
    parse_path,
    under,
)

#: Where the vectors live in a checkout (the package installed elsewhere has no docs/).
OUT_DIR = Path(__file__).resolve().parents[3] / "docs" / "standards" / "mpi" / "vectors"
GENERATED_BY = "python -m micyte.core.mpi.vectors"

# --------------------------------------------------------------------------- #
# The worked example of docs/standards/mpi/frame.md. Every number is invented.
# --------------------------------------------------------------------------- #
#: The instance that offers the library: an msn under a county that does not exist.
REGISTRAR = (3, 2, 3, 17, 99, 1, 1, 1, 1, 1)
#: Its library sandbox is 2; the base is that sandbox's first source; this is version 3.
LIBRARY = (1, 4, 2, 1, 3)
LIBRARY_HASH = "sha256:" + hashlib.sha256(b"micyte.mpi.vectors: library version 3").hexdigest()
NEWER_HASH = "sha256:" + hashlib.sha256(b"micyte.mpi.vectors: library version 4").hexdigest()
LOCAL_HASH = "sha256:" + hashlib.sha256(b"micyte.mpi.vectors: a local library").hexdigest()
#: In that base a time stamp is at 3-1-1 and a temperature at 3-1-2.
STAMP_AT, TEMPERATURE_AT = "3-1-1", "3-1-2"
#: The home instance seats a thermostat at its climate sandbox and a thermometer under it.
MANAGER, MODULE = (1, 4, 5), (1, 4, 5, 3)
#: One entry every ten minutes for thirty days.
ENTRIES = 4320
STAMP = 14_191_600           # minutes since 2000-01-01
KELVIN = 29315               # 293.15 K, in hundredths
CELSIUS = 2315               # the same, as hundredths of a degree Celsius
LOG = [STAMP_AT, TEMPERATURE_AT]

_CITE = Cite(REGISTRAR, LIBRARY, check_of(LIBRARY_HASH))
_BLANK = Datum(tuples=((STAMP_AT, ""), (TEMPERATURE_AT, "")))
_READING = Datum(tuples=((STAMP_AT, STAMP), (TEMPERATURE_AT, KELVIN)))


@dataclass(frozen=True)
class Case:
    name: str
    note: str
    call: Call
    active_set: tuple[str, ...] | None = None


def conversation() -> list[Case]:
    """What a thermometer says in its whole life: its profile once, its log once a month,
    then readings. The same list is the specification's worked example and the demo."""
    here = Target(None, "one", "4-2-2160")
    return [
        Case("profile", "Who I am, and which library version I speak.",
             Call("write", Target(), None, Profile(_CITE, 41, "thermometer"))),
        Case("define-log", "My log: 4,320 entries of (stamp, temperature) from 4-2-1, all empty.",
             Call("write", Target(None, "run", "4-2-1", ENTRIES), None, _BLANK)),
        Case("reading-at-cursor", "A reading, stamp and temperature, into the first blank entry.",
             Call("edit", Target(None, "cursor"), None, _READING), tuple(LOG)),
        Case("reading-at-address", "The same reading at a named entry.",
             Call("edit", here, None, _READING), tuple(LOG)),
        Case("temperature-at-address", "The temperature alone, at a named entry.",
             Call("edit", here, None, TupleEdit(1, KELVIN))),
        Case("temperature-at-cursor", "The temperature alone, into the first blank entry.",
             Call("edit", Target(None, "cursor"), None, TupleEdit(1, KELVIN))),
        Case("temperature-at-cursor-celsius", "The same, as hundredths of a degree Celsius.",
             Call("edit", Target(None, "cursor"), None, TupleEdit(1, CELSIUS))),
        Case("relayed", "The thermostat sends the thermometer's reading for it.",
             Call("edit", here, MODULE, TupleEdit(1, KELVIN))),
    ]


def more_calls() -> list[Case]:
    """Every other production of the grammar, once."""
    module = Target(MODULE)
    newer = Cite(REGISTRAR, (1, 4, 2, 1, 4), check_of(NEWER_HASH))
    local = Cite((), (1, 4, 2, 1, 1), check_of(LOCAL_HASH))
    kinds = Datum(tuples=(("3-1-1", -1), ("3-1-2", 0), ("3-1-3", True), ("3-1-3", False),
                          ("3-1-4", 2 ** 70), ("3-1-4", -(2 ** 64)), ("3-1-5", "Café 日本 🌱")),
                  title="every kind")
    return [
        Case("read-profile", "A party reads its own profile.", Call("read")),
        Case("read-cursor", "Which entry is the first blank one?",
             Call("read", Target(None, "cursor"))),
        Case("read-one", "One datum of a named node.",
             Call("read", Target(MODULE, "one", "4-2-7"))),
        Case("read-run", "Three sibling datums of a named node.",
             Call("read", Target(MODULE, "run", "4-2-1", 3))),
        Case("read-a-version", "Two datums of a fixed version of a source.",
             Call("read", Target((*MODULE, 1), "run", "4-2-1", 2))),
        Case("read-the-instance", "The instance's own node, named.", Call("read", Target((1,)))),
        Case("delete-one", "Remove one datum.", Call("delete", Target(None, "one", "4-2-4320"))),
        Case("delete-run", "Remove a run.", Call("delete", Target(MODULE, "run", "4-2-1", ENTRIES))),
        Case("retire", "The party above retires a node.", Call("delete", module)),
        Case("profile-from-above", "The party above moves a module to a newer library version.",
             Call("edit", module, None, Profile(newer, 41, "thermometer"))),
        Case("profile-local-library",
             "A library the receiving instance itself holds: the cite's msn is empty. No type.",
             Call("write", Target(), None, Profile(local, 0, "bench sensor"))),
        Case("setpoint", "Control goes down as an edit: a setpoint, in a manager's document.",
             Call("edit", Target((*MANAGER, 1), "one", "4-1-1"), None, TupleEdit(0, 29415))),
        Case("every-kind",
             "Integers (negative, zero, past 2^64), both booleans, text outside the Basic "
             "Multilingual Plane, a title; a table of five, so a reference is three bits.",
             Call("write", Target(None, "one", "4-4-1"), None, kinds)),
        Case("table-of-one", "A table of one entry: a reference takes no bits.",
             Call("write", Target(None, "one", "4-1-1"), None,
                  Datum(tuples=((TEMPERATURE_AT, 2150),)))),
        Case("refs-only", "A refs-only datum with a title.",
             Call("write", Target(None, "one", "5-0-1"), None,
                  Datum(refs=("4-2-1", "4-2-2"), title="a pair"))),
        Case("refs-only-twice", "The same reference twice, on a table of one: no bits each.",
             Call("write", Target(None, "one", "5-0-2"), None, Datum(refs=("4-2-1", "4-2-1")))),
        Case("no-references", "A datum that references nothing: the table is empty.",
             Call("write", Target(None, "one", "0-0-4"), None, Datum(title="a rudiment"))),
        Case("empty-title", "The empty title is a title, not the absence of one.",
             Call("write", Target(None, "one", "4-1-2"), None,
                  Datum(tuples=((TEMPERATURE_AT, ""),), title=""))),
        Case("stored-table-of-three",
             "The receiver's active set has three entries, so a reference is two bits.",
             Call("edit", Target(None, "one", "4-2-9"), None, _READING),
             (STAMP_AT, TEMPERATURE_AT, "3-1-7")),
        Case("edit-with-its-own-table", "An edit that carries its table: a new reference.",
             Call("edit", Target(None, "one", "4-2-9"), None,
                  Datum(tuples=((STAMP_AT, STAMP), ("3-1-9", 5))))),
        Case("relayed-define", "A manager defines a module's log for it.",
             Call("write", Target(None, "run", "4-2-1", ENTRIES), MODULE, _BLANK)),
        Case("relayed-from-a-sandbox-seat", "The relayed party is seated at a sandbox node.",
             Call("read", Target(MODULE, "cursor"), MANAGER)),
        Case("run-of-two", "The shortest run.",
             Call("write", Target(None, "run", "4-2-1", 2), None, _BLANK)),
    ]


def answers() -> list[tuple[str, str, Answer]]:
    half = Datum(tuples=((STAMP_AT, ""), (TEMPERATURE_AT, KELVIN)))
    out = [(f"status-{i}", f"{name[:1].upper()}{name[1:]}.", Answer(i))
           for i, name in enumerate(STATUS_NAMES)]
    return [
        *out,
        ("status-not-named", "A status this version does not name is still read.", Answer(9)),
        ("read-profile", "What a read of a node itself answers.",
         Answer(DONE, Target(None, "self"), Profile(_CITE, 41, "thermometer"))),
        ("read-one", "One datum, with the table its references index.",
         Answer(DONE, Target(None, "one", "4-2-7"), None, (_READING,))),
        ("read-cursor", "A read of the cursor answers the blank datum, by its address.",
         Answer(DONE, Target(None, "one", "4-2-2160"), None, (_BLANK,))),
        ("read-run", "Three datums and one table: a filled entry, a half-filled one, a blank.",
         Answer(DONE, Target(None, "run", "4-2-1", 3), None, (_READING, half, _BLANK))),
        ("read-no-references", "A datum that references nothing: an empty table.",
         Answer(DONE, Target(None, "one", "0-0-4"), None, (Datum(title="a rudiment"),))),
    ]


# --------------------------------------------------------------------------- #
# What a decoder must refuse
# --------------------------------------------------------------------------- #
def _addr(text: str) -> str:
    layer, group, iteration = (int(part) for part in text.split("-"))
    return g(layer) + g(group) + g(iteration - 1)


def _call_head(verb: str, select: str, *, actor: str = "0", where: str = "0") -> str:
    code = {"self": "00", "cursor": "01", "one": "10", "run": "11"}[select]
    return g(VERSION) + fixed(VERBS.index(verb), 3) + actor + where + code


def refused_frames() -> list[dict]:
    good = {case.name: "".join(bits for _, bits in call_fields(case.call, active_set=case.active_set))
            for case in conversation()}
    write_one = _call_head("write", "one") + _addr("4-2-1")
    edit_tuple = _call_head("edit", "cursor") + "0" + g(1)
    done = g(VERSION) + fixed(ANSWER_CODE, 3) + g(DONE)
    blank = "0" + g(2) + ("0" + g(1) + g(0)) + ("1" + g(1) + g(0)) + "0"
    cases = [
        ("empty", "No bits: the version is missing.", ""),
        ("version-1", "A frame of a later version.", g(1) + good["profile"][1:]),
        ("verb-101", "A reserved verb code.", g(VERSION) + "101"),
        ("verb-110", "A reserved verb code.", g(VERSION) + "110"),
        ("verb-111", "A reserved verb code.", g(VERSION) + "111"),
        ("cut-in-the-head", "A frame cut in its head.", good["temperature-at-cursor"][:5]),
        ("cut-in-a-value", "A frame cut seven bits short.", good["temperature-at-cursor"][:-7]),
        ("one-bit-more-0", "A whole frame and one bit.", good["temperature-at-cursor"] + "0"),
        ("one-bit-more-1", "A whole frame and one bit.", good["temperature-at-cursor"] + "1"),
        ("write-at-the-cursor", "A write names an address; the cursor is for an edit.",
         _call_head("write", "cursor")),
        ("delete-at-the-cursor", "A delete names what it removes.",
         _call_head("delete", "cursor")),
        ("edit-a-run", "An edit changes one datum.",
         _call_head("edit", "run") + _addr("4-2-1") + g(0)),
        ("actor-is-the-instance", "A relayed actor is below the sender, so never the root.",
         _call_head("read", "self", actor="1" + encode_path(()))),
        ("actor-is-a-version", "A version node is never a seat.",
         _call_head("read", "self", actor="1" + encode_path((4, 5, 3, 1)))),
        ("actor-is-the-branch", "The branch that holds the sandboxes is not a node, so never a seat.",
         _call_head("read", "self", actor="1" + encode_path((4,)))),
        ("node-below-a-version", "A path of the system tree ends at a version.",
         _call_head("read", "self", where="1" + encode_path((4, 5, 3, 1, 1)))),
        ("node-under-another-branch", "A call names the instance or a node beneath 1-4.",
         _call_head("read", "self", where="1" + encode_path((3, 5)))),
        ("node-is-the-branch", "1-4 holds the sandboxes and names none.",
         _call_head("read", "self", where="1" + encode_path((4,)))),
        ("uses-out-of-order", "A table is in canonical order.",
         write_one + "1" + g(2) + _addr("3-1-2") + _addr("3-1-1") + blank),
        ("uses-twice", "A table names an address once.",
         write_one + "1" + g(2) + _addr("3-1-1") + _addr("3-1-1") + blank),
        ("uses-not-below", "A reference names a lower layer than the datum's own.",
         write_one + "1" + g(1) + _addr("4-1-1") + "0" + g(1) + g(1) + g(0) + "0"),
        ("uses-not-below-unused", "The same, though no reference uses the entry.",
         write_one + "1" + g(2) + _addr("3-1-1") + _addr("4-1-1") + "0" + g(1) + "0" + g(1) + g(0) + "0"),
        ("reference-past-the-table", "A table of three, and a reference to its fourth entry.",
         write_one + "1" + g(3) + _addr("3-1-1") + _addr("3-1-2") + _addr("3-1-3")
         + "0" + g(1) + "11" + g(1) + g(0) + "0"),
        ("tuple-bearing-with-no-tuples", "A datum with no tuples is refs-only.",
         write_one + "1" + g(0) + "0" + g(0) + "0"),
        ("value-kind-3", "Kinds are 0, 1 and 2.", edit_tuple + g(3) + g(0)),
        ("boolean-2", "A boolean is 0 or 1.", edit_tuple + g(2) + g(2)),
        ("text-not-utf8", "One byte, 0xFF.", edit_tuple + g(1) + g(1) + "11111111"),
        ("text-longer-than-the-frame", "Five bytes promised, one present.",
         edit_tuple + g(1) + g(5) + "01100001"),
        ("cite-not-a-version", "A cite names a version; this one stops at a source.",
         _call_head("write", "self") + encode_path(REGISTRAR) + encode_path((4, 2, 1))
         + fixed(0, 32) + g(0) + g(0)),
        ("count-above-the-limit", "A path of 2^32 ordinals: no field is above 2^32 - 1.",
         _call_head("read", "self", actor="1" + _g_encode(FIELD_MAX + 1))),
        ("more-ordinals-than-bits", "A path of forty ordinals in a frame with ten bits left.",
         _call_head("read", "self", actor="1" + g(40) + "1111111111")),
        ("too-many-references", "65,536 references in one frame, at no bits each.",
         _call_head("write", "one") + _addr("5-0-1") + "1" + g(1) + _addr("4-2-1")
         + "1" + g(PARTS_MAX + 1) + "0"),
        ("tuple-index-above-the-limit", "A tuple index of 65,535.",
         _call_head("edit", "cursor") + "0" + g(PARTS_MAX) + g(0) + g(0)),
        ("run-past-the-last-iteration", "A run of two from iteration 2^32.",
         _call_head("read", "run") + g(4) + g(2) + g(FIELD_MAX) + g(0)),
        ("answer-cut-after-done", "A done answer says whether something was read.", done),
        ("answer-refused-and-more", "Only a done answer carries what was read.",
         g(VERSION) + fixed(ANSWER_CODE, 3) + g(1) + "0"),
        ("answer-names-the-cursor", "An answer names the datum at the cursor by its address.",
         done + "1" + "01"),
        ("answer-without-its-table", "An answer writes the table its references index.",
         done + "1" + "10" + _addr("4-2-7") + "0" + blank),
        ("answer-run-longer-than-the-frame", "A run of 4,320 datums in a frame with none.",
         done + "1" + "11" + _addr("4-2-1") + g(ENTRIES - 2) + "1" + g(0)),
    ]
    out = []
    for name, note, bits in cases:
        try:
            decode(bits, LOG)
        except MpiFormatError:
            out.append({"name": name, "note": note, "bits": bits})
            continue
        raise AssertionError(f"the reference ACCEPTS {name}")
    return out


def refused_calls() -> list[dict]:
    """JSON a reader must refuse, each refused by the reference when this file is made."""
    def call(**parts: object) -> dict:
        return {"schema": "micyte.mpi.call.v0", **parts}

    blank = {"tuples": [[STAMP_AT, ""], [TEMPERATURE_AT, ""]]}
    library = {"msn": format_path(REGISTRAR), "node": format_path(LIBRARY), "check": "00000000"}
    profile = {"library": library, "type": 41, "title": "thermometer"}
    edit = {"tuple": 1, "value": KELVIN}
    cases: list[tuple[str, str, object]] = [
        ("not-an-object", "A call is a JSON object.", ["read"]),
        ("no-schema", "The schema names the version.", {"verb": "read"}),
        ("another-schema", "A call of another version.",
         {"schema": "micyte.mpi.call.v1", "verb": "read"}),
        ("unknown-key", "A key the grammar does not have is refused, never skipped.",
         call(verb="read", traget={"datum": "cursor"})),
        ("unknown-verb", "There are four verbs.", call(verb="append")),
        ("write-at-the-cursor", "A write names an address.",
         call(verb="write", target={"datum": "cursor"}, body={"datum": blank})),
        ("edit-a-run", "An edit changes one datum.",
         call(verb="edit", target={"datum": "4-2-1", "count": 3}, body=edit)),
        ("read-with-a-body", "A read carries nothing.",
         call(verb="read", target={"datum": "4-2-1"}, body=edit)),
        ("write-without-a-body", "A write carries what it writes.",
         call(verb="write", target={"datum": "4-2-1"})),
        ("write-one-tuple", "One tuple is an edit's body.",
         call(verb="write", target={"datum": "4-2-1"}, body=edit)),
        ("profile-at-an-address", "A profile is the body of the node itself.",
         call(verb="write", target={"datum": "4-2-1"}, body={"profile": profile})),
        ("tuples-and-refs", "A datum is refs-only or tuple-bearing.",
         call(verb="write", target={"datum": "4-2-1"},
              body={"datum": {**blank, "refs": [STAMP_AT]}})),
        ("no-tuples", "A tuple-bearing datum has a tuple.",
         call(verb="write", target={"datum": "4-2-1"}, body={"datum": {"tuples": []}})),
        ("a-fraction", "A value is an integer, text or a boolean.",
         call(verb="edit", target={"datum": "4-2-1"}, body={"tuple": 1, "value": 293.15})),
        ("a-null", "Empty is the empty text.",
         call(verb="edit", target={"datum": "4-2-1"}, body={"tuple": 1, "value": None})),
        ("int-with-a-leading-zero", "A large integer is decimal digits, one spelling.",
         call(verb="edit", target={"datum": "4-2-1"}, body={"tuple": 1, "value": {"int": "007"}})),
        ("iteration-0", "Iterations start at 1.", call(verb="read", target={"datum": "4-2-0"})),
        ("address-with-a-leading-zero", "An address has one spelling.",
         call(verb="read", target={"datum": "04-2-1"})),
        ("address-of-two", "An address is layer-group-iteration.",
         call(verb="read", target={"datum": "4-2"})),
        ("node-not-under-1", "A path of the system tree starts at its instance.",
         call(verb="read", target={"node": "2-4-5-3"})),
        ("node-with-a-zero", "An ordinal starts at 1.", call(verb="read", target={"node": "1-4-0-3"})),
        ("node-under-another-branch", "A call names the instance or a node beneath 1-4.",
         call(verb="read", target={"node": "1-3-5"})),
        ("node-is-the-branch", "1-4 holds the sandboxes and names none.",
         call(verb="read", target={"node": "1-4"})),
        ("node-past-a-version", "A path of the system tree ends at a version.",
         call(verb="read", target={"node": "1-4-5-3-1-1"})),
        ("actor-is-the-instance", "A relayed actor is below the sender.",
         call(verb="read", actor="1")),
        ("actor-is-a-version", "A version node is never a seat.",
         call(verb="read", actor="1-4-5-3-1")),
        ("run-of-one", "A run is two or more; one datum is written as one.",
         call(verb="read", target={"datum": "4-2-1", "count": 1})),
        ("count-at-the-cursor", "The cursor takes no count.",
         call(verb="read", target={"datum": "cursor", "count": 2})),
        ("count-with-no-address", "A count belongs to an address.",
         call(verb="read", target={"count": 2})),
        ("check-in-capitals", "A check is eight lowercase hex digits.",
         call(verb="write", body={"profile": {**profile, "library": {**library, "check": "9F3A6C01"}}})),
        ("cite-of-a-source", "A cite names a version.",
         call(verb="write", body={"profile": {**profile, "library": {**library, "node": "1-4-2-1"}}})),
        ("type-below-0", "A type is a source ordinal, or 0.",
         call(verb="write", body={"profile": {**profile, "type": -1}})),
        ("reference-not-below", "A reference names a lower layer than the datum's own.",
         call(verb="write", target={"datum": "4-2-2"}, body={"datum": {"tuples": [["4-2-1", 1]]}})),
    ]
    out = []
    for name, note, spelled in cases:
        try:
            call_from_json(spelled)
        except MpiFormatError:
            out.append({"name": name, "note": note, "json": spelled})
            continue
        raise AssertionError(f"the reference ACCEPTS {name}")
    for name, note, text in (("not-json", "Text that is not JSON.", "{verb: read}"),):
        try:
            call_from_json(text)
        except MpiFormatError:
            out.append({"name": name, "note": note, "text": text})
            continue
        raise AssertionError(f"the reference ACCEPTS {name}")
    return out


# --------------------------------------------------------------------------- #
# The files
# --------------------------------------------------------------------------- #
def _same(left: dict, right: dict, name: str) -> None:
    """Two JSON spellings are one, compared as text: Python holds True equal to 1, and a
    vector must not."""
    if json.dumps(left, sort_keys=True) != json.dumps(right, sort_keys=True):
        raise AssertionError(f"{name}: {left!r} is not {right!r}")


def _stands_alone(bits: str, name: str, active_set: tuple[str, ...] | None) -> None:
    """No frame is the beginning of another: every shorter cut is refused, and so is the
    frame with one more bit of either value."""
    for other in (*(bits[:cut] for cut in range(len(bits))), bits + "0", bits + "1"):
        try:
            decode(other, active_set)
        except MpiFormatError:
            continue
        raise AssertionError(f"{name}: {len(other)} bits of it decode as a frame")


def _entry(name: str, note: str, fields: list[tuple[str, str]]) -> dict:
    bits = "".join(part for _, part in fields)
    packed = pack(bits)
    assert unpack(packed) == bits, name
    return {"name": name, "note": note, "bits": bits, "bit_length": len(bits),
            "packed_hex": packed.hex(), "byte_length": len(packed),
            "fields": [[label, part] for label, part in fields]}


def build_frames() -> dict:
    frames = []
    for case in (*conversation(), *more_calls()):
        entry = _entry(case.name, case.note, call_fields(case.call, active_set=case.active_set))
        spelled = call_to_json(case.call)
        _same(call_to_json(decode_call(entry["bits"], case.active_set)), spelled, case.name)
        _stands_alone(entry["bits"], case.name, case.active_set)
        if case.active_set is not None:
            entry["active_set"] = list(case.active_set)
            try:
                decode_call(entry["bits"])
            except MpiFormatError:
                pass
            else:
                raise AssertionError(f"{case.name} decodes with no active set")
        entry["call"] = spelled
        frames.append(entry)
    said = []
    for name, note, answer in answers():
        entry = _entry(name, note, answer_fields(answer))
        _same(answer_to_json(decode_answer(entry["bits"])), answer_to_json(answer), name)
        _stands_alone(entry["bits"], name, None)
        entry["answer"] = answer_to_json(answer)
        said.append(entry)
    # The receiver's set decides what an index means: the same bits, another document.
    other = (STAMP_AT, "3-1-5")
    again = Call("edit", Target(None, "cursor"), None,
                 Datum(tuples=((STAMP_AT, STAMP), ("3-1-5", KELVIN))))
    twin = _entry("reading-at-cursor-other-set",
                  "The bits of reading-at-cursor, read by a receiver whose active set differs.",
                  call_fields(again, active_set=other))
    assert twin["bits"] == frames[2]["bits"], "the twin is not the same bits"
    twin["active_set"] = list(other)
    twin["call"] = call_to_json(again)
    frames.append(twin)
    return {
        "schema": "micyte.mpi.vectors.frames.v0", "generated_by": GENERATED_BY,
        "version": VERSION,
        "verbs": {verb: fixed(code, 3) for code, verb in enumerate(VERBS)},
        "answer_code": fixed(ANSWER_CODE, 3),
        "statuses": {str(code): name for code, name in enumerate(STATUS_NAMES)},
        "limits": {"field_max": str(FIELD_MAX), "parts_max": PARTS_MAX},
        "frames": frames, "answers": said, "refused": refused_frames(),
    }


def build_calls() -> dict:
    calls = []
    for case in (*conversation(), *more_calls()):
        spelled = call_to_json(case.call)
        bits = encode_call(case.call)
        _same(call_to_json(call_from_json(json.dumps(spelled))), spelled, case.name)
        _same(call_to_json(decode_call(bits)), spelled, case.name)
        calls.append({"name": case.name, "note": case.note, "json": spelled, "bits": bits,
                      "packed_hex": pack(bits).hex()})
    said = []
    for name, note, answer in answers():
        spelled = answer_to_json(answer)
        _same(answer_to_json(answer_from_json(json.dumps(spelled))), spelled, name)
        bits = "".join(part for _, part in answer_fields(answer))
        said.append({"name": name, "note": note, "json": spelled, "bits": bits,
                     "packed_hex": pack(bits).hex()})
    by_name = {entry["name"]: entry["json"] for entry in calls}
    edit = by_name["temperature-at-cursor"]
    spellings = [
        ("a-small-integer-as-text", "An integer may be written {\"int\": \"...\"} at any size.",
         {**edit, "body": {"tuple": 1, "value": {"int": str(KELVIN)}}}, "temperature-at-cursor"),
        ("a-null-title", "A title that is null is no title.",
         {**by_name["define-log"],
          "body": {"datum": {**by_name["define-log"]["body"]["datum"], "title": None}}},
         "define-log"),
        ("an-empty-target", "An empty target is the actor's own node, itself.",
         {**by_name["read-profile"], "target": {}}, "read-profile"),
    ]
    also = []
    for name, note, spelled, same_as in spellings:
        _same(call_to_json(call_from_json(spelled)), by_name[same_as], name)
        also.append({"name": name, "note": note, "json": spelled, "read_as": same_as})
    return {"schema": "micyte.mpi.vectors.calls.v0", "generated_by": GENERATED_BY,
            "calls": calls, "answers": said, "also_read": also, "refused": refused_calls()}


def _refuses(function, *args: object) -> bool:
    try:
        function(*args)
    except MpiFormatError:
        return True
    return False


def build_paths() -> dict:
    texts = ["1", "1-4", "1-4-5", "1-4-5-3", "1-4-5-3-1", "17-77-1", format_path(REGISTRAR),
             "1-4096-4097", f"1-{FIELD_MAX + 1}"]
    paths = []
    for text in texts:
        ordinals = parse_path(text)
        bits = encode_path(ordinals)
        assert decode_path(bits) == ordinals and format_path(ordinals) == text
        paths.append({"text": text, "bits": bits})
    text_refused = [
        ("empty", ""), ("a-hyphen", "-"), ("trailing-hyphen", "1-"), ("leading-hyphen", "-1"),
        ("empty-segment", "1--3"), ("zero", "1-0-3"), ("only-zero", "0"),
        ("leading-zero", "01-5"), ("a-letter", "1-5-x"), ("another-script", "1-5-٣"),
        ("a-space", " 1-5"), ("a-sign", "1-+5"), ("above-the-limit", f"1-{FIELD_MAX + 2}"),
    ]
    for name, text in text_refused:
        if not _refuses(parse_path, text):
            raise AssertionError(f"the reference READS the path text {name}")
    bits_refused = [
        ("empty", "No count.", ""),
        ("cut-count", "A count cut off mid-code.", "000"),
        ("cut-ordinal", "Three ordinals promised, two present.", g(3) + g(0) + g(4)),
        ("more-than-bits", "Forty ordinals promised in six bits.", g(40) + "101010"),
        ("ordinal-above-the-limit", "An ordinal of 2^32 + 1.", g(1) + _g_encode(FIELD_MAX + 1)),
        ("one-bit-more", "A whole path and one bit.", encode_path((1, 4, 5, 3)) + "0"),
    ]
    for name, _, bits in bits_refused:
        if not _refuses(decode_path, bits):
            raise AssertionError(f"the reference READS the path bits {name}")
    msn = format_path(REGISTRAR)
    system_tree = []
    for text in ("1", "1-4-2", "1-4-2-1", "1-4-2-1-3", "1-4-5-3"):
        whole = address(REGISTRAR, text)
        assert under(REGISTRAR, whole) == node(text)
        system_tree.append({"path": text, "names": kind_of(text),
                            "bits_without_root": encode_path(node(text)[1:]),
                            "under": msn, "address": whole})
    system_tree_refused = [
        ("not-under-1", "A path of the system tree starts at its instance, which is 1.", "2-4-5-3"),
        ("under-another-branch", "A call names the instance or a node beneath 1-4.", "1-3-5"),
        ("the-branch-itself", "1-4 holds the sandboxes and names none.", "1-4"),
        ("past-a-version", "A path of the system tree ends at a version.", "1-4-5-3-1-1"),
    ]
    for name, _, text in system_tree_refused:
        if not _refuses(node, text):
            raise AssertionError(f"the reference READS the system tree path {name}")
    under_refused = [
        ("another-instance", "The address is not under this msn.",
         format_path((*REGISTRAR[:-1], 2)) + "-4-2-1"),
        ("another-branch", "What follows the msn is not beneath the sandboxes branch.",
         msn + "-2-1"),
        ("the-branch-itself", "The msn and the branch: no sandbox is named.", msn + "-4"),
        ("too-deep", "Past the msn and the branch: deeper than a version.", msn + "-4-2-1-3-1"),
    ]
    for name, _, text in under_refused:
        if not _refuses(under, REGISTRAR, text):
            raise AssertionError(f"the reference READS the address {name}")
    cites = []
    for holder, where, hash_text in ((REGISTRAR, LIBRARY, LIBRARY_HASH),
                                     (REGISTRAR, (*LIBRARY[:-1], 4), NEWER_HASH),
                                     ((), (*LIBRARY[:-1], 1), LOCAL_HASH)):
        cite = Cite(holder, where, check_of(hash_text))
        cites.append({"msn": format_path(holder) if holder else None, "node": format_path(where),
                      "hash": hash_text, "check": format_check(cite.check),
                      "bits": encode_cite(cite)})
    return {
        "schema": "micyte.mpi.vectors.paths.v0", "generated_by": GENERATED_BY,
        "paths": paths, "empty_path_bits": encode_path(()),
        "text_refused": [{"name": name, "text": text} for name, text in text_refused],
        "bits_refused": [{"name": n, "note": note, "bits": b} for n, note, b in bits_refused],
        "branch": format_path((*ROOT, BRANCH)),
        "node_kinds": {form: kind_of(example) for form, example in (
            ("1", "1"), ("1-4-s", "1-4-5"), ("1-4-s-r", "1-4-5-3"), ("1-4-s-r-v", "1-4-5-3-1"))},
        "system_tree": system_tree,
        "system_tree_refused": [{"name": n, "note": note, "path": t}
                                for n, note, t in system_tree_refused],
        "under_refused": [{"name": n, "note": note, "under": msn, "address": t}
                          for n, note, t in under_refused],
        "cites": cites,
    }


#: A house's wiring, to hold the hardware tree's vectors: one highway whose manager is
#: ``1-5-1``; three junctions on it; a camera and its recorder behind the first; a wall of
#: three screens behind the second that is addressed as one; a subnetwork of two behind the
#: third; and a second network beside it.
HARDWARE_TREE = (
    ("1-5-1", "the network's manager"),
    ("1-5-1-1", "a junction on the highway"),
    ("1-5-1-1-1", "a camera behind it"),
    ("1-5-1-1-2", "the camera's recorder"),
    ("1-5-1-2", "a second junction: a wall of screens, addressed as one"),
    ("1-5-1-2-1", "a screen"),
    ("1-5-1-2-2", "a screen"),
    ("1-5-1-2-3", "a screen"),
    ("1-5-1-3", "a third junction, fronting a network of its own"),
    ("1-5-1-3-1", "a junction of that network"),
    ("1-5-1-3-1-1", "a sensor behind it"),
    ("1-5-1-3-2", "another junction of it"),
    ("1-5-2", "a second network"),
    ("1-5-2-1", "its first device"),
)


def build_hardware() -> dict:
    nodes = []
    for text, what in HARDWARE_TREE:
        path = hardware.device(text)
        key = hardware.route_key(path)
        assert hardware.path_of_key(key) == path
        station = hardware.station_address(path)
        assert hardware.path_of_address(station) == ("station", path)
        assert hardware.path_of_address(hardware.group_address(path)) == ("group", path)
        nodes.append({
            "path": text, "what": what, "names": hardware.kind_of(path),
            "rank": hardware.rank(path), "answers_to": format_path(hardware.above(path)),
            "route_key": key, "station": station, "group": hardware.group_address(path)})
    decisions = []
    for own, _ in HARDWARE_TREE:
        row = {"own": own, "mine": [], "down": [], "pass": []}
        for destination in ("1", *(text for text, _ in HARDWARE_TREE)):
            row[hardware.decide_paths(own, destination)].append(destination)
        decisions.append(row)
    deep = "1-5-1-70000-70000-70000-2"
    long_keys = [{
        "path": deep, "route_key_bits": len(hardware.route_key(deep)),
        "note": "Its key does not fit a station address; a frame for it goes to the station "
                "of the nearest node above it whose key does.",
        "station_of": format_path(hardware.station_of(deep)),
        "station": hardware.station_address(hardware.station_of(deep))}]
    paths_refused = [
        ("not-under-1", "A path of the system tree starts at its instance, which is 1.", "2-5-1"),
        ("under-the-sandboxes", "1-4 holds sandboxes, not hardware.", "1-4-2-1"),
        ("the-branch-itself", "1-5 holds the hardware and names none.", "1-5"),
        ("the-instance", "The instance is not a device.", "1"),
    ]
    for name, _, text in paths_refused:
        if not _refuses(hardware.device, text):
            raise AssertionError(f"the reference READS the device path {name}")
    keys_refused = [
        ("cut-ordinal", "An ordinal cut off mid-code.", hardware.route_key("1-5-1") + "00"),
        ("not-bits", "A key is a string of bits.", "0010x"),
    ]
    for name, _, key in keys_refused:
        if not _refuses(hardware.path_of_key, key) and not _refuses(hardware.decide, key, key):
            raise AssertionError(f"the reference READS the route key {name}")
    addresses_refused = [
        ("another-first-octet", "An address of this convention begins 02 or 03.",
         "00:2c:00:00:00:00"),
        ("upper-case", "One spelling: lower-case hex.", "02:2C:00:00:00:00"),
        ("five-octets", "A station address is six octets.", "02:2c:00:00:00"),
        ("no-device", "All zeros after the first octet spell the instance, which is no device.",
         "02:00:00:00:00:00"),
        ("under-the-sandboxes", "A key that is whole and is not beneath 1-5.",
         hardware._address(hardware.STATION_OCTET, hardware.route_key("1-4-2"))),
        ("too-deep", "A key the address cannot hold is not written into one.", deep),
    ]
    for name, _, address_text in addresses_refused:
        function = hardware.station_address if name == "too-deep" else hardware.path_of_address
        if not _refuses(function, address_text):
            raise AssertionError(f"the reference READS the address {name}")
    return {
        "schema": "micyte.mpi.vectors.hardware.v0-draft", "generated_by": GENERATED_BY,
        "status": "draft: docs/standards/mpi/hardware-tree.md",
        "branch": format_path((*ROOT, hardware.DEVICES)),
        "node_kinds": {"1-5-n": hardware.kind_of("1-5-1"), "1-5-n-a": hardware.kind_of("1-5-1-1"),
                       "1-5-n-a-b": hardware.kind_of("1-5-1-1-1")},
        "instance_route_key": hardware.route_key("1"),
        "nodes": nodes,
        "decisions": decisions,
        "station_key_bits": hardware.STATION_KEY_BITS,
        "long_keys": long_keys,
        "paths_refused": [{"name": n, "note": note, "path": t} for n, note, t in paths_refused],
        "keys_refused": [{"name": n, "note": note, "key": k} for n, note, k in keys_refused],
        "addresses_refused": [{"name": n, "note": note, "address" if n != "too-deep" else "path": a}
                              for n, note, a in addresses_refused],
    }


def build() -> dict[str, dict]:
    """Every vector file, by name, as this build makes it."""
    return {"paths.json": build_paths(), "frames.json": build_frames(),
            "calls.json": build_calls(), "hardware.json": build_hardware()}


def text_of(body: dict) -> str:
    """The one spelling a vector file is committed in."""
    return json.dumps(body, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    stale = 0
    for name, body in build().items():
        path = args.out_dir / name
        text = text_of(body)
        if args.write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path}")
        elif (path.read_text(encoding="utf-8") if path.exists() else "") != text:
            print(f"STALE: {path} differs from what this build makes; run --write")
            stale += 1
        else:
            print(f"current: {path}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
