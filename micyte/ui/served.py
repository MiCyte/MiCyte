"""What a browser is sent for each of the shell's scripts and stylesheets: the file without
its comments or its indentation (2026-11-26).

The files are written to be read. Their comments say why each piece is the way it is, often at
length, and they are a third to a half of every file's weight. A browser gets nothing from
them, so a host serves :func:`served_bytes` instead of the file. Nothing else changes: the
same names and the same ``?v=`` addresses, and in the code, the same tokens in the same order
on the same number of lines or fewer. Strings, template literals and regular expressions are
copied whole.

A host that budgets the shell's first load should measure these bytes, because they are
what it costs. The shell's own scripts are the test that nothing was lost: a browser suite run
against a host runs what is served.
"""

from __future__ import annotations

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

#: A ``/`` after one of these words starts a regular expression, not a division.
_REGEX_AFTER_WORDS = frozenset({
    "return", "typeof", "case", "in", "of", "delete", "void", "throw", "new",
    "instanceof", "yield", "await", "else", "do"})
#: ...and after one of these characters.
_REGEX_AFTER = frozenset("(,=:[!&|?{};+-*%<>~^")
_WORD = re.compile(r"[A-Za-z0-9_$]")


def strip_script(source: str) -> str:
    """``source`` (JavaScript) without comments, indentation, trailing spaces or blank
    lines. A comment that spans lines becomes a line break, so where a line break ended a
    statement it still does."""
    out: list[str] = []
    i, n = 0, len(source)
    prev, word = "", ""          # the last significant character in code, the last word
    templates: list[int] = []    # brace depth at which each open ${ } closes
    depth = 0

    def newline() -> None:
        while out and out[-1] == " ":
            out.pop()
        if out and out[-1] != "\n":
            out.append("\n")

    def space() -> None:
        if out and out[-1] not in " \n":
            out.append(" ")

    def copy_template(i: int) -> int:
        """Copy template text from ``i`` (just past a backtick or a closing ``}``) up to and
        including the closing backtick, or through a ``${``; return where code resumes."""
        nonlocal depth
        while i < n:
            c = source[i]
            if c == "\\":
                out.append(source[i:i + 2])
                i += 2
                continue
            if c == "`":
                out.append(c)
                return i + 1
            if source.startswith("${", i):
                out.append("${")
                templates.append(depth)
                return i + 2
            out.append(c)
            i += 1
        return i

    while i < n:
        c = source[i]
        if c == "\n":
            newline()
            i += 1
            continue
        if c in " \t\r\f\v":
            space()
            i += 1
            continue
        if source.startswith("//", i):
            j = source.find("\n", i)
            i = n if j < 0 else j
            continue
        if source.startswith("/*", i):
            j = source.find("*/", i + 2)
            j = n if j < 0 else j + 2
            if "\n" in source[i:j]:
                newline()
            else:
                space()
            i = j
            continue
        if c in "'\"":
            j = i + 1
            while j < n and source[j] != c:
                j += 2 if source[j] == "\\" else 1
            out.append(source[i:j + 1])
            i, prev, word = j + 1, "x", ""
            continue
        if c == "`":
            out.append(c)
            i = copy_template(i + 1)
            prev, word = "x", ""
            continue
        if c == "/" and (prev == "" or prev in _REGEX_AFTER
                         or (_WORD.match(prev) and word in _REGEX_AFTER_WORDS)):
            j, in_class = i + 1, False
            while j < n and source[j] != "\n":
                if source[j] == "\\":
                    j += 2
                    continue
                if source[j] == "[":
                    in_class = True
                elif source[j] == "]":
                    in_class = False
                elif source[j] == "/" and not in_class:
                    break
                j += 1
            out.append(source[i:j + 1])
            i, prev, word = j + 1, "x", ""
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            if templates and templates[-1] == depth:
                templates.pop()
                out.append(c)
                i = copy_template(i + 1)
                prev, word = "x", ""
                continue
            depth -= 1
        if _WORD.match(c):
            word = (word + c) if _WORD.match(prev or " ") and out and out[-1] == prev else c
        else:
            word = ""
        out.append(c)
        prev = c
        i += 1
    newline()
    return "".join(out).lstrip("\n")


def strip_style(source: str) -> str:
    """``source`` (CSS) without comments, indentation, trailing spaces or blank lines."""
    out: list[str] = []
    i, n = 0, len(source)
    while i < n:
        c = source[i]
        if c == "\n" or c in " \t\r\f":
            while out and out[-1] == " ":
                out.pop()
            if c == "\n":
                if out and out[-1] != "\n":
                    out.append("\n")
            elif out and out[-1] != "\n":
                out.append(" ")
            i += 1
            continue
        if source.startswith("/*", i):
            j = source.find("*/", i + 2)
            j = n if j < 0 else j + 2
            # Glued between two tokens (`0/**/auto`), a comment is what separates them, and
            # neither nothing nor a space is sure to mean the same; it stays.
            if (out and out[-1] not in " \n{};,(" and j < n
                    and source[j] not in " \t\r\n{};,)"):
                out.append(source[i:j])
            i = j
            continue
        if c in "'\"":
            j = i + 1
            while j < n and source[j] != c and source[j] != "\n":
                j += 2 if source[j] == "\\" else 1
            out.append(source[i:j + 1])
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out).strip("\n") + "\n"


def served_text(name: str, source: str) -> str:
    """What is served for a file called ``name`` holding ``source``: scripts and stylesheets
    stripped, anything else as it is."""
    if name.endswith(".js"):
        return strip_script(source)
    if name.endswith(".css"):
        return strip_style(source)
    return source


@lru_cache(maxsize=64)
def _served(path: str, mtime_ns: int, size: int) -> bytes:
    return served_text(path, Path(path).read_text(encoding="utf-8")).encode("utf-8")


def served_bytes(path: Path) -> bytes:
    """The bytes a host sends for the file at ``path``. Remembered by the file's path, size
    and modification time, so an edited file is stripped again and nothing stale is sent."""
    stat = path.stat()
    return _served(str(path), stat.st_mtime_ns, stat.st_size)


def served_static(directory: Path, filename: str) -> Any:
    """A Flask response for ``filename`` under ``directory``, as a host's static route
    answers: a script or stylesheet as :func:`served_bytes`, anything else as the file; 404
    for a name outside the directory. Revalidated like a file (``no-cache`` with an ETag of
    the bytes sent and the file's modification time), so a browser re-fetches only what
    changed."""
    from flask import Response, abort, request, send_from_directory
    from werkzeug.security import safe_join

    if not filename.endswith((".js", ".css")):
        return send_from_directory(directory, filename)
    joined = safe_join(str(directory), filename)
    if joined is None or not Path(joined).is_file():
        abort(404)
    path = Path(joined)
    body = served_bytes(path)
    response = Response(body, mimetype="text/javascript" if filename.endswith(".js")
                        else "text/css")
    response.cache_control.no_cache = True
    response.set_etag(hashlib.sha256(body).hexdigest()[:32])
    response.last_modified = path.stat().st_mtime
    return response.make_conditional(request)


__all__ = ["served_bytes", "served_static", "served_text", "strip_script", "strip_style"]
