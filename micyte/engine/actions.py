"""The actions this package performs, and the one way each is performed.

An ACTION is a write a surface asks for by name: ``rename_node``, ``create_document``. Three
things are said about one, in three places, and each is said once:

* which tool owns it and what kind of document it writes: the tool's own ``writes``
  (``micyte.tools``), which is what a gate judges a caller against;
* whether a caller may make it: the HOST's to decide. On a machine of one's own that is the
  call door (``micyte.engine.calls.act``); a hosting service has a gate of its own;
* what then happens: HERE. The body a page posted is read into the arguments of one verb,
  and the verb is called with the store. This is the same on every host, which is the point:
  a page that posts ``rename_node`` is answered by the same code wherever it is served.

    ACTIONS                                              every action performed here
    arguments(action, body)                              the body, as that verb's arguments
    perform(store, name, body, sandbox_id=…, msn_id=…)   the verb's own answer

``perform`` decides nothing. Whoever calls it has already decided the caller may make this
action on this sandbox, and passes the sandbox it judged: the body's own word for the
sandbox is not read again here, so what is written is what was judged.

**The four verbs.** An MPI call is ``read``, ``write``, ``edit`` or ``delete`` at an
address (``docs/standards/mpi/frame.md``). A named action is one of those at a coarser
grain: ``define_type`` writes a node that was not there, ``rename_node`` edits one that is,
``delete_node`` deletes one. Each row says which (:attr:`Action.verb`). It describes the
action and decides nothing: no caller is granted or refused by it here. A named action is
not part of the wire grammar; it is reached through a host's own route.

**Reading a body.** A page posts JSON, and JSON has more shapes than a verb's argument has.
Each argument says how its key is read (:class:`Argument`), and the readings are few:
text as it stands, text with its edges trimmed, text or a default when it is empty, a
mapping, a value passed on as given, and a file's bytes. A key that is absent, or ``null``,
reads as empty; a value no reading can take is a :class:`BodyError`, whose message is a
sentence for whoever posted it.
"""

from __future__ import annotations

import base64
import importlib
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from micyte.core.mpi import VERBS


class UnknownAction(LookupError):
    """No action of that name is performed here."""


class BodyError(ValueError):
    """A posted body that cannot be read as the action's arguments. The message is a
    sentence for whoever posted it."""


# -- how a key is read -----------------------------------------------------------------

def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _trimmed(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _text_or(default: str) -> Callable[[Any], str]:
    def read(value: Any) -> str:
        return str(value or default)
    return read


def _as_given(value: Any) -> Any:
    return value or ""


def _fields(value: Any) -> dict[str, Any]:
    if not value:
        return {}
    if not isinstance(value, Mapping):
        raise BodyError("fields is a mapping of field names to values")
    return dict(value)


_DATA_URL_HEAD = re.compile(r"^data:[^,]*;base64,", re.IGNORECASE)


def file_bytes(value: object) -> bytes:
    """A file's bytes, decoded from the text a JSON body can carry it as.

    Takes a ``data:`` URL or bare base64, because a ``data:`` URL is what a browser hands a
    script for a file somebody has just picked. Whitespace goes first: a wrapped base64
    string is the same bytes.

    Raises ``ValueError`` and never answers ``b""``: "you sent nothing" and "that was not
    base64" are different facts, and each gets its own sentence.
    """
    text = _trimmed(value)
    if not text:
        raise ValueError("an upload needs a file: paste the image as a data: URL")
    text = "".join(_DATA_URL_HEAD.sub("", text).split())
    try:
        # Strict, because the lenient default DISCARDS whatever is outside the alphabet: a
        # pasted address, or half a file, would decode to plausible bytes the store then
        # refuses for another reason.
        blob = base64.b64decode(text, validate=True)
    except ValueError as exc:  # binascii.Error is one
        raise ValueError(
            f"the file could not be read as base64 ({exc}). A data: URL copied whole is "
            "the form this expects.") from exc
    if not blob:
        raise ValueError("the file decoded to no bytes at all")
    return blob


def _file(value: Any) -> bytes:
    try:
        return file_bytes(value)
    except ValueError as exc:
        raise BodyError(str(exc)) from None


@dataclass(frozen=True)
class Argument:
    """One argument of a verb: its name there, the body's key for it (the same name unless
    said), and how that key is read."""

    name: str
    read: Callable[[Any], Any] = _text
    key: str = ""

    @property
    def body_key(self) -> str:
        return self.key or self.name


@dataclass(frozen=True)
class Action:
    """One action: its name, which of the four verbs it is, the verb that performs it
    (``module:function``, taking the store), and its arguments.

    ``names_the_library`` marks a verb that may bring a drawing from a glyph library. WHOSE
    library that is, is the host's to say, never the caller's: it is handed to ``perform``
    and reaches only these verbs."""

    name: str
    verb: str
    performed_by: str
    arguments: tuple[Argument, ...] = ()
    names_the_library: bool = False

    def __post_init__(self) -> None:
        if self.verb not in VERBS:
            raise ValueError(f"{self.name}: {self.verb!r} is not one of {', '.join(VERBS)}")
        seen = [argument.name for argument in self.arguments]
        if len(set(seen)) != len(seen) or {"sandbox_id", "msn_id", "glyph_owner"} & set(seen):
            raise ValueError(f"{self.name}: its arguments are named once each, and the "
                             "sandbox, the instance and the library are not among them")

    def function(self) -> Callable[..., Any]:
        """The verb, looked up when it is asked for: the table can be read without
        importing what performs it."""
        module, _, name = self.performed_by.partition(":")
        return getattr(importlib.import_module(module), name)


_TREE = "micyte.engine.local_domain.write"
_DOCUMENTS = "micyte.engine.documents.write"
_NOTES = "micyte.engine.local_domain.notes"

_NODE = Argument("node")
_LABEL = Argument("label")
_CONFIRM = Argument("confirm")
_FIELDS = Argument("fields", _fields)

_ROWS = (
    # The tree: a node is defined under another, beside the root, or above a node that is
    # there; relabelled; moved; deleted.
    Action("define_type", "write", f"{_TREE}:define_type",
           (Argument("parent_node"), _LABEL)),
    Action("define_root_type", "write", f"{_TREE}:define_root_type", (_LABEL,)),
    Action("insert_node", "write", f"{_TREE}:insert_node", (_NODE, _LABEL)),
    Action("rename_node", "edit", f"{_TREE}:rename_node", (_NODE, _LABEL)),
    Action("move_node", "edit", f"{_TREE}:move_node",
           (_NODE, Argument("new_parent"), Argument("descendants"))),
    Action("delete_node", "delete", f"{_TREE}:delete_node",
           (_NODE, Argument("descendants"), _CONFIRM)),
    # A record type, and the records of one.
    Action("define_record_type", "write", f"{_TREE}:define_record_type",
           (Argument("parent_node"), _LABEL, Argument("fields", _as_given))),
    Action("delete_type", "delete", f"{_TREE}:delete_type", (_NODE, _CONFIRM)),
    Action("create_instance", "write", f"{_TREE}:create_instance",
           (Argument("type_node"), _FIELDS)),
    Action("save_instance", "edit", f"{_TREE}:save_instance", (_NODE, _FIELDS)),
    Action("delete_instance", "delete", f"{_TREE}:delete_instance", (_NODE, _CONFIRM)),
    # A document on the tree: made on a slot, hung on a node and taken off it, a file kept
    # as one, and the glyph a node wears.
    Action("create_document", "write", f"{_DOCUMENTS}:create_document",
           (Argument("title"), Argument("kind", _text_or("text")), _NODE, Argument("under"),
            Argument("subject", _trimmed))),
    Action("attach_document", "edit", f"{_DOCUMENTS}:attach_document",
           (_NODE, Argument("slot"))),
    Action("detach_document", "edit", f"{_DOCUMENTS}:detach_document", (_NODE,)),
    Action("file_artifact", "write", f"{_DOCUMENTS}:file_artifact",
           (Argument("name"), Argument("blob", _file, key="data"),
            Argument("kind", _text_or("image")), _NODE)),
    Action("set_node_icon", "edit", f"{_DOCUMENTS}:set_node_icon",
           (_NODE, Argument("icon"), Argument("library")), names_the_library=True),
    # A writing. `save_note` replaces one that is there; `save_node_note` writes a node's,
    # making it when the node has none, which is why it is a write.
    Action("save_note", "edit", f"{_NOTES}:save_note",
           (Argument("name", _trimmed), Argument("text", _text_or("")))),
    Action("save_node_note", "write", f"{_DOCUMENTS}:save_node_note",
           (Argument("node", _trimmed), Argument("text", _text_or("")),
            Argument("option", _trimmed))),
)

#: Every action performed here, by name.
ACTIONS: Mapping[str, Action] = {row.name: row for row in _ROWS}
if len(ACTIONS) != len(_ROWS):
    raise ValueError("an action is in the table once")


def get(name: str) -> Action | None:
    """The action of that name, or ``None``: one this package does not perform."""
    return ACTIONS.get(str(name or "").strip())


def arguments(action: Action, body: Mapping[str, Any] | None) -> dict[str, Any]:
    """``body`` as the arguments of ``action``'s verb. A key the action does not name is
    not read: a body cannot hand a verb an argument the table does not give it."""
    posted = body if isinstance(body, Mapping) else {}
    named: dict[str, Any] = {}
    for argument in action.arguments:
        named[argument.name] = argument.read(posted.get(argument.body_key))
    return named


def perform(store: Any, name: str, body: Mapping[str, Any] | None, *, sandbox_id: str,
            msn_id: str = "", glyph_owner: str = "") -> Any:
    """Perform the action ``name`` on ``sandbox_id`` with what ``body`` carries, and give
    the verb's own answer.

    ``sandbox_id`` and ``msn_id`` are the caller's: the sandbox it judged the action
    against and the instance it acts for. ``glyph_owner`` is the instance whose glyph
    library a verb may bring a drawing from, and reaches only the verbs that take one.
    :class:`UnknownAction` for a name not in the table, :class:`BodyError` for a body that
    cannot be read; whatever the verb raises is the verb's."""
    action = get(name)
    if action is None:
        raise UnknownAction(str(name or ""))
    named = arguments(action, body)
    if action.names_the_library:
        named["glyph_owner"] = glyph_owner
    return action.function()(store, sandbox_id=sandbox_id, msn_id=msn_id, **named)


__all__ = ["ACTIONS", "Action", "Argument", "BodyError", "UnknownAction", "arguments",
           "file_bytes", "get", "perform"]
