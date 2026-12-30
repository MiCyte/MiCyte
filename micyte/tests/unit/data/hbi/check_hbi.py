#!/usr/bin/env python3
"""Hold the HBI reference to its vectors: ``python3 check_hbi.py``.

What the constructions answer for the inputs their own documents give; every unit and its
octets; a frame cut into parts and put back together; a path as octets; the address of a
station with no place; every hello, assign, beat, join, welcome, confirm, fetch and
piece; a unit signed and a unit sealed, each also worked from its parts, and every way
one must be refused; a session's two keys; the line to a carried board; who a unit is
from and whether a station takes it; and a conversation between a principal node and
three boards, played frame by frame.

A second implementation is held to the same file: read ``vectors/hbi.json`` and compare.
Needs the ``cryptography`` package, as the reference does.

Exits 0 when everything agrees and 1 with the first disagreements when anything does not.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "reference"))

import conversation  # noqa: E402  (the path above is how they are found)
import hardware  # noqa: E402
import hbi  # noqa: E402

V = json.loads((HERE / "vectors" / "hbi.json").read_text(encoding="utf-8"))
KIND = {name: code for code, name in hbi.KINDS.items()}
STATION_KIND = {name: code for code, name in hbi.STATION_KINDS.items()}
STATE = {name: code for code, name in hbi.STATES.items()}
PIECE_STATE = {name: code for code, name in hbi.PIECE_STATES.items()}

wrong: list[str] = []
checked = 0


def short(value: object) -> str:
    text = repr(value)
    return text if len(text) <= 90 else text[:90] + "…"


def same(what: str, got: object, want: object) -> None:
    global checked
    checked += 1
    if got != want:
        wrong.append(f"{what}: got {short(got)}, the vectors say {short(want)}")


def answer(what: str, want: object, call, *args: object, **kwargs: object) -> None:
    """``same``, for a call that must answer: a refusal is a disagreement, not a crash."""
    try:
        got = call(*args, **kwargs)
    except hbi.MpiFormatError as refusal:
        got = f"refused ({refusal})"
    same(what, got, want)


def refused(what: str, call, *args: object, **kwargs: object) -> None:
    global checked
    checked += 1
    try:
        got = call(*args, **kwargs)
    except hbi.MpiFormatError:
        return
    wrong.append(f"{what}: answered {short(got)}, and the vectors say it is refused")


def fill(count: int) -> bytes:
    return bytes(i % 251 for i in range(count))


def h(text: str) -> bytes:
    return bytes.fromhex(text)


def path(text: str | None):
    return hardware.parse_path(text) if text else None


def address(text: str) -> bytes:
    return h(text.replace(":", ""))


# constants
same("ethertype", f"{hbi.ETHERTYPE:04x}", V["ethertype"])
same("version", hbi.VERSION, V["version"])
same("kinds", KIND, V["kinds"])
same("always signed", [hbi.KINDS[k] for k in hbi.ALWAYS_SIGNED], V["always_signed"])
same("to a group", [hbi.KINDS[k] for k in hbi.TO_A_GROUP], V["to_a_group"])
same("in parts", [hbi.KINDS[k] for k in hbi.IN_PARTS], V["in_parts"])
same("station kinds", STATION_KIND, V["station_kinds"])
same("states", STATE, V["states"])
same("piece states", PIECE_STATE, V["piece_states"])
same("unit payload max", hbi.UNIT_PAYLOAD_MAX, V["unit_payload_max"])
same("sealed max", hbi.SEALED_MAX, V["sealed_max"])
same("group max", hbi.GROUP_MAX, V["group_max"])
same("piece data max", hbi.PIECE_DATA_MAX, V["piece_data_max"])
same("parts max", hbi.PARTS_MAX, V["parts_max"])
same("label", hbi.LABEL.hex(), V["label"])
same("session label", hbi.SESSION_LABEL.hex(), V["session_label"])
same("line version", hbi.LINE_VERSION, V["line_version"])
same("line kinds", {"unit": hbi.LINE_UNIT, "greeting": hbi.LINE_GREETING}, V["line_kinds"])
same("seconds", {"hello_every": hbi.HELLO_EVERY, "beat_every": hbi.BEAT_EVERY,
                 "again_after": hbi.AGAIN_AFTER, "join_again_after": hbi.JOIN_AGAIN_AFTER,
                 "silent_after": hbi.SILENT_AFTER}, V["seconds"])

# the constructions, against their own documents
K = V["known_answers"]
for case in K["sha256"]:
    same(f"SHA-256 ({case['from']})", hashlib.sha256(h(case["of"])).hexdigest(), case["is"])
for case in K["ed25519"]:
    seed, message = h(case["seed"]), h(case["message"])
    same(f"Ed25519 public key ({case['from']})", hbi.public_key(seed).hex(), case["public"])
    same(f"Ed25519 signature ({case['from']})", hbi.signature(seed, message).hex(), case["signature"])
    same(f"Ed25519 verified ({case['from']})",
         hbi.signed_by(h(case["public"]), message, h(case["signature"])), True)
    same(f"Ed25519 another message ({case['from']})",
         hbi.signed_by(h(case["public"]), message + b"\x00", h(case["signature"])), False)
for case in K["x25519"]:
    same(f"X25519 public key ({case['from']})", hbi.exchange_public(h(case["secret"])).hex(),
         case["public"])
    answer(f"X25519 ({case['from']})", case["shared"],
           lambda c=case: hbi.exchange(h(c["secret"]), h(c["other_public"])).hex())
for case in K["chacha20_poly1305"]:
    key, nonce, said = h(case["key"]), h(case["nonce"]), h(case["said"])
    same(f"ChaCha20-Poly1305 sealed ({case['from']})",
         hbi.aead_seal(key, nonce, h(case["plain"]), said).hex(), case["sealed"])
    same(f"ChaCha20-Poly1305 opened ({case['from']})",
         hbi.aead_open(key, nonce, h(case["sealed"]), said), h(case["plain"]))
    same(f"ChaCha20-Poly1305 with other words beside it ({case['from']})",
         hbi.aead_open(key, nonce, h(case["sealed"]), said + b"\x00"), None)
for case in K["hkdf_sha256"]:
    same(f"HKDF ({case['from']})",
         hbi.hkdf(h(case["salt"]), h(case["secret"]), h(case["info"]), case["octets"]).hex(), case["is"])
for case in K["crc16"]:
    same(f"CRC-16 ({case['from']})", f"{hbi.crc16(h(case['of'])):04x}", case["is"])
RUNS = {
    "254 octets, none zero": bytes(range(1, 255)),
    "255 octets, none zero": bytes(range(1, 256)),
    "a zero, then 254 octets, none zero": b"\x00" + bytes(range(1, 255)),
    "254 octets, none zero, then a zero": bytes(range(2, 256)) + b"\x00",
    "253 octets, none zero, then a zero and a one": bytes(range(3, 256)) + b"\x00\x01",
}
for case in K["cobs"]:
    if "of" in case:
        same(f"COBS of {case['of']!r}", hbi.cobs(h(case["of"])).hex(), case["is"])
        answer(f"COBS {case['is']!r} read", h(case["of"]), hbi.uncobs, h(case["is"]))
        continue
    raw = RUNS[case["of_is"]]
    stuffed = hbi.cobs(raw)
    same(f"COBS input: {case['of_is']}", [len(raw), hashlib.sha256(raw).hexdigest()],
         [case["of_octets"], case["of_sha256"]])
    same(f"COBS of {case['of_is']}",
         [len(stuffed), stuffed[:2].hex(), stuffed[-3:].hex(), hashlib.sha256(stuffed).hexdigest()],
         [case["is_octets"], case["is_begins"], case["is_ends"], case["is_sha256"]])
    answer(f"COBS of {case['of_is']} read", raw, hbi.uncobs, stuffed)

# the published keys and values
RULE = "micyte hbi test: "
SEED = {}
for name, case in V["keys"].items():
    SEED[name] = h(case["seed"])
    same(f"key {name!r} by its rule", hashlib.sha256((RULE + "key " + name).encode()).hexdigest(),
         case["seed"])
    same(f"key {name!r} public", hbi.public_key(SEED[name]).hex(), case["public"])
    same(f"key {name!r} fingerprint", hbi.fingerprint(h(case["public"])), case["fingerprint"])
VALUE = {}
for name, case in V["values"].items():
    VALUE[name] = h(case["octets"])
    same(f"value {name!r} by its rule",
         hashlib.sha256((RULE + name).encode()).digest()[:len(VALUE[name])].hex(), case["octets"])
    if "exchange_public" in case:
        same(f"value {name!r} public half", hbi.exchange_public(VALUE[name]).hex(),
             case["exchange_public"])

# units, both ways
for case in V["units"]:
    unit = hbi.Unit(KIND[case["kind"]], case["call"], case["part"], case["parts"], h(case["payload"]))
    same(f"unit {case['name']!r} packed", hbi.pack_unit(unit).hex(), case["octets"])
    answer(f"unit {case['name']!r} read", unit, hbi.unpack_unit, h(case["octets"]))
for case in V["refused_units"]:
    refused(f"unit {case['name']!r}", hbi.unpack_unit, h(case["octets"]))

# a frame in parts
for case in V["frames"]:
    frame = fill(case["frame_octets"])
    same(f"frame {case['name']!r} sha256", hashlib.sha256(frame).hexdigest(), case["frame_sha256"])
    units = hbi.cut(KIND[case["kind"]], case["call"], frame)
    same(f"frame {case['name']!r} parts", len(units), case["parts"])
    same(f"frame {case['name']!r} last part", len(units[-1].payload), case["last_payload_octets"])
    for which, unit in (("first", units[0]), ("last", units[-1])):
        same(f"frame {case['name']!r} {which} part",
             [unit.call, unit.part, unit.parts, len(unit.payload)], case[f"{which}_part"])
    same(f"frame {case['name']!r} joined", hbi.join(units), frame)
three = hbi.cut(hbi.ANSWER, 6, fill(4000))
other = hbi.cut(hbi.ANSWER, 9, fill(4000))
RUN = {
    "a part is missing": three[:2],
    "out of order": [three[1], three[0], three[2]],
    "a part of another call": [three[0], other[1], three[2]],
    "a middle part that is not full": [
        three[0], hbi.Unit(hbi.ANSWER, 6, 1, 3, three[1].payload[:-1]), three[2]],
}
for case in V["refused_runs"]:
    units = RUN[case["name"]]
    same(f"run {case['name']!r} as given",
         [[u.call, u.part, u.parts, len(u.payload)] for u in units], case["given"])
    refused(f"run {case['name']!r}", hbi.join, units)
for case in V["refused_cuts"]:
    refused(f"cut {case['name']!r}", hbi.cut, hbi.CALL, 1, fill(case["frame_octets"]))

# a path as octets
for case in V["paths"]:
    same(f"path {case['path']} packed", hbi.pack_path(case["path"]).hex(), case["packed"])
    same(f"path {case['packed']} read", hbi.unpack_path(h(case["packed"])),
         hardware.parse_path(case["path"]))
for case in V["refused_paths"]:
    refused(f"packed path {case['packed']!r}", hbi.unpack_path, h(case["packed"]))

# a station with no place
for case in V["unplaced"]:
    same(f"unplaced {case['serial']}", hbi.unplaced_address(h(case["serial"])), case["address"])

# hello, assign, beat
for case in V["hellos"]:
    hello = hbi.Hello(h(case["serial"]), STATION_KIND[case["station_kind"]], tuple(case["firmware"]),
                      case["behind"], h(case["fresh"]), h(case["key"]))
    same(f"hello {case['name']!r} packed", hbi.pack_hello(hello).hex(), case["body"])
    answer(f"hello {case['name']!r} read", hello, hbi.unpack_hello, h(case["body"]))
    same(f"hello {case['name']!r} from", hbi.unplaced_address(hello.serial), case["sent_from"])
    same(f"hello {case['name']!r} to", hbi.BROADCAST, case["sent_to"])
for case in V["refused_hellos"]:
    refused(f"hello {case['why']!r}", hbi.unpack_hello, h(case["body"]))
for case in V["assigns"]:
    assign = hbi.Assign(h(case["serial"]), h(case["fresh"]), path(case["node"]), path(case["home"]),
                        h(case["key"]))
    same(f"assign {case['name']!r} packed", hbi.pack_assign(assign).hex(), case["body"])
    answer(f"assign {case['name']!r} read", assign, hbi.unpack_assign, h(case["body"]))
    same(f"assign {case['name']!r} to", hbi.unplaced_address(assign.serial), case["sent_to"])
    same(f"assign {case['name']!r} then", hardware.station_address(assign.node),
         case["address_from_then_on"])
for case in V["refused_assigns"]:
    refused(f"assign {case['name']!r}", hbi.unpack_assign, h(case["body"]))
for case in V["beats"]:
    beat = hbi.Beat(case["counter"], STATE[case["state"]], case["held"])
    same(f"beat {case['counter']} packed", hbi.pack_beat(beat).hex(), case["payload"])
    answer(f"beat {case['counter']} read", beat, hbi.unpack_beat, h(case["payload"]))
for case in V["refused_beats"]:
    refused(f"beat {case['why']!r}", hbi.unpack_beat, h(case["payload"]))

# join, welcome, confirm
for case in V["joins"]:
    said = hbi.Join(h(case["fresh"]), h(case["exchange"]))
    same("join packed", hbi.pack_join(said).hex(), case["body"])
    answer("join read", said, hbi.unpack_join, h(case["body"]))
for case in V["refused_joins"]:
    refused(f"join {case['why']!r}", hbi.unpack_join, h(case["body"]))
for case in V["welcomes"]:
    said = hbi.Welcome(h(case["echo"]), h(case["exchange"]), case["floor"])
    same(f"welcome with floor {case['floor']} packed", hbi.pack_welcome(said).hex(), case["body"])
    answer(f"welcome with floor {case['floor']} read", said, hbi.unpack_welcome, h(case["body"]))
for case in V["refused_welcomes"]:
    refused(f"welcome {case['why']!r}", hbi.unpack_welcome, h(case["body"]))
for case in V["confirms"]:
    said = hbi.Confirm(h(case["fresh"]), h(case["station_exchange"]), h(case["principal_exchange"]))
    same("confirm packed", hbi.pack_confirm(said).hex(), case["body"])
    answer("confirm read", said, hbi.unpack_confirm, h(case["body"]))
for case in V["refused_confirms"]:
    refused(f"confirm {case['why']!r}", hbi.unpack_confirm, h(case["body"]))

# the principal node's count
for case in V["group_counts"]:
    answer(f"count of start {case['start']}, sent {case['sent']}", case["count"],
           hbi.group_count, case["start"], case["sent"])
    same(f"count {case['count']} as octets", case["count"].to_bytes(8, "big").hex(), case["octets"])
    same(f"count {case['count']} in front of a unit for a group",
         hbi.unpack_group(hbi.pack_group(case["count"], b"\x01")), (case["count"], b"\x01"))
for case in V["refused_group_counts"]:
    refused(f"count {case['why']!r}", hbi.group_count, case["start"], case["sent"])

# a file in pieces
for case in V["fetches"]:
    said = hbi.Fetch(h(case["digest"]), case["offset"], case["want"])
    same(f"fetch from {case['offset']} packed", hbi.pack_fetch(said).hex(), case["payload"])
    answer(f"fetch from {case['offset']} read", said, hbi.unpack_fetch, h(case["payload"]))
for case in V["refused_fetches"]:
    refused(f"fetch {case['why']!r}", hbi.unpack_fetch, h(case["payload"]))
for case in V["pieces_of"]:
    file = fill(case["file_octets"])
    same("the file's digest", hashlib.sha256(file).hexdigest(), case["file_sha256"])
    what = f"piece from {case['offset']} of {case['want']}"
    try:
        piece = hbi.piece_of(file, hbi.Fetch(h(case["file_sha256"]), case["offset"], case["want"]))
    except hbi.MpiFormatError as refusal:
        same(what, f"refused ({refusal})", "a piece")
        continue
    payload = hbi.pack_piece(piece)
    same(what, [hbi.PIECE_STATES[piece.state], piece.offset, piece.total, len(piece.data),
                hashlib.sha256(piece.data).hexdigest()],
         [case["state"], case["offset"], case["total"], case["data_octets"], case["data_sha256"]])
    same(f"{what} packed", [payload[:17].hex(), len(payload), hashlib.sha256(payload).hexdigest()],
         [case["payload_begins"], case["payload_octets"], case["payload_sha256"]])
    answer(f"{what} read", piece, hbi.unpack_piece, payload)
refused("a piece of another file", hbi.piece_of, fill(10),
        hbi.Fetch(hashlib.sha256(fill(11)).digest(), 0, 1))
for case in V["pieces"]:
    said = hbi.Piece(PIECE_STATE[case["state"]], case["offset"], case["total"], h(case["data"]))
    same(f"piece {case['state']!r} packed", hbi.pack_piece(said).hex(), case["payload"])
    answer(f"piece {case['state']!r} read", said, hbi.unpack_piece, h(case["payload"]))
for case in V["refused_pieces"]:
    refused(f"piece {case['why']!r}", hbi.unpack_piece, h(case["payload"]))

# a unit signed: by the function, and worked from its parts
for case in V["signed"]:
    name, seed, public = case["name"], SEED[case["key"]], h(V["keys"][case["key"]]["public"])
    if "body" in case:
        body = h(case["body"])
    else:
        body = h("0000000700000003") + fill(case["body_octets"] - 8)
        same(f"signed {name!r} body", hashlib.sha256(body).hexdigest(), case["body_sha256"])
    unit = hbi.Unit(KIND[case["kind"]], case["call"], 0, 1, body)
    try:
        sent = hbi.sign(seed, case["destination"], case["source"], unit)
    except hbi.MpiFormatError as refusal:
        same(f"signed {name!r}", f"refused ({refusal})", "a signed unit")
        continue
    octets = hbi.pack_unit(sent)
    head = octets[:8]
    same(f"signed {name!r} header", head.hex(), case["header"])
    same(f"signed {name!r} signature", sent.payload[-64:].hex(), case["signature"])
    message = h(V["label"]) + address(case["destination"]) + address(case["source"]) + head + body
    if "signed" in case:
        same(f"signed {name!r} what is signed", message.hex(), case["signed"])
        same(f"signed {name!r} octets", octets.hex(), case["octets"])
    else:
        same(f"signed {name!r} what is signed", hashlib.sha256(message).hexdigest(),
             case["signed_sha256"])
        same(f"signed {name!r} octets", [len(octets), hashlib.sha256(octets).hexdigest()],
             [case["octets_count"], case["octets_sha256"]])
    same(f"signed {name!r} by its parts", hbi.signed_by(public, message, h(case["signature"])), True)
    answer(f"signed {name!r} verified", unit, hbi.verify, public, case["destination"],
           case["source"], hbi.unpack_unit(octets))
for case in V["refused_signed"]:
    refused(f"signed, {case['name']}",
            lambda c=case: hbi.verify(h(c["key"]), c["destination"], c["source"],
                                      hbi.unpack_unit(h(c["octets"]))))

# a session's two keys: by the function, and worked from their parts
SESSION = {}
for case in V["sessions"]:
    name = case["name"]
    answer(f"session {name!r} shared, the station's side", case["shared"],
           lambda c=case: hbi.exchange(h(c["station_secret"]), h(c["principal_exchange"])).hex())
    answer(f"session {name!r} shared, the principal node's side", case["shared"],
           lambda c=case: hbi.exchange(h(c["principal_secret"]), h(c["station_exchange"])).hex())
    same(f"session {name!r} exchange keys",
         [hbi.exchange_public(h(case["station_secret"])).hex(),
          hbi.exchange_public(h(case["principal_secret"])).hex()],
         [case["station_exchange"], case["principal_exchange"]])
    info = h(V["session_label"]) + address(case["station"]) + address(case["principal"]) \
        + h(case["station_key"]) + h(case["principal_key"]) + h(case["station_exchange"]) \
        + h(case["principal_exchange"])
    same(f"session {name!r} info", info.hex(), case["info"])
    same(f"session {name!r} salt", case["salt"], case["fresh"])
    both = hbi.hkdf(h(case["salt"]), h(case["shared"]), info, 64)
    same(f"session {name!r} by its parts", [both[:32].hex(), both[32:].hex()],
         [case["up"], case["down"]])
    answer(f"session {name!r}", (h(case["up"]), h(case["down"])), hbi.session_keys, h(case["shared"]),
           fresh=h(case["fresh"]), station=case["station"], principal=case["principal"],
           station_key=h(case["station_key"]), principal_key=h(case["principal_key"]),
           station_exchange=h(case["station_exchange"]),
           principal_exchange=h(case["principal_exchange"]))
    SESSION[name] = {"up": h(case["up"]), "down": h(case["down"])}
for case in V["refused_exchanges"]:
    refused(f"exchange with {case['why'].split(':')[0]}", hbi.exchange, h(case["secret"]),
            h(case["exchange"]))

# a unit sealed: by the function, and worked from its parts
for case in V["sealed"]:
    name, key = case["name"], h(case["key"])
    same(f"sealed {name!r} key", key, SESSION[case["session"]][case["key_is"]])
    payload = h(case["payload"]) if "payload" in case else fill(case["payload_octets"])
    unit = hbi.Unit(KIND[case["kind"]], case["call"], case["part"], case["parts"], payload)
    try:
        sent = hbi.seal(key, case["count"], case["destination"], case["source"], unit)
    except hbi.MpiFormatError as refusal:
        same(f"sealed {name!r}", f"refused ({refusal})", "a sealed unit")
        continue
    octets = hbi.pack_unit(sent)
    nonce = bytes(4) + case["count"].to_bytes(8, "big")
    said = address(case["destination"]) + address(case["source"]) + octets[:8]
    same(f"sealed {name!r} nonce", nonce.hex(), case["nonce"])
    same(f"sealed {name!r} what is said beside it", said.hex(), case["said"])
    if "octets" in case:
        same(f"sealed {name!r} octets", octets.hex(), case["octets"])
    else:
        same(f"sealed {name!r} octets",
             [len(octets), octets[:16].hex(), octets[-16:].hex(), hashlib.sha256(octets).hexdigest()],
             [case["octets_count"], case["octets_begin"], case["octets_end"], case["octets_sha256"]])
    same(f"sealed {name!r} count in front", sent.payload[:8].hex(), case["count"].to_bytes(8, "big").hex())
    same(f"sealed {name!r} by its parts", hbi.aead_open(key, nonce, sent.payload[8:], said), payload)
    answer(f"sealed {name!r} opened", (unit, case["count"]), hbi.open_sealed, key,
           case["destination"], case["source"], hbi.unpack_unit(octets), above=case["count"] - 1)
    refused(f"sealed {name!r} taken twice", hbi.open_sealed, key, case["destination"],
            case["source"], hbi.unpack_unit(octets), above=case["count"])
for case in V["refused_sealed"]:
    refused(f"sealed, {case['name']}",
            lambda c=case: hbi.open_sealed(h(c["key"]), c["destination"], c["source"],
                                           hbi.unpack_unit(h(c["octets"])), above=c["above"]))

# signed or sealed, and who sends what
for case in V["forms"]:
    answer(f"a {case['kind']} to {case['to']}", case["form"], hbi.form, KIND[case["kind"]],
           case["destination"])
same("every form is in the vectors", len(V["forms"]),
     sum(1 for kind in hbi.KINDS for to in (V["forms"][0]["destination"], V["forms"][1]["destination"])
         if not (kind not in hbi.ALWAYS_SIGNED and kind not in hbi.TO_A_GROUP
                 and to == V["forms"][1]["destination"])))
for case in V["refused_forms"]:
    refused(f"a {case['kind']} to {case['destination']}", hbi.form, KIND[case["kind"]],
            case["destination"])
for case in V["who_sends"]:
    for who in ("station", "principal"):
        answer(f"a {who} sends a {case['kind']}", case[who], hbi.sends, who, KIND[case["kind"]])

# the line to a carried board
for case in V["line"]["units"]:
    unit = hbi.unpack_unit(h(case["unit"]))
    same(f"line {case['name']!r}", hbi.line_unit(case["destination"], case["source"], unit).hex(),
         case["line"])
    answer(f"line {case['name']!r} read", ("unit", (case["destination"], case["source"], unit)),
           hbi.read_line, h(case["line"]))
    same(f"line {case['name']!r} holds one zero, its last", h(case["line"]).count(0), 1)
for case in V["line"]["greetings"]:
    same(f"greeting {case['name']!r}", hbi.line_greeting(case["station"]).hex(), case["line"])
    answer(f"greeting {case['name']!r} read", ("greeting", case["station"]), hbi.read_line,
           h(case["line"]))
for case in V["line"]["refused"]:
    refused(f"line, {case['name']}", hbi.read_line, h(case["line"]))

# who a unit is from, and who takes it
for case in V["senders"]:
    answer(f"sender {case['source']}", (case["is"], path(case["node"])), hbi.sender, case["source"])
for case in V["refused_senders"]:
    refused(f"sender {case['source']}", hbi.sender, case["source"])
for case in V["takes"]:
    serial = h(case["serial"]) if case["serial"] else None
    carrying = f" carrying {case['carries']}" if case["carries"] else ""
    answer(f"{case['own'] or 'a station with no place'}{carrying} takes {case['destination']}",
           case["takes"], hbi.takes, case["own"], case["destination"], serial=serial,
           carries=case["carries"])
for case in V["refused_takes"]:
    refused(f"{case['own']} carrying {case['carries']}", hbi.takes, case["own"],
            case["destination"], carries=case["carries"])

# the first build, held to the hardware tree's own reference
for row in V["first_build"]:
    same(f"{row['node']} key", hardware.route_key(row["node"]), row["route_key"])
    same(f"{row['node']} station", hardware.station_address(row["node"]), row["station"])
    same(f"{row['node']} group", hardware.group_address(row["node"]), row["group"])

# the conversation: every frame either side sends, and what the other makes of it
TALK = V["conversation"]
try:
    played = conversation.play(TALK["parties"], TALK["steps"], SEED, VALUE)
except (hbi.MpiFormatError, ValueError, KeyError) as stopped:
    played = []
    same("the conversation", f"stopped ({stopped!r})", "played to its end")
same("the conversation's length", len(played), len(TALK["steps"]))
for step, got in zip(TALK["steps"], played, strict=False):     # a short play is counted above
    what = f"step {step['n']} ({step['op']})"
    if step["op"] == "take":
        same(f"{what} by {step['by']}", got, {"refused": True} if step.get("refused")
             else {"is": step.get("is")})
    elif step.get("refused") or got.get("refused"):
        same(f"{what} is refused", got.get("refused", False), step.get("refused", False))
    elif "frame" in got:
        same(what, got["frame"], step.get("frame"))
    elif step["op"] == "waiting":
        same(what, got.get("waiting"), step.get("waiting"))
    else:
        same(f"{what} sends nothing", "frame" in step and step["op"] != "wire", False)

if wrong:
    print(f"{len(wrong)} of {checked} checks disagree with vectors/hbi.json:")
    for line in wrong[:20]:
        print("  " + line)
    sys.exit(1)
print(f"the reference agrees with vectors/hbi.json on all {checked} checks")
