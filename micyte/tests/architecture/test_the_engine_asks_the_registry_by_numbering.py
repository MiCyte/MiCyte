"""The engine's verbs ask the field registry about a numbering they have SETTLED, exactly,
and settle it for the instance whose sandbox they read.

The registry (``micyte.core.datum_ops.field_registry``) has two kinds of lookup:

* by name (``address``, ``marker``, ``markers_for``, ``field_at``, ``fields``, ``has_field``,
  ``writable_fields``): the first argument is "a numbering's name or a sandbox token", and
  with an instance in scope that instance answers first, for its sandbox of that name;
* exact (``address_in``, ``marker_in``, ``markers_in``, ``writable_fields_in``): the first
  argument is a numbering, and no scope is consulted.

A write verb settles which numbering a sandbox speaks once (``write_kernel.numbering_of``) and
then holds a numbering. Asked by name again, the registry answered for a SANDBOX of that name
where the instance in scope keeps one under another numbering: a store this package makes
numbers every sandbox as the base is, so its ``glyph`` sandbox is called one numbering and
speaks another, and a drawing brought from it could not be read.

And the settling itself: ``namespace_for_sandbox`` and ``record_spec.specs_for`` take the msn
whose sandbox is meant, and with none given they answer for whoever is in scope, or for the
sandbox's NAME when nobody is. A verb holds the instance its documents were loaded from
(``write_kernel.owner_msn``), and says so.

Two rules, read off the source of ``micyte/engine`` and of the two codecs that spell a
drawing and a palette:

1. no by-name lookup of the registry is made or imported;
2. every call that settles a numbering names the instance (``msn_id=``).

And one for the whole package, because a verb hands the numbering it settled to helpers below
it, and every reader and tool holds numberings of its own (a constant such as
``field_registry.FARM``, or the answer of ``namespace_for_sandbox``):

3. whoever HOLDS a numbering asks exactly. No by-name lookup is handed a numbering's constant,
   a call that settles one, or a name bound to such a call; nor is the fold, which names a
   row's fields by asking the registry for whatever it is handed as ``sandbox=``
   (``archetype_shape.row_shape``, ``_field_name``: their exact doors are ``row_shape_in``
   and ``_field_name_in``); nor the helper that says which two markers a tree's rows carry
   (``local_domain.domain_markers``: its exact door is ``domain_markers_in``). And the by-name
   lookups that are left are listed here, file by file, with what each holds.

A sandbox may be given any name, a numbering's among them (``enrol`` makes one under the name
a party asks for, numbered as the base is). From then on that instance, in scope, answers
every by-name question about the numbering of that name, and a module first imported under
it would keep the wrong markers in its constants for as long as the process lives.

What rule 3 reads is one function at a time. A function that is handed its numbering-or-
sandbox as a PARAMETER and passes it on by name is not seen: the fold is still called so by
the tools' readers, which are handed a numbering by some callers and a sandbox by others.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2]
ENGINE = PACKAGE / "engine"
CODECS = (PACKAGE / "core" / "datum_ops" / "glyph.py", PACKAGE / "core" / "datum_ops" / "theme.py")

REGISTRY = "field_registry"
BY_NAME = frozenset({"address", "marker", "markers_for", "field_at", "fields", "has_field",
                     "writable_fields", "field_state_at"})
EXACT = frozenset({"address_in", "marker_in", "markers_in", "writable_fields_in", "field_at_in",
                   "fields_in", "has_field_in", "field_state_in"})
#: The calls that settle which numbering a sandbox speaks, each taking ``msn_id``.
SETTLES = frozenset({"namespace_for_sandbox", "specs_for"})
#: The calls whose ANSWER is a numbering: a name bound to one holds a numbering.
ANSWERS_A_NUMBERING = frozenset({"namespace_for_sandbox", "claimed_namespace", "numbering_of"})
#: The registry's constants that name a numbering. ``CORE_SANDBOX_NAME`` has the value of one
#: and is not one: it is the name every instance gives its core sandbox.
NUMBERINGS = frozenset({"SYSTEM", "REGISTRAR", "TAXONOMY", "FARM", "ARCHETYPE", "GLYPH", "THEME",
                        "MSL"})
#: The fold's two entries that ask the registry BY NAME for what they are handed as ``sandbox=``.
FOLDS_BY_NAME = frozenset({"row_shape", "_field_name"})
#: A helper with the same two doors, read by its first argument: a tree's two markers.
TREE_MARKERS_BY_NAME = frozenset({"domain_markers"})
#: Where the package asks BY NAME, and how many times. A place that has settled a numbering, or
#: names one, asks the exact lookups; these hold a sandbox, or are a by-name door themselves.
ASKED_BY_NAME = {
    # the fold's by-name door: asked for whatever its caller hands it (see the last paragraph)
    "core/datum_ops/archetype_shape.py": 1,
    # title_marker asks inside the pair's own scope; resolve_coordinate is handed a sandbox
    "core/datum_ops/datum_resolve.py": 2,
    # domain_markers: the by-name door beside domain_markers_in
    "core/datum_ops/local_domain.py": 1,
    "tools/_archetype.py": 1,          # the coordinate markers of the sandbox a tool reads
    "tools/_registry.py": 1,           # can this instance's sandbox express a tool's fields
    "tools/_samras_domain.py": 1,      # the field a marker names in the sandbox shown
    # the numbering settled for the document's pair or, failing that, its sandbox: one value,
    # which also feeds the fold all through this tool
    "tools/_viewscope.py": 1,
    "tools/contacts_manager.py": 1,    # which contact fields this sandbox cannot write
}
#: Where the package still calls the fold's BY-NAME door, and how many times. Rule 3 holds that
#: none of these is handed a numbering its own function settled. What is left is handed the
#: sandbox it was given, or a PARAMETER that some callers fill with a numbering and others
#: with a sandbox: the tools' readers, the archetype registry's own parse, a card's fields.
#: This is the list of what is still to be made exact, and a call that goes back to the
#: by-name door changes a count here.
FOLDED_BY_NAME = {
    "core/archetypes/__init__.py": 2,
    "core/datum_ops/archetype_shape.py": 2,       # the door's own module
    "core/datum_ops/plantae_profile.py": 2,
    "core/datum_ops/project_document.py": 2,
    "core/datum_ops/stock_log.py": 2,
    "domains/registry/card_projection.py": 1,
    "engine/local_domain/notes.py": 2,            # a writing's lines: the sandbox, in its own scope
    "tools/_crm_home.py": 1,
    "tools/_crm_jobs.py": 3,
    "tools/_export.py": 1,
    "tools/_node_names.py": 3,
    "tools/_viewscope.py": 2,
    "tools/calendar_viewer.py": 2,
    "tools/canvass_manager.py": 1,
    "tools/contacts_manager.py": 1,
    "tools/ledger_books.py": 5,
    "tools/note_books.py": 1,
    "tools/project_manager.py": 1,
    "tools/quiar_overview.py": 1,
}
REGISTRY_FILE = "core/datum_ops/field_registry.py"
#: The helpers a caller hands the numbering it settled: each asks exactly, and is seen to.
HANDED_A_NUMBERING = frozenset({
    "channels/declared.py", "core/instance_baseline.py",
    "core/datum_ops/archetype_class.py", "core/datum_ops/archetype_shape.py",
    "core/datum_ops/bio_field.py", "core/datum_ops/boolean_field.py",
    "core/datum_ops/color_field.py", "core/datum_ops/local_domain.py",
    "core/datum_ops/monogram_field.py", "core/datum_ops/record_spec.py",
    "core/datum_ops/refs.py", "core/datum_ops/samras_deps.py", "core/datum_ops/viewscope.py",
})


def _registry_names(tree: ast.AST) -> tuple[set[str], dict[str, str]]:
    """``(aliases, imported)``: the names the registry MODULE is bound to anywhere in the
    file, and each name imported FROM it as ``{bound name: the registry's name}``."""
    aliases: set[str] = set()
    imported: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == REGISTRY or module.endswith("." + REGISTRY):
                imported.update({a.asname or a.name: a.name for a in node.names})
            else:
                aliases.update(a.asname or a.name for a in node.names if a.name == REGISTRY)
        elif isinstance(node, ast.Import):
            aliases.update(a.asname or a.name.rsplit(".", 1)[-1] for a in node.names
                           if a.name == REGISTRY or a.name.endswith("." + REGISTRY))
    return aliases, imported


def lookups(source: str, wanted: frozenset[str]) -> list[tuple[int, str]]:
    """``(line, name)`` for every use in ``source`` of a registry lookup among ``wanted``:
    an attribute of the module under any name it is bound to, called or not, and a name
    imported from it."""
    tree = ast.parse(source)
    aliases, imported = _registry_names(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in wanted:
            holder = node.value
            last = holder.id if isinstance(holder, ast.Name) else getattr(holder, "attr", "")
            if last in aliases:
                found.append((node.lineno, node.attr))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == REGISTRY or module.endswith("." + REGISTRY):
                found.extend((node.lineno, a.name) for a in node.names if a.name in wanted)
        elif isinstance(node, ast.Name) and imported.get(node.id) in wanted \
                and isinstance(node.ctx, ast.Load):
            found.append((node.lineno, imported[node.id]))
    return sorted(found)


def _called(node: ast.AST) -> str:
    """The name a call calls, or ``""``: ``f(...)`` and ``module.f(...)`` are both ``f``."""
    if not isinstance(node, ast.Call):
        return ""
    func = node.func
    return func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")


def _may_answer_a_numbering(value: ast.AST) -> bool:
    """Whether ``value`` is a call whose answer is a numbering, or may be one: either arm of
    ``a if c else b``, any operand of ``a or b``."""
    if _called(value) in ANSWERS_A_NUMBERING:
        return True
    if isinstance(value, ast.IfExp):
        return _may_answer_a_numbering(value.body) or _may_answer_a_numbering(value.orelse)
    if isinstance(value, ast.BoolOp):
        return any(_may_answer_a_numbering(operand) for operand in value.values)
    return False


def _bindings(scope: ast.AST, name: str) -> list[ast.AST]:
    """Every value ``name`` is assigned in ``scope``, not looking inside a function nested in
    it. An unpacking or a loop binds nothing that can be read here, and is left out."""
    found: list[ast.AST] = []
    pending = list(ast.iter_child_nodes(scope))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Assign):
            found.extend(node.value for target in node.targets
                         if isinstance(target, ast.Name) and target.id == name)
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None \
                and isinstance(node.target, ast.Name) and node.target.id == name:
            found.append(node.value)
        pending.extend(ast.iter_child_nodes(node))
    return found


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _why_a_numbering(handed: ast.AST, call: ast.Call, parent: dict[ast.AST, ast.AST],
                     aliases: set[str], imported: dict[str, str]) -> str:
    """Why ``handed``, an argument of ``call``, is a numbering in hand; ``""`` when the source
    does not say so: a registry constant, a call whose answer is a numbering, or a name such a
    call is assigned to in the function the call is made in (or, for a call a module makes as
    it is imported, in the module)."""
    if isinstance(handed, ast.Attribute) and handed.attr in NUMBERINGS:
        holder = handed.value
        last = holder.id if isinstance(holder, ast.Name) else getattr(holder, "attr", "")
        return f"the constant {handed.attr}" if last in aliases else ""
    if isinstance(handed, ast.Name) and imported.get(handed.id) in NUMBERINGS:
        return f"the constant {imported[handed.id]}"
    if _may_answer_a_numbering(handed):
        return f"the answer of {_called(handed) or 'a call that settles a numbering'}"
    if isinstance(handed, ast.Name):
        scope = parent.get(call)
        while scope is not None:
            if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)) and any(
                    _may_answer_a_numbering(value) for value in _bindings(scope, handed.id)):
                return f"{handed.id}, which a call that settles a numbering is assigned to"
            scope = parent.get(scope)
    return ""


def handed_a_numbering(source: str) -> list[tuple[int, str, str]]:
    """``(line, lookup, why)`` for every by-name lookup CALLED with a numbering in hand as its
    first argument (:func:`_why_a_numbering`), or with a literal that names a numbering: a
    word that is a numbering's name and a sandbox's says which it means by how it asks."""
    tree = ast.parse(source)
    aliases, imported = _registry_names(tree)
    parent = _parents(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in BY_NAME:
            holder = func.value
            last = holder.id if isinstance(holder, ast.Name) else getattr(holder, "attr", "")
            lookup = func.attr if last in aliases else ""
        else:
            lookup = imported.get(getattr(func, "id", ""), "")
        if lookup not in BY_NAME:
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str) \
                and first.value.upper() in NUMBERINGS:
            why = f"the literal {first.value!r}"
        else:
            why = _why_a_numbering(first, node, parent, aliases, imported)
        if why:
            found.append((node.lineno, lookup, why))
    return sorted(found)


def folded_by_name_with_a_numbering(source: str) -> list[tuple[int, str, str]]:
    """``(line, entry, why)`` for every call of the fold's by-name entries that is handed a
    numbering in hand as ``sandbox=``, and of ``domain_markers`` handed one as its first
    argument. A literal is not one here: ``sandbox="registrar"`` says it means the sandbox."""
    tree = ast.parse(source)
    aliases, imported = _registry_names(tree)
    parent = _parents(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        entry = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if entry in TREE_MARKERS_BY_NAME and node.args:
            why = _why_a_numbering(node.args[0], node, parent, aliases, imported)
            if why:
                found.append((node.lineno, entry, why))
            continue
        if entry not in FOLDS_BY_NAME:
            continue
        for keyword in node.keywords:
            if keyword.arg == "sandbox":
                why = _why_a_numbering(keyword.value, node, parent, aliases, imported)
                if why:
                    found.append((node.lineno, entry, why))
    return sorted(found)


def folds_by_name(source: str) -> list[tuple[int, str]]:
    """``(line, entry)`` for every call of the fold's by-name entries: a call named as one of
    them that passes ``sandbox=`` (which the fold takes by keyword only)."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        entry = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if entry in FOLDS_BY_NAME and any(keyword.arg == "sandbox" for keyword in node.keywords):
            found.append((node.lineno, entry))
    return sorted(found)


def settled_for_nobody(source: str) -> list[tuple[int, str]]:
    """``(line, name)`` for every call that settles a numbering and names no instance."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name in SETTLES and not any(k.arg in ("msn_id", None) for k in node.keywords):
            found.append((node.lineno, name))
    return sorted(found)


def settles(source: str) -> int:
    return sum(1 for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Call)
               and (node.func.attr if isinstance(node.func, ast.Attribute)
                    else getattr(node.func, "id", "")) in SETTLES)


def _engine() -> list[Path]:
    return sorted(ENGINE.rglob("*.py"))


def _named(path: Path) -> str:
    return str(path.relative_to(PACKAGE))


_IMPORT = "from micyte.core.datum_ops import field_registry as fr\n"


class TheReader(unittest.TestCase):
    """Each way a file can ask by name is seen, and an exact question is not taken for one."""

    def test_a_by_name_lookup_is_seen_under_every_name_the_registry_is_bound_to(self) -> None:
        for source in (
            _IMPORT + "x = fr.marker(ns, 'title')\n",
            "from micyte.core.datum_ops import field_registry\nx = field_registry.marker(a, b)\n",
            "from . import field_registry as _fr\nx = _fr.marker(a, b)\n",
            "import micyte.core.datum_ops.field_registry as reg\nx = reg.marker(a, b)\n",
            "import micyte.core.datum_ops.field_registry\n"
            "x = micyte.core.datum_ops.field_registry.marker(a, b)\n",
            "def verb():\n    " + _IMPORT + "    return fr.marker(ns, 'title')\n",
            _IMPORT + "spell = fr.marker\n",
            _IMPORT + "x = [fr.marker(ns, f) for f in fields]\n",
            "from micyte.core.datum_ops.field_registry import marker\n",
            "from .field_registry import marker as spell\n",
        ):
            with self.subTest(source=source):
                self.assertEqual([name for _line, name in lookups(source, BY_NAME)], ["marker"])

    def test_each_by_name_lookup_is_one(self) -> None:
        for name in sorted(BY_NAME):
            with self.subTest(lookup=name):
                self.assertEqual(lookups(_IMPORT + f"x = fr.{name}(ns)\n", BY_NAME), [(2, name)])

    def test_a_name_imported_from_the_registry_is_followed_to_its_use(self) -> None:
        source = ("from micyte.core.datum_ops.field_registry import markers_for as spell\n"
                  "x = spell(ns, ())\n")
        self.assertEqual(lookups(source, BY_NAME), [(1, "markers_for"), (2, "markers_for")])

    def test_an_exact_question_and_another_modules_are_not_taken_for_one(self) -> None:
        for source in (
            _IMPORT + "x = fr.marker_in(ns, 'title')\ny = fr.namespace_for_sandbox(s, msn_id=m)\n",
            "from micyte.core.datum_ops import glyph as gl\nx = gl.marker(ns)\n",
            _IMPORT + "x = other.marker(ns, 'title')\nmarker = 3\n",
            "x = address(ns, 'title')\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(lookups(source, BY_NAME), [])
        self.assertEqual(lookups(_IMPORT + "x = fr.marker_in(ns, 'title')\n", EXACT),
                         [(2, "marker_in")])

    def test_a_numbering_settled_for_nobody_is_seen(self) -> None:
        for call, left in (
            ("fr.namespace_for_sandbox(sandbox)", ["namespace_for_sandbox"]),
            ("namespace_for_sandbox(sandbox)", ["namespace_for_sandbox"]),
            ("specs_for(live, sandbox_id=sandbox)", ["specs_for"]),
            ("record_spec.specs_for(live, sandbox_id=sandbox).get(view)", ["specs_for"]),
            ("fr.namespace_for_sandbox(sandbox, msn_id=owner)", []),
            ("specs_for(live, sandbox_id=sandbox, msn_id=owner_msn(live, msn_id))", []),
            ("fr.namespace_for_sandbox(sandbox, **whose)", []),
            ("fr.marker_in(numbering, 'title')", []),
        ):
            with self.subTest(call=call):
                self.assertEqual([name for _line, name in settled_for_nobody(f"x = {call}\n")],
                                 left)


class TheEngine(unittest.TestCase):
    def test_it_makes_no_by_name_lookup(self) -> None:
        found = {_named(path): asked for path in _engine()
                 if (asked := lookups(path.read_text(encoding="utf-8"), BY_NAME))}
        self.assertEqual(found, {}, (
            "a verb holds a numbering it has settled (write_kernel.numbering_of): ask the "
            "registry with address_in / marker_in / markers_in / writable_fields_in, which "
            "read a numbering exactly"))

    def test_it_asks_exactly_and_the_reader_sees_where(self) -> None:
        """If the reader stopped seeing the engine's questions, the rule above would hold of
        anything. These are the files that ask, and each is seen asking."""
        asking = {_named(path) for path in _engine()
                  if lookups(path.read_text(encoding="utf-8"), EXACT)}
        self.assertEqual(asking, {"engine/documents/write.py", "engine/local_domain/notes.py",
                                  "engine/local_domain/provision.py",
                                  "engine/local_domain/write.py"})

    def test_every_numbering_it_settles_is_settled_for_an_instance(self) -> None:
        nobody = {_named(path): asked for path in _engine()
                  if (asked := settled_for_nobody(path.read_text(encoding="utf-8")))}
        self.assertEqual(nobody, {}, (
            "with no msn_id the registry answers for whoever is in scope, or for the "
            "sandbox's NAME: pass the instance the documents were loaded from "
            "(write_kernel.owner_msn), or ask write_kernel.numbering_of"))
        settling = {_named(path): count for path in _engine()
                    if (count := settles(path.read_text(encoding="utf-8")))}
        # `apps` reads an app's record types for the instance its host opened it on.
        # `local_domain/write.py` settles a fourth time since 2026-12-24: a rename reads the
        # record type of the node it renames, for the instance its documents were loaded
        # from, to retitle that record's row in the same transaction.
        self.assertEqual(settling, {"engine/apps.py": 1,
                                    "engine/documents/write.py": 1,
                                    "engine/local_domain/notes.py": 1,
                                    "engine/local_domain/write.py": 4,
                                    "engine/write_kernel.py": 1})


def _package() -> list[Path]:
    """Every module of the package that is not a test, and not the registry itself."""
    return [path for path in sorted(PACKAGE.rglob("*.py"))
            if "tests" not in path.relative_to(PACKAGE).parts and _named(path) != REGISTRY_FILE]


class TheReaderOfWhoHoldsANumbering(unittest.TestCase):
    def test_each_way_of_holding_one_is_seen(self) -> None:
        settle = "fr.namespace_for_sandbox(sandbox, msn_id=owner)"
        for source, why in (
            ("x = fr.marker(fr.FARM, 'title')\n", "the constant FARM"),
            ("x = fr.markers_for(fr.REGISTRAR, fields)\n", "the constant REGISTRAR"),
            ("from micyte.core.datum_ops.field_registry import GLYPH\nx = fr.address(GLYPH, f)\n",
             "the constant GLYPH"),
            ("x = fr.marker('registrar', 'title')\n", "the literal 'registrar'"),
            (f"x = fr.marker({settle}, 'title')\n", "the answer of namespace_for_sandbox"),
            (f"def verb():\n    ns = {settle}\n    return fr.marker(ns, 'title')\n",
             "ns, which a call that settles a numbering is assigned to"),
            (f"def verb():\n    try:\n        ns = {settle}\n    except KeyError:\n"
             "        ns = ''\n    if ns:\n        return fr.field_at(ns, a)\n",
             "ns, which a call that settles a numbering is assigned to"),
            (f"def verb():\n    ns = {settle} if msn else SANDBOX\n    return fr.fields(ns)\n",
             "ns, which a call that settles a numbering is assigned to"),
            (f"def verb():\n    if (ns := {settle}):\n        return fr.has_field(ns, f)\n",
             "ns, which a call that settles a numbering is assigned to"),
            (f"ns = {settle}\nTITLE = fr.marker(ns, 'title')\n",
             "ns, which a call that settles a numbering is assigned to"),
            (f"def verb():\n    ns = {settle}\n    return [fr.marker(ns, f) for f in fields]\n",
             "ns, which a call that settles a numbering is assigned to"),
            ("def verb():\n    ns = numbering_of(live, sandbox)\n"
             "    return fr.writable_fields(ns)\n",
             "ns, which a call that settles a numbering is assigned to"),
        ):
            with self.subTest(source=source):
                self.assertEqual([said for _line, _lookup, said in handed_a_numbering(_IMPORT + source)],
                                 [why])

    def test_a_sandbox_in_hand_and_an_exact_question_are_not_taken_for_it(self) -> None:
        settle = "fr.namespace_for_sandbox(sandbox, msn_id=owner)"
        for source in (
            "def read(sandbox):\n    return fr.marker(sandbox, 'title')\n",
            "def read(sandbox_id):\n    sandbox = as_text(sandbox_id)\n    return fr.fields(sandbox)\n",
            "x = fr.marker(fr.CORE_SANDBOX_NAME, 'title')\n",
            "x = fr.marker(SANDBOX, 'title')\n",
            "x = fr.marker('pantry', 'title')\n",
            "x = other.marker(other.FARM, 'title')\n",
            "x = fr.marker_in(fr.FARM, 'title')\n",
            f"def verb():\n    ns = {settle}\n    return fr.marker_in(ns, 'title')\n",
            # settled in ANOTHER function: this one is handed a parameter
            f"def settle():\n    ns = {settle}\n    return ns\n"
            "def read(ns):\n    return fr.marker(ns, 'title')\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(handed_a_numbering(_IMPORT + source), [])

    def test_the_fold_handed_a_numbering_by_name_is_seen(self) -> None:
        settle = "fr.namespace_for_sandbox(sandbox, msn_id=owner)"
        for source, entry in (
            ("x = ash.row_shape(raw, sandbox=fr.REGISTRAR)\n", "row_shape"),
            (f"x = row_shape(raw, sandbox={settle}, radices=r)\n", "row_shape"),
            (f"def verb():\n    ns = {settle}\n    return ash._field_name(token, sandbox=ns)\n",
             "_field_name"),
            (f"def verb():\n    ns = {settle} if sandbox else ''\n"
             "    return lambda raw: ash.row_shape(raw, sandbox=ns)\n", "row_shape"),
            ("x = ld.domain_markers(fr.FARM)\n", "domain_markers"),
            (f"def verb():\n    ns = {settle}\n    return domain_markers(ns)[0]\n", "domain_markers"),
        ):
            with self.subTest(source=source):
                self.assertEqual([name for _line, name, _why in
                                  folded_by_name_with_a_numbering(_IMPORT + source)], [entry])
        for source in (
            "def read(sandbox):\n    return ash.row_shape(raw, sandbox=sandbox)\n",
            "x = ash.row_shape(raw, sandbox='registrar')\n",
            "x = ash.row_shape(raw, sandbox=SANDBOX)\n",
            "x = ash.row_shape_in(raw, numbering=fr.REGISTRAR)\n",
            f"def verb():\n    ns = {settle}\n    return ash.row_shape_in(raw, numbering=ns)\n",
            f"def verb():\n    ns = {settle}\n    return store.read(sandbox=ns)\n",
            "def read(sandbox):\n    return ld.domain_markers(sandbox)[0]\n",
            "x = ld.domain_markers('registrar')\n",
            "x = ld.domain_markers_in(fr.FARM)\n",
            f"def verb():\n    ns = {settle}\n    return ld.domain_markers_in(ns)\n",
        ):
            with self.subTest(source=source):
                self.assertEqual(folded_by_name_with_a_numbering(_IMPORT + source), [])


class ThePackage(unittest.TestCase):
    def test_no_by_name_lookup_is_handed_a_numbering(self) -> None:
        found = {_named(path): asked for path in _package()
                 if (asked := handed_a_numbering(path.read_text(encoding="utf-8")))}
        self.assertEqual(found, {}, (
            "whoever holds a numbering asks exactly: address_in, marker_in, markers_in, "
            "writable_fields_in, field_at_in, fields_in, has_field_in, field_state_in. By name, "
            "the instance in scope answers for its SANDBOX of that name"))

    def test_the_fold_is_not_handed_a_numbering_by_name(self) -> None:
        found = {_named(path): asked for path in _package()
                 if (asked := folded_by_name_with_a_numbering(path.read_text(encoding="utf-8")))}
        self.assertEqual(found, {}, (
            "a row spelled in a settled numbering is folded in it: archetype_shape.row_shape_in "
            "and _field_name_in (numbering=); sandbox= is read by name. And a tree's two markers "
            "are asked of a settled numbering by local_domain.domain_markers_in"))

    def test_where_it_still_asks_by_name_is_listed(self) -> None:
        asking = {_named(path): len(asked) for path in _package()
                  if (asked := lookups(path.read_text(encoding="utf-8"), BY_NAME))}
        self.assertEqual(asking, ASKED_BY_NAME, (
            "a new by-name lookup: if the caller holds a numbering it asks the exact twin; if "
            "it holds a sandbox, list it here with what it holds"))

    def test_where_the_fold_is_still_asked_by_name_is_listed(self) -> None:
        folding = {_named(path): len(asked) for path in _package()
                   if (asked := folds_by_name(path.read_text(encoding="utf-8")))}
        self.assertEqual(folding, FOLDED_BY_NAME, (
            "a call of the fold's by-name door (row_shape / _field_name with sandbox=): a caller "
            "that holds a numbering folds with row_shape_in / _field_name_in; one that holds a "
            "sandbox is listed here"))
        self.assertEqual(folds_by_name(
            "a = ash.row_shape(raw, sandbox=s)\nb = _field_name(t, sandbox=s)\n"
            "c = ash.row_shape_in(raw, numbering=n)\nd = other.row_shape(raw)\n"),
            [(1, "row_shape"), (2, "_field_name")])

    def test_the_reader_sees_the_package_ask_exactly(self) -> None:
        """Were the reader blind to the package's questions, the three rules above would hold
        of anything."""
        asking = {_named(path) for path in _package()
                  if lookups(path.read_text(encoding="utf-8"), EXACT)}
        self.assertLessEqual(HANDED_A_NUMBERING, asking, "a helper is no longer seen asking")
        self.assertEqual(HANDED_A_NUMBERING & set(ASKED_BY_NAME),
                         {"core/datum_ops/archetype_shape.py", "core/datum_ops/local_domain.py"},
                         "the two that keep a by-name door beside the exact one")
        folding = {_named(path) for path in _package()
                   if "row_shape_in(" in path.read_text(encoding="utf-8")}
        self.assertIn("engine/documents/write.py", folding)

    def test_every_numbering_has_a_constant_the_reader_knows(self) -> None:
        from micyte.core.datum_ops import field_registry as fr

        self.assertEqual({name for name in NUMBERINGS if getattr(fr, name, None) in fr.FIELD_ADDRESS},
                         set(NUMBERINGS))
        self.assertEqual({getattr(fr, name) for name in NUMBERINGS}, set(fr.FIELD_ADDRESS))
        self.assertTrue(BY_NAME | EXACT <= set(dir(fr)))
        self.assertEqual({name + "_in" if name not in ("markers_for", "field_state_at") else
                          {"markers_for": "markers_in", "field_state_at": "field_state_in"}[name]
                          for name in BY_NAME}, set(EXACT), "each by-name lookup has its twin")


class TheCodecs(unittest.TestCase):
    def test_a_drawing_and_a_palette_are_spelled_in_the_numbering_their_codec_names(self) -> None:
        for path in CODECS:
            with self.subTest(codec=path.name):
                source = path.read_text(encoding="utf-8")
                self.assertEqual(lookups(source, BY_NAME), [])
                self.assertTrue(lookups(source, EXACT), "the codec no longer asks the registry")


if __name__ == "__main__":
    unittest.main()
