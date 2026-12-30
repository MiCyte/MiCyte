"""The conversation in ``vectors/hbi.json``, played against the reference.

A bus from nothing: two boards say hello, are placed, make their sessions, call, are
called, fetch a file, hear the principal node start again and join again, and refuse
what a stranger on the wire sends them. Every frame is in the vectors, octet for octet.

One function, ``play``. ``check_hbi.py`` uses it to hold the reference to the file, and
``make_vectors.py`` uses it to write the file. A second implementation plays the same
steps with its own two sides and compares every frame and every answer.

A step is one of:

=================  =====================================================================
``hello``          a board with no place says hello
``assign``         a person places a waiting board, chosen by its serial and the
                   fingerprint of its key, and the principal node tells the board
``join``           a placed board asks for a session
``welcome``        the principal node answers the join that step ``answers`` took
``confirm``        the board says which welcome it took
``send``           one side sends a unit in a session (``to`` names the node, from the
                   principal)
``group``          the principal node sends a unit to a group
``signed``         a unit signed with the named key and put on the wire from the source
                   it names: by a stranger with a key of their own, or with a true key
                   used as nothing honest uses it
``wire``           a frame somebody put on the wire, given whole
``take``           a side is handed the frame of step ``frame``; it says what it is
                   (``is``), or drops it (``refused``)
``restart``        the principal node starts again: its sessions are gone, its count
                   begins a new start
``silent``         the principal node gives a station up after thirty seconds of nothing
``forget_place``   a person at a board makes it forget its place (``behind`` says the
                   station it is wired behind now)
``reset``          a person at a board makes it forget its principal node as well
``retire``         a person retires the place of the board with that serial
``waiting``        the boards the principal node shows as waiting, each by its serial
                   and its fingerprint, the one heard from last, last
``gone``           a waiting board has said no hello for thirty seconds
=================  =====================================================================

Any step may be marked ``refused``: the side will not do it, and nothing changes. A
``take`` that is refused is a frame dropped. A ``send``, a ``group``, a ``hello``, a
``join``, a ``confirm``, an ``assign`` or a ``restart`` that is refused is one the side
does not make.
"""

from __future__ import annotations

import hardware
import hbi

KIND = {name: code for code, name in hbi.KINDS.items()}
STATION_KIND = {name: code for code, name in hbi.STATION_KINDS.items()}


def _frame(frame: hbi.Frame) -> dict:
    destination, source, octets = frame
    return {"destination": destination, "source": source, "octets": octets.hex()}


def _unit(said: dict) -> hbi.Unit:
    return hbi.Unit(KIND[said["kind"]], said.get("call", 0), said.get("part", 0),
                    said.get("parts", 1), bytes.fromhex(said["payload"]))


def _said(result: tuple[str, object]) -> list:
    """What a side said a frame was, as the vectors write it."""
    what, value = result
    if what == "waiting":
        return ["waiting", value.serial.hex(), hbi.fingerprint(value.key)]
    if what == "placed":
        return ["placed", hardware.format_path(value)]
    if what == "joined":
        return ["joined"]
    if what == "confirmed":
        return ["confirmed", hardware.format_path(value)]
    if what == "join":
        node, asked = value
        return ["join", hardware.format_path(node), asked.fresh.hex()]
    if isinstance(value, hbi.Unit):                      # a station opened a sealed unit
        return [what, value.call, value.part, value.parts, value.payload.hex()]
    first, second = value
    if isinstance(first, hbi.Beat):                      # a station took the group's beat
        return ["beat to the group", first.counter, hbi.STATES[first.state], first.held,
                "the principal node has started again" if second else "the same start"]
    if isinstance(second, bool):                         # a station took a call to a group
        return ["call to the group", first.call, first.payload.hex(),
                "the principal node has started again" if second else "the same start"]
    # the principal node opened a sealed unit
    return [what, hardware.format_path(first), second.call, second.part, second.parts,
            second.payload.hex()]


def _chosen(principal: hbi.Principal, step: dict) -> tuple[bytes, bytes]:
    """The waiting board a step names by its serial and its fingerprint."""
    serial = bytes.fromhex(step["serial"])
    chosen = [key for (theirs, key) in principal.waiting
              if theirs == serial and hbi.fingerprint(key) == step["fingerprint"]]
    if len(chosen) != 1:
        raise ValueError(f"step {step['n']}: no waiting board has that serial and fingerprint")
    return serial, chosen[0]


def play(parties: dict, steps: list[dict], keys: dict[str, bytes],
         values: dict[str, bytes], reasons: dict[int, str] | None = None) -> list[dict]:
    """Play ``steps`` and return what each produced: ``{"frame": …}`` for a step that
    sends, ``{"is": […]}`` for a ``take``, ``{"waiting": […]}`` for a ``waiting``, ``{}``
    otherwise, and ``{"refused": True}`` for any step a side will not do: a frame it
    drops, a unit it does not send, a board it does not place. A refused step changes
    nothing. ``reasons``, when given, is filled with the reference's own words for each
    refusal, by step number: for a person reading, and compared by nothing."""
    said = parties["principal"]
    principal = hbi.Principal(said["node"], keys[said["key"]], start=said["start"],
                              most_waiting=said["most_waiting"])
    boards: dict[str, hbi.Station] = {}
    for name, board in parties["boards"].items():
        boards[name] = hbi.Station(
            bytes.fromhex(board["serial"]), keys[board["key"]], STATION_KIND[board["station_kind"]],
            tuple(board["firmware"]), fresh=values[board["fresh"]], behind=board["behind"])
    frames: dict[int, hbi.Frame] = {}
    taken: dict[int, tuple[str, object]] = {}
    out: list[dict] = []
    for step in steps:
        n, op = step["n"], step["op"]
        frame: hbi.Frame | None = None
        record: dict = {}
        try:
            if op == "hello":
                frame = boards[step["board"]].hello()
            elif op == "assign":
                frame = principal.assign(*_chosen(principal, step), step["node"], step["home"])
            elif op == "join":
                frame = boards[step["board"]].join(fresh=values[step["fresh"]],
                                                   secret=values[step["secret"]])
            elif op == "welcome":
                node, asked = taken[step["answers"]][1]
                frame = principal.welcome(node, asked, secret=values[step["secret"]])
            elif op == "confirm":
                frame = boards[step["board"]].confirm()
            elif op == "send":
                if step["from"] == "principal":
                    frame = principal.send(hardware.parse_path(step["to"]), _unit(step["unit"]))
                else:
                    frame = boards[step["from"]].send(_unit(step["unit"]))
            elif op == "group":
                node = hardware.parse_path(step["node"]) if step.get("node") else None
                frame = principal.to_group(KIND[step["kind"]], step.get("call", 0),
                                           bytes.fromhex(step["content"]), node)
            elif op == "signed":
                sent = hbi.sign(keys[step["key"]], step["destination"], step["source"],
                                _unit(step["unit"]))
                frame = (step["destination"], step["source"], hbi.pack_unit(sent))
            elif op == "wire":
                said = step["frame"]
                frames[n] = (said["destination"], said["source"], bytes.fromhex(said["octets"]))
            elif op == "take":
                side = principal if step["by"] == "principal" else boards[step["by"]]
                taken[n] = side.take(frames[step["frame"]])
                record = {"is": _said(taken[n])}
            elif op == "restart":
                principal.started_again(step["start"])
            elif op == "silent":
                principal.silent(hardware.parse_path(step["node"]))
            elif op == "forget_place":
                boards[step["board"]].forget_place(fresh=values[step["fresh"]],
                                                   behind=step.get("behind"))
            elif op == "retire":
                principal.retire(bytes.fromhex(step["serial"]))
            elif op == "waiting":
                record = {"waiting": [[serial.hex(), hbi.fingerprint(key)]
                                      for serial, key in principal.waiting]}
            elif op == "gone":
                principal.gone(*_chosen(principal, step))
            elif op == "reset":
                boards[step["board"]].reset(fresh=values[step["fresh"]], behind=step.get("behind"))
            else:
                raise ValueError(f"step {n}: {op!r} is not a step")
        except hbi.MpiFormatError as why:
            frame, record = None, {"refused": True}
            if reasons is not None:
                reasons[n] = str(why)
        if frame is not None:
            frames[n] = frame
            record = {"frame": _frame(frame)}
        out.append(record)
    return out
