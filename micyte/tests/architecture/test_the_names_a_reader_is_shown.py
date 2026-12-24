"""An application is called by one name wherever a person reads it.

The owner, 2026-12-10, with the pictures of the pages as he wants them: *"Rename PIM to be
called 'Client Portal'"*, *"Rename Brevat to ERP"*, of Director *"Call it 'Channel Admin'"*,
the contacts gadget beside the calendar, and *"`AgNet` (Enforce this 'Rename' everywhere, no
longer 'AGNET')"*.

A name is a LABEL: a package, a tool or a channel declares it once and every page reads it.
What a store, an address, a grant or a config holds is the ID, and no id changed: the package
is still ``pim``, its hub ``pim_overview``, the others ``brevat``, ``director``, ``rolodex``
and ``agnet``. So the code keeps its names, a comment that speaks of the code keeps them too,
and this test reads only what is SAID to a reader:

* a Python string that is not a docstring (a label, a sentence a page prints, a refusal);
* a string in a script the browser runs, and the words of a template;
* a page of the documentation, and the repository's own front page.

One spelling is held everywhere, comments and docstrings included, because the owner asked for
exactly that: the channel is ``AgNet``. A Python constant NAMED ``AGNET`` is an identifier and
is left; a quotation of words written before the change is left as it was written, and is
listed in ``QUOTED`` with the words.

A host runs the same readings over its own tree, handing in its own trees, its own
quotations and the file that states its rule.
"""

from __future__ import annotations

import ast
import io
import re
import tokenize
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

#: The name that was said, and the name that is.
RENAMED = {
    "PIM": "Client Portal",
    "Brevat": "ERP",
    "Director": "Channel Admin",
    "Rolodex": "Contacts",
}
#: Held in every line of every file, not only where something is said.
RESPELLED = {"AGNET": "AgNet"}


def _word(name: str) -> re.Pattern[str]:
    return re.compile(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])")


SAID = {name: _word(name) for name in RENAMED}
SPELT = {name: _word(name) for name in RESPELLED}

SKIPPED_DIRECTORIES = {".git", "__pycache__", "node_modules", "target", "tests", "_applied"}

#: A quotation of words written before 2026-12-10: (file, the quoted words on the line). The
#: quoted words are read as they were written; the rest of the line, and every other line of
#: the file, is held to the spelling.
QUOTED: tuple[tuple[str, str], ...] = (
    ("micyte/state_machine/portal_shell/icon_sprite.py", 'represent AGNET, glyphs, and registrar")'),
)

#: The file that states the rule, and so writes the old word to say what it was.
THE_RULE_ITSELF = ("micyte/tests/architecture/test_the_names_a_reader_is_shown.py",)

#: A string that says an old name and may: (file, words in the string, why). This tree has
#: none; a host hands in its own.
ALLOWED: tuple[tuple[str, str, str], ...] = ()


def _files(root: Path, trees: tuple[str, ...], suffixes: tuple[str, ...]) -> list[Path]:
    found: list[Path] = []
    for tree in trees:
        base = root / tree
        if base.is_file():
            if base.suffix in suffixes:
                found.append(base)
            continue
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if path.suffix not in suffixes or not path.is_file():
                continue
            if any(part in SKIPPED_DIRECTORIES for part in path.relative_to(root).parts):
                continue
            found.append(path)
    return found


def python_said(text: str) -> list[tuple[int, str]]:
    """``(line, string)`` for every string of ``text`` that is said: not a docstring, and not
    an entry of ``__all__``, which names a class or a function of the module."""
    tree = ast.parse(text)
    unsaid: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                unsaid.add(id(body[0].value))
        targets = (node.targets if isinstance(node, ast.Assign)
                   else [node.target] if isinstance(node, (ast.AnnAssign, ast.AugAssign)) else [])
        if any(isinstance(target, ast.Name) and target.id == "__all__" for target in targets):
            unsaid.update(id(inner) for inner in ast.walk(node))
    return [(node.lineno, node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in unsaid]


def python_prose(text: str) -> list[tuple[int, str]]:
    """``(line, words)`` for every comment and every string, docstrings included: all of a
    Python file that is not a name the interpreter reads. A file that is not whole Python (a
    fragment kept beside a standard) is read line by line, names and all."""
    prose: list[tuple[int, str]] = []
    kinds = {tokenize.COMMENT, tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING)}
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type in kinds:
                for offset, line in enumerate(token.string.split("\n")):
                    prose.append((token.start[0] + offset, line))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return page_said(text)
    return prose


_BEFORE_A_REGEX = set("(,=:[!&|?{};+-*%<>~^")


def script_said(text: str) -> list[tuple[int, str]]:
    """``(line, string)`` for every string literal of a browser script, comments left out.

    A small reading of JavaScript: line and block comments are skipped, a quoted or
    back-ticked literal is one string, and a regular expression is stepped over so a quote
    inside one does not open a string.
    """
    said: list[tuple[int, str]] = []
    i, n, line, last = 0, len(text), 1, ""
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
        elif text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j == -1 else j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j == -1 else j + 2
            line += text.count("\n", i, j)
            i = j
        elif c in "'\"`":
            j = i + 1
            while j < n and text[j] != c:
                if text[j] == "\\":
                    j += 1
                if c != "`" and j < n and text[j] == "\n":
                    break
                j += 1
            said.append((line, text[i + 1:j]))
            line += text.count("\n", i, min(j, n))
            i = j + 1
            last = c
        elif c == "/" and (last == "" or last in _BEFORE_A_REGEX):
            j, in_class = i + 1, False
            while j < n and text[j] != "\n":
                if text[j] == "\\":
                    j += 1
                elif text[j] == "[":
                    in_class = True
                elif text[j] == "]":
                    in_class = False
                elif text[j] == "/" and not in_class:
                    break
                j += 1
            i = j + 1
            last = "/"
        else:
            if not c.isspace():
                last = c
            i += 1
    return said


_TEMPLATE_COMMENT = re.compile(r"<!--.*?-->|\{#.*?#\}", re.S)


def template_said(text: str) -> list[tuple[int, str]]:
    """``(line, words)`` of a template with its comments blanked, line numbers kept."""
    blanked = _TEMPLATE_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    return list(enumerate(blanked.split("\n"), start=1))


def page_said(text: str) -> list[tuple[int, str]]:
    return list(enumerate(text.split("\n"), start=1))


def _allowed(rel: str, words: str, allowed: tuple[tuple[str, str, str], ...]) -> bool:
    return any(rel == path and phrase in words for path, phrase, _why in allowed)


#: "(formerly PIM)" says what a name WAS, which is how a reader who knew it finds the page;
#: the wiki titles a renamed application's page that way.
_FORMERLY = re.compile(r"\(formerly [^)]*\)")


def _unquoted(rel: str, words: str, quoted: tuple[tuple[str, str], ...]) -> str:
    """``words`` with every quotation listed for ``rel`` taken out."""
    for path, phrase in quoted:
        if rel == path:
            words = words.replace(phrase, " ")
    return words


def old_names_said(root: Path, *, python: tuple[str, ...], scripts: tuple[str, ...],
                   templates: tuple[str, ...], pages: tuple[str, ...],
                   allowed: tuple[tuple[str, str, str], ...] = ALLOWED) -> list[str]:
    """Every place under ``root`` that says a renamed application's old name to a reader.
    ``scripts`` are the trees of scripts a browser runs."""
    readings = (
        (python, (".py",), python_said),
        (scripts, (".js",), script_said),
        (templates, (".html", ".txt"), template_said),
        (pages, (".md", ".yml"), page_said),
    )
    found: list[str] = []
    for trees, suffixes, read in readings:
        for path in _files(root, trees, suffixes):
            rel = str(path.relative_to(root))
            for line, words in read(path.read_text(encoding="utf-8")):
                if _allowed(rel, words, allowed):
                    continue
                words = _FORMERLY.sub(" ", words)
                for name, pattern in SAID.items():
                    if pattern.search(words):
                        found.append(f"{rel}:{line}: says {name!r} (it is "
                                     f"{RENAMED[name]!r}): {words.strip()[:90]}")
    return found


def old_spellings_written(root: Path, trees: tuple[str, ...],
                          quoted: tuple[tuple[str, str], ...],
                          the_rule: tuple[str, ...] = THE_RULE_ITSELF) -> list[str]:
    """Every line under ``root`` that spells the channel the old way, tests included.
    ``the_rule`` names the files that state the rule and are not read."""
    found: list[str] = []
    suffixes = (".py", ".js", ".css", ".html", ".md", ".yml", ".yaml", ".txt", ".toml", ".sh")
    for tree in trees:
        base = root / tree
        paths = [base] if base.is_file() else sorted(base.rglob("*")) if base.is_dir() else []
        for path in paths:
            if path.suffix not in suffixes or not path.is_file():
                continue
            parts = path.relative_to(root).parts
            if any(part in (SKIPPED_DIRECTORIES - {"tests"}) for part in parts):
                continue
            rel = str(path.relative_to(root))
            if rel in the_rule:
                continue
            text = path.read_text(encoding="utf-8")
            lines = python_prose(text) if path.suffix == ".py" else page_said(text)
            for line, words in lines:
                for name, pattern in SPELT.items():
                    if pattern.search(_unquoted(rel, words, quoted)):
                        found.append(f"{rel}:{line}: spells {name!r} (it is "
                                     f"{RESPELLED[name]!r}): {words.strip()[:90]}")
    return found


HOW = ("\n\nA label is declared once and read; an id (`pim`, `brevat`, `director`, `rolodex`, "
       "`agnet`) is not a name and is written in code style. If a string must say the old "
       "word, list it in ALLOWED with the reason.")


def stale_allowances(root: Path, allowed: tuple[tuple[str, str, str], ...]) -> list[str]:
    """Allowances whose string is gone: one of those would allow the next string silently."""
    stale = []
    for rel, phrase, _why in allowed:
        said = [words for _line, words in python_said((root / rel).read_text(encoding="utf-8"))]
        if not any(phrase in words for words in said):
            stale.append(f"{rel}: {phrase!r}")
    return stale


class TheReadings(unittest.TestCase):
    """The four readings find what they are for, and leave what they are not."""

    def test_a_python_string_is_said_and_a_docstring_and_a_comment_are_not(self) -> None:
        source = '"""PIM in a docstring."""\nLABEL = "PIM"  # PIM in a comment\n'
        self.assertEqual(python_said(source), [(2, "PIM")])

    def test_a_name_a_module_exports_is_not_said(self) -> None:
        source = 'class Brevat:\n    label = "Brevat"\n\n__all__ = ["TABS", "Brevat"]\n'
        self.assertEqual(python_said(source), [(2, "Brevat")])

    def test_a_python_comment_and_a_docstring_are_prose_and_a_name_is_not(self) -> None:
        source = '"""AGNET one."""\nAGNET = "agnet"  # AGNET two\n'
        words = " ".join(text for _line, text in python_prose(source))
        self.assertEqual(len(SPELT["AGNET"].findall(words)), 2)

    def test_a_script_string_is_said_and_its_comments_are_not(self) -> None:
        source = ("// PIM here\n/* PIM\n there */\nvar a = 'PIM one', b = \"PIM two\";\n"
                  "var c = `PIM ${a}`; var r = /['\"]PIM/.test(a); // PIM\nvar d = 4 / 2; 'PIM three'\n")
        said = [words for _line, words in script_said(source) if SAID["PIM"].search(words)]
        self.assertEqual(said, ["PIM one", "PIM two", "PIM ${a}", "PIM three"])

    def test_a_template_comment_is_not_said(self) -> None:
        source = "<!-- PIM -->\n{# PIM #}\n<a>Back to PIM</a>\n"
        said = [line for line, words in template_said(source) if SAID["PIM"].search(words)]
        self.assertEqual(said, [3])

    def test_what_a_name_was_may_be_said_once_beside_what_it_is(self) -> None:
        self.assertIsNone(SAID["PIM"].search(_FORMERLY.sub(" ", "# Client Portal (formerly PIM)")))
        self.assertIsNotNone(SAID["PIM"].search(_FORMERLY.sub(" ", "# PIM (formerly PIM)")))

    def test_a_quotation_is_read_as_written_and_the_rest_of_its_line_is_not(self) -> None:
        quoted = (("a.py", 'said "AGNET is one"'),)
        self.assertIsNone(SPELT["AGNET"].search(_unquoted("a.py", '# he said "AGNET is one"', quoted)))
        self.assertIsNotNone(
            SPELT["AGNET"].search(_unquoted("a.py", '# he said "AGNET is one" of AGNET', quoted)))
        self.assertIsNotNone(
            SPELT["AGNET"].search(_unquoted("b.py", '# he said "AGNET is one"', quoted)))

    def test_a_word_inside_a_longer_name_is_not_the_name(self) -> None:
        for words in ("PIM_FEATURES", "pim_overview", "AGNET_PROFILES", "DirectorApp", "a_Director"):
            for pattern in (*SAID.values(), *SPELT.values()):
                self.assertIsNone(pattern.search(words), words)


class EveryNameIsTheOneInUse(unittest.TestCase):
    def test_nothing_said_to_a_reader_uses_an_old_name(self) -> None:
        found = old_names_said(
            REPO_ROOT,
            python=("micyte",),
            scripts=("micyte/ui/static",),
            templates=("micyte/ui/templates",),
            pages=("docs", "README.md", "REPOSITORY_MAP.md", ".github"),
        )
        self.assertEqual(found, [], "\n" + "\n".join(found) + HOW)

    def test_the_channel_is_spelt_one_way_in_every_file(self) -> None:
        found = old_spellings_written(
            REPO_ROOT, ("micyte", "docs", "README.md", "REPOSITORY_MAP.md", "CHANGELOG.md",
                        ".github"), QUOTED)
        self.assertEqual(found, [], "\n" + "\n".join(found))

    def test_every_allowance_and_quotation_still_matches(self) -> None:
        self.assertEqual(stale_allowances(REPO_ROOT, ALLOWED), [])
        for rel, phrase in QUOTED:
            self.assertIn(phrase, (REPO_ROOT / rel).read_text(encoding="utf-8"), rel)


if __name__ == "__main__":
    unittest.main()
