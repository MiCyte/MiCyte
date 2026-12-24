"""MPI, the Mycelium Peripheral Interface: one call, made by whoever is calling.

``docs/standards/mpi/`` is the specification. This package is its Python reference, and it
is pure: it turns a call into a frame and back, and holds no store and no policy. Nothing
here decides whether a call is allowed, and nothing here performs one.

``paths``
    A SAMRAS path in text and in bits; the system tree's address forms; a library cite.
``hardware``
    A draft: a device's place beneath the instance's devices branch, its route key, what a
    junction does with a frame, and the Ethernet address made from an id.
``call``
    The call and the answer as objects, what makes one valid, and the JSON spelling.
``frame``
    The bit spelling, and the packed bytes a transport carries.
``vectors``
    The test vectors, generated from the three above (``--write``, ``--check``).
``rows``
    A stored row and a datum of a call: the same datum, and how each is read as the other.
``apply``
    What a call does to a document's datums, and what it answers: the verbs and the cursor.

``python -m micyte.core.mpi demo`` prints the worked example of the specification: what a
thermometer says in its whole life, frame by frame.
"""

from .call import (
    ANSWER_SCHEMA,
    CALL_SCHEMA,
    DONE,
    FULL_OR_OCCUPIED,
    LATER,
    MALFORMED,
    NO_SUCH_DATUM,
    REFUSED,
    STATUS_NAMES,
    UNKNOWN_BASE,
    UNKNOWN_NODE,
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
    check_answer,
    check_call,
)
from .frame import (
    PARTS_MAX,
    VERSION,
    Head,
    decode,
    decode_answer,
    decode_call,
    encode_answer,
    encode_call,
    pack,
    read_head,
    unpack,
)
from .paths import (
    BRANCH,
    FIELD_MAX,
    NODE_KINDS,
    ROOT,
    Cite,
    MpiFormatError,
    address,
    check_of,
    decode_path,
    encode_path,
    format_path,
    kind_of,
    node,
    parse_path,
    sandbox_of,
    source_of,
    under,
)

__all__ = [
    "ANSWER_SCHEMA",
    "BRANCH",
    "CALL_SCHEMA",
    "DONE",
    "FIELD_MAX",
    "FULL_OR_OCCUPIED",
    "LATER",
    "MALFORMED",
    "NODE_KINDS",
    "NO_SUCH_DATUM",
    "PARTS_MAX",
    "REFUSED",
    "ROOT",
    "STATUS_NAMES",
    "UNKNOWN_BASE",
    "UNKNOWN_NODE",
    "VERBS",
    "VERSION",
    "Answer",
    "Call",
    "Cite",
    "Datum",
    "Head",
    "MpiFormatError",
    "Profile",
    "Target",
    "TupleEdit",
    "address",
    "answer_from_json",
    "answer_to_json",
    "call_from_json",
    "call_to_json",
    "check_answer",
    "check_call",
    "check_of",
    "decode",
    "decode_answer",
    "decode_call",
    "decode_path",
    "encode_answer",
    "encode_call",
    "encode_path",
    "format_path",
    "kind_of",
    "node",
    "pack",
    "parse_path",
    "read_head",
    "sandbox_of",
    "source_of",
    "under",
    "unpack",
]
