"""The packages this build ships, and what installing one would provision.

The marketplace is a PORT (``micyte.ports.tool_package``). ``micyte.com`` is the authority
that publishes packages; this module is the **local** source — the catalogue of what the
build in front of you already contains. A package from here installs and runs; it is not
"listed" in the marketplace sense, because the marketplace's content is what the authority
vouches for and this build vouches only for itself.

That distinction is the operator's, and it is the seam the network fetch fills later: an
``official`` source implementing :class:`ToolPackageSource` returns packages fetched from
``micyte.com``, and everything downstream — the requirement preview, the install, the
ledger — is unchanged, because it already works from the port's types rather than from
where they came from.

## A package is declared, not derived

It would be possible to synthesise one package per registered tool. That would be worse:
``handyman_erp`` is three tools and four documents that only make sense together, and a
catalogue that offered them separately would let an operator install a jobs table with no
contact list to book against. A package is a decision about what ships together, so it is
written down.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from micyte.ports.external_call_policy import DeclaredCall
from micyte.ports.tool_package import (
    SOURCE_LOCAL,
    AppSandbox,
    DocumentRequirement,
    PortDeclaration,
    PortFill,
    PortFunction,
    ScopedFeature,
    ToolPackage,
    ToolPackageError,
    ToolPackageSource,
    installable_tools,
)

from . import _archetype_lock, _registry
from ._registry import declared_writes, requirements_for


def _pinned(requirement: Any) -> Any:
    """The requirement with every document's ``archetype_hash`` filled from the lock.

    A tool names the archetype it needs; WHICH archetype — which hash — is a fact about
    the library this build was developed against, kept once in
    ``_archetypes.lock.json`` (D4). A tool that typed the hash itself would be a second
    statement of the same fact, and the `_package` docstring says what happens to those.
    A requirement that already carries a hash keeps it.
    """
    from dataclasses import replace

    from ._archetype_lock import archetype_hash

    def pin(documents: Any) -> tuple:
        return tuple(
            d if d.archetype_hash else replace(d, archetype_hash=archetype_hash(d.archetype))
            for d in documents)

    documents, documents_any = pin(requirement.documents), pin(requirement.documents_any)
    if documents == tuple(requirement.documents) and documents_any == tuple(requirement.documents_any):
        return requirement
    return replace(requirement, documents=documents, documents_any=documents_any)


def build_package(package_id: str, *, version: str, label: str, summary: str,
                  tools: tuple[str, ...], icon: str = "", **app_fields: Any) -> ToolPackage:
    """Build a package, taking `requires` and `writes` FROM THE TOOLS THEMSELVES.

    Never restated here. A package that carried its own copy of what its tools require
    would be a second statement of the same fact, free to drift from the first — the rule
    ``port_binding`` states about a binding's declared writes, and the reason
    ``_write_owners`` refuses a second declaration of one action.

    PUBLIC since 2026-10-04 (it was `_package`), because a HOST declaring a package of
    its own needs this exact derivation. A host that built a `ToolPackage` directly would
    be the second statement this function exists to prevent — and it would get the
    archetype pinning wrong too, which `_pinned` does from the lockfile.
    """
    requires_all = [_pinned(requirements_for(tool_id)) for tool_id in tools]
    writes: list = []
    for tool_id in tools:
        for write in declared_writes(tool_id):
            if write not in writes:
                writes.append(write)
    from micyte.ports.tool_package import ToolRequirement

    return ToolPackage(
        package_id=package_id, version=version, label=label, summary=summary,
        source=SOURCE_LOCAL, tools=tools, icon=icon, **app_fields,
        requires=ToolRequirement(
            sources=_unique(
                (s for r in requires_all for s in r.sources),
                key=lambda s: (s.sandbox, s.document)),
            documents=_unique(
                (d for r in requires_all for d in r.documents),
                key=lambda d: (d.name, d.archetype)),
            # A GATE concept, never provisioned, so a package does not carry one. Left out
            # rather than merged: "create one of these six" is not a decision an installer
            # may make, and a package quietly holding an any-of would invite exactly that.
            fields=_unique((f for r in requires_all for f in r.fields), key=lambda f: f),
        ),
        writes=tuple(writes),
    )


def _unique(items: Any, *, key: Any) -> tuple:
    """First-seen order, duplicates dropped.

    Deriving a package's requirements FROM ITS TOOLS is right and stays. What it means is
    that tools sharing a group constant — three of the four handyman tools reference the
    same `HANDYMAN` — contribute the same requirement three times, and concatenation kept
    every copy. Measured on the shipped package: seven document requirements for three
    documents.

    That reached the operator twice over. `unmet_requirements` filters by *not held*, so it
    dropped none of them; the install then built seven create requests and `create_document
    _rows` refused the fourth, leaving three documents created and nothing exposed. And the
    ledger printed the duplicates back: "Still needs: job_log, contacts, lcl, job_log, ...".

    Keyed on identity rather than on the object, because `why` differs between two
    declarations of one document — the ERP explains `job_log` differently from `job_manager`
    — and two spellings of the same requirement are still one requirement.
    """
    seen = set()
    out = []
    for item in items:
        token = key(item)
        if token in seen:
            continue
        seen.add(token)
        out.append(item)
    return tuple(out)


#: Packages a HOST contributes beyond the ones MiCyte itself ships.
#:
#: WHY THIS SEAM EXISTS (2026-10-04, TASK-2026-10-02-002 P4). The `grantor` package is
#: FND's application over the clients FND hosts — its own prose says "the grantor
#: application is only on the FND instance" — and until this it was declared here, in the
#: package the public cut publishes. `micyte/__init__.py` says "This package must import
#: nothing of FND's grantee services"; it did not import them, it CONTAINED them, and the
#: boundary test passed because import-cleanliness is not domain-cleanliness.
#:
#: A package cannot simply be deleted from this file and declared somewhere else, because
#: `build_package()` derives `requires` and `writes` FROM THE TOOLS THEMSELVES — so a
#: declaration whose tools are not registered in this build builds a package with empty
#: requirements, which is a silently wrong declaration rather than an absent one. The
#: declaration and its tools have to travel together, and this is where the host says so.
#:
#: Keyed by package id, so registering twice is a replacement rather than a duplicate —
#: the module that registers may be imported more than once by a test.
_HOST_PACKAGES: dict[str, Any] = {}


def register_host_package(package_id: str, builder: Any) -> None:
    """A host declares a package of its own. Called at the host's import time.

    ``builder`` is a callable returning a :class:`ToolPackage`, never a built package:
    the catalogue is built at CALL time because it reads the tool registry, and a built
    package handed in here would freeze whatever happened to be imported first — the
    exact mistake `micyte_packages`' docstring was written against.

    The builder runs when the catalogue is built, which is when something it is built from
    has changed (`_BUILT`), so it may read the tool registry and its own constants and
    nothing else; a builder that read anything more would need that input in
    `_offered_inputs`, or the catalogue would go on answering what it built before.
    """
    token = str(package_id or "").strip()
    if not token:
        raise ToolPackageError("a host package needs a package_id")
    if not callable(builder):
        raise ToolPackageError(
            f"host package {token!r} must register a BUILDER, not a built package — the "
            "catalogue reads the tool registry at call time")
    _HOST_PACKAGES[token] = builder


def host_packages() -> tuple[ToolPackage, ...]:
    """What the HOST contributes, in id order. Empty in a public build, by construction."""
    return tuple(_HOST_PACKAGES[key]() for key in sorted(_HOST_PACKAGES))


def micyte_packages() -> tuple[ToolPackage, ...]:
    """Every package MICYTE itself ships — what is locked, exported and published.

    The answer `scripts/lock_packages.py` pins and
    `fnd_app/scripts/export_micyte_package_catalog.py` writes to micyte.com. It is
    deliberately NOT what this deployment offers: a host may contribute its own
    application (see `_HOST_PACKAGES`), and locking a host's package would put a
    deployment's private business in the public package's lockfile.

    Built at call time rather than at import, because it reads the tool registry — and a
    module-level constant would freeze whatever happened to be imported first. Remembered
    on the registry it read (`_BUILT`), so a tool that registers later is in the next
    answer, and a call that finds nothing changed builds nothing.
    """
    return _built_for("micyte_packages", _shipped_inputs, _build_micyte_packages)


def _build_micyte_packages() -> tuple[ToolPackage, ...]:
    return (
        _quiar_package(),
        _brevat_package(),
        _oveure_package(),
        _enchir_package(),
        _almanac_package(),
        _taxes_package(),
        _director_package(),
        _pim_package(),
        _fnd_service_package(),
        _claude_package(),
        _published_catalogue_package(),
    )


def catalogue() -> tuple[ToolPackage, ...]:
    """Every package THIS DEPLOYMENT offers: MiCyte's own, plus the host's.

    The answer every surface, installer and gate wants — "what can be installed here" —
    which is why this keeps the name its thirty-odd callers already use. The narrower
    question, "what does MiCyte ship", is `micyte_packages()`, and only two callers ask
    it: the lock and the public exporter.

    Remembered on what it is built from (`_BUILT`): a package a host registers, registers
    again at a new version, or removes is in the next answer.
    """
    return _built_for("catalogue", _offered_inputs, _build_catalogue)


def _build_catalogue() -> tuple[ToolPackage, ...]:
    packages = micyte_packages() + host_packages()
    _check_lineage(packages)
    return packages


#: What `micyte_packages()` and `catalogue()` last built, and what they built it from:
#: ``name -> (inputs, packages)``, one entry each (side-2026-11-03-0061).
#:
#: MEASURED 2026-11-03 at the live config's shape: one warm client PIM Home render built
#: the catalogue 15 times, with 120 `build_package` calls: twelve for the binding readers'
#: installed extensions, two for the rail's known gadgets, one for the gadget gallery.
#: Nothing it reads had changed between any two of them.
#:
#: KEYED ON WHAT A BUILD READS THAT A RUNNING PROCESS CAN CHANGE (`_shipped_inputs`,
#: `_offered_inputs`), and never on who asked: nothing in the key names an asker, so every
#: instance a portal serves gets the one answer. Everything else a builder reads is the
#: BUILD (its own literals, the port modules' operation constants, `OVEURE_PROVIDERS`, the
#: port register), and a code change is a new process.
#:
#: What an instance has INSTALLED is not an input. An install, an update or an uninstall
#: writes ``installed_packages`` in that instance's ``config.json``, which its readers
#: (`port_bindings._installed_extensions`) read on every call, after taking this answer.
#:
#: The answer is shared by every caller, which is safe: a tuple of frozen packages. One
#: entry per name and no eviction, so no lock: an entry is replaced in one assignment, and
#: two callers that miss at once each build and store an answer for the inputs they read.
_BUILT: dict[str, tuple[tuple[Any, ...], tuple[ToolPackage, ...]]] = {}


def _shipped_inputs() -> tuple[Any, ...]:
    """What `micyte_packages()` reads that a running process can change.

    * The tool REGISTRY's entries. `build_package` takes each package's ``requires`` and
      ``writes`` from the tools it names, looked up in ``TOOL_REGISTRY`` as it runs. A
      tool joins when its module is imported; a test takes one out of the dict directly,
      with no `register()` call anything could count. So the entries, not a counter.
    * The archetype LOCK's mapping, which `_pinned` fills each document requirement's
      hash from. Read once and held by ``_archetype_lock.lock`` until its cache is cleared.

    Compared item by item, by identity first, so a hit costs one tuple of the registry's
    items.
    """
    return (tuple(_registry.TOOL_REGISTRY.items()), _archetype_lock.lock())


def _offered_inputs() -> tuple[Any, ...]:
    """What `catalogue()` reads that a running process can change: MiCyte's inputs, and the
    host's BUILDERS by package id, which a host registers at its import time and a test
    registers, replaces or removes. A builder is called on a miss; the four a host
    registers today read the registry and their own constants, and one that read anything
    else would need that input here."""
    return (_shipped_inputs(), tuple(sorted(_HOST_PACKAGES.items())))


def _built_for(name: str, inputs: Callable[[], tuple[Any, ...]],
               build: Callable[[], tuple[ToolPackage, ...]]) -> tuple[ToolPackage, ...]:
    """``build()``, or what it answered the last time ``inputs()`` read the same.

    A build is remembered only when the inputs read after it equal those read before it.
    A tool or a host package that registers while a build runs leaves an answer built
    from some of the registry before the change and some after: the answer for neither,
    and kept under the inputs read first, it would be answered again whenever the registry
    was put back as it was.
    """
    key = inputs()
    held = _BUILT.get(name)
    if held is not None and held[0] == key:
        return held[1]
    built = build()
    if inputs() == key:
        _BUILT[name] = (key, built)
    return built


def _check_lineage(packages: tuple[ToolPackage, ...]) -> None:
    """A descendant names a core THIS catalogue holds, and that core is no descendant.

    One hop, by rule: the marketplace draws a descendant under its core, and a chain would
    put a card under a card under a card with nothing on screen saying where it ends.
    """
    by_id = {p.package_id: p for p in packages}
    for p in packages:
        core = p.descends_from
        if not core:
            continue
        if core not in by_id:
            raise ToolPackageError(
                f"package {p.package_id!r} descends from {core!r}, which this catalogue "
                "does not hold")
        if by_id[core].descends_from:
            raise ToolPackageError(
                f"package {p.package_id!r} descends from {core!r}, itself a descendant of "
                f"{by_id[core].descends_from!r}; lineage is one hop")


# --------------------------------------------------------------------------- #
# Extensions — packages that FILL a port rather than employ one
# --------------------------------------------------------------------------- #
#: The dotted path the host imports to fill `email_provider` with FND's own service.
#: Stated once, here, because an operator selecting an extension must never be in a
#: position to type an import path.
_FND_SERVICE_EMAIL_ADAPTER = (
    "fnd_app.packages.grantee_services.fnd_service.email.FndEmailAdapter"
)

#: The same, for `site_hosting`. A SECOND adapter on ONE extension: FND is the
#: intermediary for both the mail and the served tree, so the two fills carry the same
#: `service` token and an operator binding either is binding FND-as-intermediary.
_FND_SERVICE_SITE_ADAPTER = (
    "fnd_app.packages.grantee_services.fnd_service.site.FndSiteAdapter"
)

#: The external-call SERVICE token grants name for FND-as-intermediary. Deliberately NOT
#: `aws_ses`: FND relaying a client's mail and a client holding SES keys are the same port
#: filled two ways and are not the same disclosure, so one grant must never be the other.
FND_SERVICE = "fnd_service"


def _extension(package_id: str, *, version: str, label: str, summary: str,
               port_fills: tuple[PortFill, ...], icon: str = "") -> ToolPackage:
    """An extension: a package that installs no tools and fills a port.

    Built directly rather than through `_package`, which derives `requires` and `writes`
    FROM the tools — an extension has none, so that derivation would read an empty tuple
    and the helper's whole purpose would be doing nothing. A separate constructor also
    keeps the two kinds visibly different in this file, which is the point of the shelf.
    """
    return ToolPackage(
        package_id=package_id, version=version, label=label, summary=summary,
        source=SOURCE_LOCAL, tools=(), icon=icon, port_fills=port_fills,
    )


def _fnd_service_package() -> ToolPackage:
    """FND Service — the intermediary, and the program's first extension.

    The operator's depiction: FND holds the accounts (the AWS account, and later the
    analytics and payment wiring), a client instance holds none of them, and the seam
    between the two is a port an instance SELECTS rather than a route FND wrote for one
    purpose. This package is that seam's first filling.

    TWO fills. Email came first; `site_hosting` joined it 2026-08-26 when client
    authoring arrived, and it belongs on the SAME extension because it is the same
    intermediary: FND holds the mail account and FND serves the tree, and an instance
    holds neither. `sms_provider` is NOT a third fill here, and after 2026-10-27 that is a
    different decision than it was: SMS now HAS a fill
    (`fnd_app/instances/_shared/grantor/sms_fill.py`), as a HOST package. The reason is the
    one `paypal_fill` and `stripe_fill` give — a message sent at FND's cost is FND's own
    account, and an extension in the public catalogue would offer every instance in the
    world a way to spend it. The intermediary pattern is the same; the catalogue it
    belongs in is not.

    SIXTEEN functions, and the number is not an ambition — it is the two adapters' own
    authorized method lists, said out loud. Until 2026-08-29 this manifest declared SEVEN
    while `fnd_service/email.py` and `fnd_service/site.py` called `self._authorize(...)`
    for sixteen: the six mailbox-administration operations, and `analytics.read`,
    `content.replace` and `asset.upload`, were added to the code and granted BY HAND in
    `external_call_grants`, and were never written down here.

    That cost more than tidiness. `check_fnd_service_grants` — the tool whose entire job
    is telling an operator what to grant — asks a fill what it performs, so nine live,
    already-granted operations were invisible to it and an operator relying on it would
    never have learned they existed. An extension that under-declares its own adapter
    makes the permission surface lie by omission, which is the one failure the
    declare-then-bind-then-grant split exists to prevent.

    The paragraph this replaces said site hosting's three were "a PARTIAL fill and that
    is the point", because `content.replace` and `asset.upload` belonged to an iframe
    editor with a posture of its own. That was true when it was written and stopped being
    true on 2026-08-29, when `grant_site_content_editing.py` permitted both on every
    client's site binding and PIM's Site tab grew the controls that reach them. A
    declaration describes what something PERFORMS, so it may only be widened in that
    direction: what made this safe was a form posting to both, not a plan to build one.
    A fill may still honestly be partial — the rule stands — but this one no longer is,
    and `sms_provider` stopped being the live example of it on 2026-10-27, when SNS filled
    it with the one operation the port names.

    ORDER IS LOAD-BEARING, so the two lists are sorted rather than appended to.
    `check_fnd_service_grants --print-grant` emits `operations` in declaration order and
    tells the operator to TRIM it, because "the ones that SEND are last on purpose". Each
    fill therefore reads: the READS first, then the writes that stay inside the client's
    own arrangements, then the ones that put words or bytes in front of somebody else.
    Cut the tail off either printed list and what remains is always the narrower grant;
    appending a new function without asking that question would silently make the advice
    wrong.
    """
    from micyte.ports.email_provider import (
        OPERATION_ALIAS_CREATE,
        OPERATION_ALIAS_LIST,
        OPERATION_ALIAS_REMOVE,
        OPERATION_FORWARDING_SET,
        OPERATION_HELD_DELIVER,
        OPERATION_IDENTITY_REMIND,
        OPERATION_IDENTITY_VERIFY_REQUEST,
        OPERATION_MAILBOX_LIST,
        OPERATION_MESSAGE_FETCH,
        OPERATION_MESSAGE_FORWARD,
        OPERATION_MESSAGE_SEND,
    )
    from micyte.ports.site_hosting import (
        OPERATION_ANALYTICS_READ,
        OPERATION_ARTICLE_PUBLISH,
        OPERATION_ARTICLE_RETIRE,
        OPERATION_ARTICLE_SEND,
        OPERATION_ASSET_SWAP,
        OPERATION_ASSET_UPLOAD,
        OPERATION_CONTACT_SET_SUBSCRIPTION,
        OPERATION_CONTENT_REPLACE,
        OPERATION_PAGE_LIST,
        OPERATION_PROFILE_EDIT,
        OPERATION_PROJECT_EXPORT,
    )

    return _extension(
        "fnd_service",
        # 1.2.0 for the nine functions this build declares that 1.1.0 did not. The
        # adapters did not change; what changed is that the manifest now says what they
        # do. An instance's `installed_packages` record still reads an older number and
        # that is CORRECT — the record is the audit fact of what an operator agreed to,
        # and the declaration is read from the catalogue (`_installed_declarations`).
        # 1.3.0 (2026-08-31): `asset.swap`. A declaration describes what something
        # PERFORMS and may only be widened in that direction — what makes this honest is
        # `FndSiteAdapter.swap_asset`, landing in the same commit.
        # 1.4.0 (2026-09-10): `profile.edit`, same rule — `FndSiteAdapter.edit_profile`
        # lands with it, for Enchir's project editor.
        # 1.5.0 (2026-09-11): `project.export` — `FndSiteAdapter.export_project`: a
        # project DOCUMENT's view written beside the site, the profile derived from it.
        # 1.6.0 (2026-09-13): `article.send` — `FndSiteAdapter.send_article`. The same
        # widening rule, on the one function of this port that leaves the building: an
        # operator who has already granted publishing is NOT thereby granting the mail,
        # because a version bump does not re-grant anything — the record of what they
        # agreed to is what `installed_packages` holds, and this has to be chosen.
        # 1.7.0 (2026-10-06): `contact.set_subscription` — one reader on or off a site's
        # list, through the runtime's one subscription writer.
        # 1.8.0 (2026-10-19): `held.deliver` — a held message released to the inbox its
        # own mailbox forwards to; the narrower operation PIM employs in place of
        # `message.forward`.
        # 1.8.1 (2026-12-10): three functions' descriptions name Client Portal, as the
        # application that was PIM is called now. No function was added, removed or
        # widened, so there is nothing new to grant; the descriptions are declared, so the
        # digest moved with the word.
        version="1.8.1",
        label="FND Service",
        summary=(
            "Connect this instance to what FND already runs for it: the mail — read "
            "what arrived, administer the addresses on its domains, answer from one of "
            "them, or hand a message to a person — and the served site, where pages can "
            "be read and edited, writing published, sent to the people who subscribed, "
            "or taken down, assets uploaded, and "
            "the month's traffic counted. FND holds the accounts; this instance holds "
            "no credential."
        ),
        icon="fnd_service",
        port_fills=(
            PortFill(
                port_id="email_provider",
                adapter_id=_FND_SERVICE_EMAIL_ADAPTER,
                service=FND_SERVICE,
                why=(
                    "FND already receives and sends this domain's mail, and holds the "
                    "addresses it is received at. Selecting this lets the instance work "
                    "with both directly instead of a person copying it across."
                ),
                functions=(
                    # ---- the READS: what exists, and what it says.
                    PortFunction(
                        operation=OPERATION_MAILBOX_LIST,
                        why="See what has arrived. Discloses who wrote, and when.",
                    ),
                    PortFunction(
                        operation=OPERATION_MESSAGE_FETCH,
                        why="Open one message. Discloses what they said.",
                    ),
                    PortFunction(
                        operation=OPERATION_ALIAS_LIST,
                        why=(
                            "See which addresses exist on this client's domains, where "
                            "each hands its mail on to, and how far each has got "
                            "through send-as confirmation. Discloses the shape of "
                            "somebody's mail and none of its contents. Withhold it and "
                            "Client Portal's Email tab has nothing to draw."
                        ),
                    ),
                    # ---- ADMINISTRATION: changes the client's own arrangements, and
                    # puts nothing in front of anybody else.
                    PortFunction(
                        operation=OPERATION_ALIAS_CREATE,
                        why=(
                            "Bring a new address into existence on a domain this client "
                            "owns. Withhold it and minting addresses stays the "
                            "operator's job, which is where it was before Client Portal."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_ALIAS_REMOVE,
                        why=(
                            "Take an address away. Separate from creating one because "
                            "an address that has been given out is on somebody's "
                            "letterhead, and removing it loses the mail already "
                            "addressed to it."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_FORWARDING_SET,
                        why=(
                            "Change where an existing address hands its mail on to. The "
                            "change a client asks for most often, and the one that "
                            "silently redirects correspondence when it is wrong — so it "
                            "is refusable on its own rather than folded into "
                            "`alias.create`."
                        ),
                    ),
                    # ---- the ones that reach a STRANGER. Last, so that trimming the
                    # printed grant from the end always narrows it.
                    PortFunction(
                        operation=OPERATION_MESSAGE_SEND,
                        why=(
                            "Send from this address, to whoever the caller names. The "
                            "only function a stranger ever sees."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_MESSAGE_FORWARD,
                        why=(
                            "Hand a message to an address configured in advance. "
                            "Separate from sending because handing work to the owner "
                            "and writing to anyone are different permissions."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_HELD_DELIVER,
                        why=(
                            "Deliver a message the forwarder withheld to the inbox its "
                            "own mailbox already forwards to. Narrower than forwarding: "
                            "only a held message, only to the address's own destination, "
                            "only as the mailbox it was for. The one way a client's app "
                            "releases its own held mail (2026-10-19)."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_IDENTITY_VERIFY_REQUEST,
                        why=(
                            "Send the setup handoff to the personal address behind a "
                            "mailbox, so its owner can confirm they may send AS the "
                            "domained one. It SENDS MAIL to a person, which is why it "
                            "sits here rather than beside `alias.create`. Withhold it "
                            "and addresses can be made but never sent from."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_IDENTITY_REMIND,
                        why=(
                            "Nudge an owner who has not finished confirming. Also sends "
                            "mail, and separately refusable: an operator may want the "
                            "one-time handoff without a reminder cadence."
                        ),
                    ),
                ),
            ),
            PortFill(
                port_id="site_hosting",
                adapter_id=_FND_SERVICE_SITE_ADAPTER,
                service=FND_SERVICE,
                why=(
                    "FND already serves this domain's site and counts what visits it. "
                    "Selecting this lets the instance read, edit and publish to it "
                    "instead of an operator typing it into a dashboard on their behalf."
                ),
                functions=(
                    # ---- the READS.
                    PortFunction(
                        operation=OPERATION_PAGE_LIST,
                        why=(
                            "See which pages the site has and which pieces it carries. "
                            "Discloses the shape of somebody's site and nothing else."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_ANALYTICS_READ,
                        why=(
                            "A month of the site's traffic, counted. The only function "
                            "here that touches nobody's words and the only one an "
                            "unattended routine performs, so it is what an operator "
                            "grants a nightly refresh while every write below stays "
                            "withheld."
                        ),
                    ),
                    # ---- writes that CHANGE OR REMOVE what is already published.
                    PortFunction(
                        operation=OPERATION_CONTENT_REPLACE,
                        why=(
                            "Apply one {old, new} pair to the site's source: change the "
                            "words a stranger reads on a page that already exists. "
                            "Withhold it and a client can look at their own site and "
                            "not fix a typo in it."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_ARTICLE_RETIRE,
                        why=(
                            "Take one down. Separate from publishing because a mistaken "
                            "publish is embarrassing and a mistaken retire loses work, "
                            "and an operator may well permit one and not the other."
                        ),
                    ),
                    # ---- writes that put something NEW at a public address.
                    PortFunction(
                        operation=OPERATION_ARTICLE_PUBLISH,
                        why=(
                            "Put a piece of writing on the public internet under this "
                            "client's name, at a new address, with a tile pointing at "
                            "it. The function a stranger reads."
                        ),
                    ),
                    # ---- the write that leaves this building entirely.
                    PortFunction(
                        operation=OPERATION_ARTICLE_SEND,
                        why=(
                            "Put the same piece of writing in the inboxes of the people "
                            "who subscribed to this site. THE ONE FUNCTION HERE THAT "
                            "CANNOT BE UNDONE: a publish can be taken back down in a "
                            "minute and a send cannot be taken back at all. Withhold it "
                            "and the client writes for the web exactly as before; grant "
                            "it and they can mail everyone on their list without asking "
                            "anybody. The surface states the count before it sends."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_ASSET_SWAP,
                        why=(
                            "Point a picture on a page at a different file the site "
                            "already has. Its own permission because its fence is its "
                            "own: the target must be in the site's gallery, where a "
                            "content replacement could point an <img> anywhere. The "
                            "store has refused an off-gallery target since the legacy "
                            "design tab, and nothing could reach that check until this."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_ASSET_UPLOAD,
                        why=(
                            "Put new bytes at a public URL. Deliberately not the same "
                            "permission as replacing a word: an edit changes what the "
                            "site SAYS, an upload changes what it SERVES, and the "
                            "second is how a site comes to host a file nobody reviewed."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_PROFILE_EDIT,
                        why=(
                            "Rewrite a profile the pages are generated from — which "
                            "photograph stands for a project, the order and hiding of "
                            "the rest, its short and long description — and rebuild "
                            "them. Its own permission because one save reaches several "
                            "pages at once and can take a photograph off the site "
                            "without deleting it; every ref is fenced to the "
                            "profile's own gallery."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_CONTACT_SET_SUBSCRIPTION,
                        why=(
                            "Put one reader on this site's newsletter list, or take one "
                            "off, by hand — through the newsletter runtime's one "
                            "subscription writer, so a toggle from Client Portal and a click on an "
                            "unsubscribe link leave the same shape. Refuses an address the "
                            "roster does not hold: a toggle is not a signup."
                        ),
                    ),
                    PortFunction(
                        operation=OPERATION_PROJECT_EXPORT,
                        why=(
                            "Write a project document's view beside the site's assets, "
                            "land any picture the site's pool lacks, and derive the "
                            "profile the pages are generated from — the instance's "
                            "books become the source and the leaflet a copy. Its own "
                            "permission because it lands files and rewrites a profile "
                            "in one act."
                        ),
                    ),
                ),
            ),
        ),
    )


def _claude_package() -> ToolPackage:
    """Claude — the `ai_provider` fill, and why the AI adapters became an extension.

    The adapter itself is not new; it has shipped since the Oveure phase and the ask relay
    already calls it. What was missing is the SAYING so: nothing declared that a thing
    existed which could fill `ai_provider`, so the Ports surface could show the port as
    declared-and-unfilled and offer no way to fill it.

    The key keeps its existing home (`private/utilities/tools/ai/<provider>.json`). An
    extension declares what it can do and what a call would disclose; where the credential
    lives is the host's decision and moving it would be a migration wearing a
    marketplace's clothes.
    """
    from micyte.ports.ai_provider import OPERATION_MESSAGES_CREATE

    return _extension(
        "claude",
        version="1.0.0",
        label="Claude",
        summary=(
            "Send text to Anthropic's models and read the reply. The key is yours and "
            "stays on this instance; what the call discloses is the text itself."
        ),
        icon="claude",
        port_fills=(
            PortFill(
                port_id="ai_provider",
                adapter_id="fnd_app.packages.peripherals.ai.anthropic_messages.AnthropicMessagesAdapter",
                # The SERVICE is the provider here, deliberately: a grant over Anthropic
                # is never a grant over OpenAI, which is why there is no umbrella "ai".
                service="anthropic",
                why=(
                    "A draft goes to the model and the reply comes back unsaved. "
                    "Writing it down stays a person's own act."
                ),
                functions=(
                    PortFunction(
                        operation=OPERATION_MESSAGES_CREATE,
                        why=(
                            "Send the turns and pay for the answer. What it discloses "
                            "is whatever text was in them."
                        ),
                    ),
                ),
            ),
        ),
    )


def _published_catalogue_package() -> ToolPackage:
    """Published catalogue — the first fill of ``package_source``, and the thinnest one.

    What it closes. The marketplace pull has worked since ``c040ae47``, and the thing it
    lacked was a seam: the address lived in a ``private/config.json`` key and the act was
    granted on the ``instance_network`` binding — the same seam every other
    instance-to-instance call uses. So "let this instance pull a catalogue" could not be
    permitted on its own, and the Ports surface, whose whole job is to show what an
    instance reaches out to, did not list the marketplace at all.

    It installs NO TOOLS, and that is something it SAYS rather than something a reader
    concludes from an empty tuple. An extension is "what will this connect for me"; an
    app is "what will this show me"; a package may honestly be both and this one is not.

    THE FILL IS THIN ON PURPOSE. A package source names an address; the host's transport
    performs the pull, because it is the transport that calls ``authorize`` first and does
    not catch it. Phase 3's github fill will differ from this one in the address it
    returns and in nothing else, which is what makes it a second fill of one seam rather
    than a second implementation of the whole job.

    Yes, the extension that fetches the catalogue is itself listed in a catalogue. It
    ships with the build, so there is no bootstrap to resolve — an instance always has
    this one before it can have any other.
    """
    from micyte.ports.package_source import OPERATION_PACKAGES_PULL

    return _extension(
        "published_catalogue",
        version="1.0.0",
        label="Published catalogue",
        summary=(
            "Read the package catalogue a publisher serves — micyte.com's, or a "
            "repository's — instead of only what this build happens to ship. Pull-only: "
            "the instance asks, and nothing is ever pushed to it."
        ),
        icon="marketplace",
        port_fills=(
            PortFill(
                port_id="package_source",
                adapter_id=(
                    "fnd_app.packages.peripherals.packages.published_catalogue"
                    ".PublishedCatalogueSource"
                ),
                # The SERVICE names this extension, not the port and not a vendor. FND
                # relaying a catalogue and a repository serving one fill the same seam
                # and are not the same disclosure, so they must not share a grant.
                service="published_catalogue",
                why=(
                    "The instance reads what a publisher offers rather than only what "
                    "it was built with. Selecting it connects nothing by itself: the "
                    "pull refuses until a grant names it."
                ),
                functions=(
                    PortFunction(
                        operation=OPERATION_PACKAGES_PULL,
                        why=(
                            "Ask the publisher for its manifest. Discloses that this "
                            "instance exists, which build it runs, and that it is "
                            "looking for packages."
                        ),
                    ),
                ),
            ),
        ),
    )


def _pim_package() -> ToolPackage:
    """PIM — Personal Information Manager. The CLIENT's app, on the client's instance.

    The operator's depiction, and the correction it makes to an easy misreading: the
    CHANNEL is where an alias manages the services they pay for and collects the API keys
    for them; the Use button binds a key to one of THEIR ports; and "thereafter the
    relationship a client has with their provider services is entirely facilitated through
    a new sandbox and application called PIM".

    So this is not the operator looking at a client. It is the client's own instance
    holding its own records, reaching FND's services through ports its own key permits —
    "enabled and permitted to use the ports like FND Domain port or FND payment hub".

    That is also why it does not contradict `grantee_dashboards_not_portals`. That rule
    governs surfaces on the FND portal that a grantee logs in to. A client with their own
    msn, their own portal and their own sandboxes is not that case: the data is theirs and
    it lives in their store, which is the isolation the operator asked for in the words
    "the sandbox isolated location".

    ## What it keeps, and where the data comes from

    Datum record documents in its own sandbox — analytics, contacts signed up from the
    website, newsletter drafts for subscribed contacts — updated from the FND module
    through a port, and read back as tables. Email is the same shape: AWS's view of an
    instance's users and their verification stages, fetched with the key and kept as
    records rather than proxied live.

    ## Why it declares a port and no tools for most of its tabs

    The port is the POINT: without one, PIM is a sandbox with nothing to fill it. It is
    declared and NOT bound — binding is the operator's act on Ports, with the grant a
    separate act after that, exactly as oveure's AI seam ships.

    The tabs are the honest part, and what that sentence means changed on 2026-08-29
    without this prose or the summary beside it being corrected — the drift this very
    class of comment exists to stop, caught 2026-10-03.

    What was true when it was written: Analytics, Contacts, Newsletters and Email had no
    tool behind them, and a package listing a tab that cannot open is the gear the glyph
    library rejected, one layer up.

    What is true now: `pim_overview` builds those tabs ITSELF, from the seam rather than
    from a second registered tool, and `_TABS` gates each on what the sandbox holds and
    what the port answers — Analytics and Email require `site_hosting` and
    `email_provider` respectively, and a tab whose seam is unbound renders the reason
    instead of an empty table. So the package still declares two tools and still offers
    no tab that cannot open; the tabs it offers are simply more than two, because a tab
    is a pane and a pane need not be a tool. It also PROVISIONS a `contacts` document, which
    quiar's `contacts_manager` opens on although this package does not declare that tool —
    a package decides what is provisioned, while `applies_to_archetype` decides what
    opens.

    (Until 2026-08-24 this paragraph asserted that two of those tabs were already
    served — a survivor of the FIRST draft, which tried to borrow another lineage's
    contacts tool and the Compendium's artifacts shelf before `packages_by_tool`'s
    one-lineage rule made that impossible. The comment on `tools` below explains why
    the borrow was dropped; this prose was never updated to match, so it presented two
    of the four real tabs as done while the summary and the tuple both said zero were.
    Prose that disagrees with the tuple beside it is read first and believed longest.
    `TheDepictionMatchesTheDeclaration` in test_pim_package.py now checks the three
    against each other.)

    NOTHING HERE TOUCHES THE EXISTING DASHBOARD, or any mail or website behaviour. The
    operator has asked for the old dashboard to remain until they say the cutover is
    ready, and this package binds nothing, grants nothing and sends nothing.
    """
    return build_package(
        "pim",
        # 0.2.0 (2026-10-06): Authoring is a gallery of versions, and declares
        # `contact.set_subscription` for its Contacts view. 0.3.0 (2026-10-07): declares
        # `article.send`, which it had offered undeclared since 2026-09-13. 0.4.0
        # (2026-10-19): Email > Held, and `held.deliver` declared for the one act it
        # performs — delivering a held message to the client's own inbox. NOT
        # `message.forward`: the lineage tests keep PIM off both forwarding verbs.
        # 0.5.0 (2026-10-31): the donations book — PIM declares a second document.
        # 0.5.1 (2026-10-31, same day): 0.5.0 also declared a WRITE on `pim_overview`,
        # which the architecture suite refused — a writer is never listed as a
        # derivation, and this hub only READS the book. The declaration came out, the
        # digest moved with it, and `lock_packages.py` refuses a changed digest under an
        # unchanged version. That refusal is the rule working, not an obstacle: 0.5.0
        # had already reached the published catalogue, so the correction gets a version
        # an instance can compare rather than a silent edit under the old one.
        # 0.5.2 (2026-12-06): the tab "Resources" is "Files" (the owner's design handoff:
        # "four nouns for stored things"), and the summary below, which names the tabs,
        # says so. Nothing declared changed and the digest is the same; the PUBLISHED
        # declaration carries the summary, so the changed words get a version an instance
        # can compare rather than an edit under 0.5.1.
        # 0.5.3 (2026-12-06): four heads. The owner: "Design, Files, and Analytics are all
        # tabs under Website, then the order will be; Home, Website, Email, Payment." The
        # tabs and their ids are the same; the strip groups them, and the summary, which
        # names the tabs, says how. Nothing declared changed.
        # 0.5.4 (2026-12-10): the application is called Client Portal. The owner, with the
        # pictures of the pages as he wants them: "Rename PIM to be called 'Client Portal'".
        # The LABEL changed and the sentences that named it; the id is still `pim`, and so
        # are its sandbox, its hub (`pim_overview`) and every tab id, which is why this
        # module, its comments and its tests still say PIM of the code. Its sandbox's
        # declared reason names the application, so the digest moved with the word.
        version="0.5.4",
        label="Client Portal",
        summary=(
            "The client's own record of their provider-service relationship, held as "
            "datum documents in an isolated sandbox and fed through the ports their own "
            "service key permits. Four tabs: Home says what the client pays and what their "
            "site and records occupy against the plan; Website holds Design and Authoring "
            "(their site and the writing published to it), Files, Analytics and Domain; "
            "Email is their addresses; Payment holds what their site takes and Donations, "
            "the book of gifts given through it, drawn when the instance keeps one. Each "
            "lights when the seam that feeds it is bound and says why when it is not."
        ),
        # ITS OWN tool, and only its own. The first draft borrowed `contacts_manager`
        # from quiar and `artifacts` from the Compendium's shelf. Both were wrong:
        # `packages_by_tool` raises on a shared claim because a tool belongs to exactly one
        # lineage, and the contract refuses a hub that "is not among the package's tools —
        # an app's hub is one of the things it installs, not a reference to somebody
        # else's". Semantically wrong too: quiar's contacts are a CRM's, PIM's are people
        # who signed up on a website. Same word, different record.
        tools=("pim_overview", "pim_design"),
        # A symbol the sprite carries (icon_sprite.SYMBOLS). It said `folder` until
        # 2026-10-07 — no such leaflet — and the gallery and rail drew the generic box.
        icon="pim",
        hub_tool="pim_overview",
        app_sandbox=AppSandbox(
            # The one record kind PIM can honestly OPEN today. This package does not
            # declare `contacts_manager` and cannot — it is quiar's, and a tool belongs to
            # exactly one lineage. It does not need to: a package does not decide what
            # OPENS, `applies_to_archetype` does, and that tool applies to
            # `natural_entity_profile`. So this needs the DOCUMENT and no new tool.
            #
            # The other three kinds `pim_overview` names have no archetype decided yet, and
            # the home tab now says so in those words rather than reporting them as
            # "waiting on the seam" — which was true, and was not the reason they cannot be
            # opened. Binding a port would not change it.
            documents=(
                DocumentRequirement(
                    name="contacts", archetype="natural_entity_profile",
                    why="people who signed up on the client's website — the client's own "
                        "record of them, in their own sandbox. NOT quiar's CRM contacts: "
                        "same archetype, different record"),
                # THE GIFT BOOK (2026-10-31). The operator: "PIM is mostly where I'd like
                # any website information to be handled from and to the website. So
                # newsletter signups, donations, these all can add to a contact list."
                # A gift arriving on the client's site is a PIM event, so the book that
                # records it is PIM's. It is deliberately NOT on the instance floor (a
                # farm takes no donations) and NOT on Brevat (that is the produce app's
                # trade); a money book lives in the sandbox of the app that declares it,
                # which is what `brevat` and `grantor` already do with theirs.
                DocumentRequirement(
                    name="donations", archetype="invoice",
                    why="gifts given to this instance through its own website — "
                        "invoice-SHAPED, because a gift is the same cells as a sale and "
                        "a different direction, and the DOCUMENT is the direction"),
            ),
            # INHERIT — the one thing about PIM decided before it was designed. Oveure
            # shipped a static "system", the namespace of exactly ONE instance's core
            # anchor (FND's) and, then, one with no lcl-node vocabulary, so its Domain tab
            # could never have minted on a farm or a client instance. A PIM sandbox is copied
            # from the instance's own core anchor the same way, so the same token would be
            # wrong in the same way — and PIM is meant to run on CLIENT instances, which
            # is precisely where that token fails.
            namespace="",
            why=(
                "a Client Portal sandbox's anchor is copied verbatim from the instance's own core "
                "anchor, so its namespace is INHERITED and resolved at install — never "
                "stated as a token that could disagree with the copy"
            ),
        ),
        port_declarations=(
            PortDeclaration(
                port_id="email_provider",
                why=(
                    "the FND module seam: an instance's own mail, and AWS's view of its "
                    "users and their verification stages, fetched with the service key "
                    "the channel minted and kept as records. DECLARED, not bound — "
                    "binding is the operator's act on Ports and the grant a separate one "
                    "after it, so this ships able to do nothing"
                ),
                # OPERATIONS, not calls: PIM employs "list what arrived" and "open one",
                # and WHICH extension carries that — FND relaying it, or a direct SES
                # adapter — is the operator's choice on Ports, made after this manifest
                # was written. Naming a vendor here would pin PIM to one extension and
                # quietly stop matching the moment somebody chose another.
                #
                # READ ONLY at first, deliberately. The operator's words: "I don't yet
                # want to mess up anyone's emails or websites." `message.send` and
                # `message.forward` are the two operations that put words outside the
                # box, and PIM employed neither — so there was no grant an operator could
                # write, however generous, that would let this app send anything.
                #
                # `held.deliver` joined 2026-10-19, for ONE act: Email > Held lists the
                # messages the client's own spam settings kept back, and "Deliver to my
                # inbox" hands one to the destination that client's own address already
                # forwards to — the same inbox the forwarder would have reached. It is a
                # NARROWER operation than `message.forward`, not a use of it: only a
                # message a forwarder marker names, only to the mailbox's own forward-to
                # (`require_forward_target` holds it to the credential's allowlist), only
                # as the mailbox it was addressed to. `message.send` and `message.forward`
                # — a message to anyone, a forward of anything — stay off, and still no
                # grant can reach either.
                # `alias.list` joined 2026-08-28 — a READ of which addresses exist on
                # this instance's domain, where each forwards, and how far each has got
                # through send-as confirmation. PIM's Email tab is what replaces the
                # legacy dashboard's, and that tab is a list of addresses.
                #
                # THREE administrative writes joined 2026-09-10, on the operator's
                # decision: "the email tab should be properly configured for a user to
                # edit emails or re run the verifications to be sent for authorization".
                # `forwarding.set` (where their own address hands mail on),
                # `identity.verify_request` (re-send the send-as setup email) and
                # `identity.remind` (nudge its owner). Each is a separate grant, and the
                # two that SEND are confirmed by typing the address. `alias.create` and
                # `alias.remove` stay off — they change what exists on a domain FND
                # answers for, and remain the operator's — as does `message.send`, for
                # the reason above.
                operations=("mailbox.list", "message.fetch", "alias.list",
                            "forwarding.set", "identity.verify_request", "identity.remind",
                            "held.deliver"),
            ),
            PortDeclaration(
                port_id="site_hosting",
                why=(
                    "the client's own site: which pages it has, and the writing they "
                    "publish to it. DECLARED, not bound — the operator selects an "
                    "extension on Ports and writes the grant afterwards, so this ships "
                    "able to do nothing"
                ),
                # OPERATIONS, not calls: WHICH extension serves the tree — FND's own
                # host, a hosted CMS, an object store — is the operator's later choice.
                #
                # ADDED 2026-08-26, and this manifest previously recorded the opposite:
                # "no declaration means no path to a live site exists, which is the
                # read-only constraint holding until the operator confirms the cutover."
                # That was true and it was superseded by an explicit request for client
                # authoring. The path now exists and is still shut: declaring is not
                # binding, and binding is not granting.
                # `analytics.read` joined 2026-08-28. It is the only one here that
                # touches nobody's words — it counts what already happened — and the only
                # one an unattended routine performs, so an operator can grant the
                # nightly refresh exactly this and leave the other three withheld.
                # `content.replace` and `asset.upload` joined 2026-08-29. They were
                # withheld on 2026-08-26 under "I don't yet want to mess up anyone's
                # emails or websites"; the operator then asked for exactly them — the
                # design page should "allow for image changes and icons and text edits
                # that change the hosted site".
                #
                # SEPARATE, and that is what makes the new position sayable. Editing
                # words already on a page is not the risk of putting a new file at a
                # public URL, and neither is publishing a piece — so an operator may
                # grant any one of the three and withhold the others.
                # `contact.set_subscription` joined 2026-10-06 for the Contacts view:
                # one reader on or off the list by hand — a decision about a PERSON,
                # which is neither mailing the list nor editing a page, so it is its
                # own grant.
                # `article.send` joined the DECLARATION 2026-10-07 — the Authoring page
                # has offered it since 2026-09-13 and every live site binding grants it;
                # the record of what PIM employs was behind the tool (side-2026-10-06-0001).
                operations=("page.list", "article.publish", "article.retire",
                            "analytics.read", "content.replace", "asset.upload",
                            "article.send", "contact.set_subscription"),
            ),
            # WHY THERE IS STILL NO `commerce_offering` HERE, stated because its absence
            # was the one gap in this manifest that nothing recorded a reason for.
            #
            # A commerce port is a path to take PAYMENT on the client's behalf. That is
            # outward-facing in a way `site_hosting` is not: a mistaken publish is
            # embarrassing and reversible, and a mistaken charge is somebody's money.
            # `brevat` already declares vendor calls there, so the seam exists and PIM
            # declaring it is a cutover decision, not a build step.
            #
            # And the two nobody had asked about, recorded 2026-08-26 when the check
            # above stopped naming a written-down pair and started deriving the absent
            # set from the register:
            #
            #   sms_provider — RE-DECIDED 2026-10-27, because the reason recorded here
            #                  is spent. It said "nothing fills it… an app employing a
            #                  seam nothing can stand in is the decoration this codebase
            #                  refuses", and that held until `sms_fill` and
            #                  `peripherals/sms` shipped. It is still absent, and now for
            #                  the symmetric reason: PIM has no surface that SENDS a text
            #                  message. Declaring the seam would put a row on this app's
            #                  Ports table that no PIM code reaches — the same decoration
            #                  with the arrow reversed. What would make it right is a PIM
            #                  surface that sends one; a client's app reaches the rail
            #                  today through the service-key door
            #                  (`POST /__fnd/service/sms/send`), which needs no
            #                  declaration here because that door is FND's, not the app's.
            #   ai_provider  — a different app's. `oveure` declares it because knowledge
            #                  work is what asks a model a question; PIM is a client's
            #                  record of a service relationship, and relaying their words
            #                  to a vendor is not part of that relationship. If it ever
            #                  becomes part of it, it is a decision with a conversation
            #                  behind it, not a line added here.
            #
            #   package_source — WHOSE DECISION IT IS (2026-10-25). Where an instance
            #                  reads its packages from is a supply-chain choice belonging
            #                  to whoever runs the instance, made once on Ports. An app
            #                  that employed this seam would be an app with an opinion
            #                  about where its own updates come from, which is the one
            #                  opinion a package must never hold. No app declares it, and
            #                  the absence is uniform rather than particular to PIM.
            #
            #   payment_instrument — the OTHER side of the relationship (2026-09-16).
            #                  It is the seam FND charges a CLIENT through: vault the
            #                  card they put on file at signup, describe it, charge it,
            #                  detach it. Declaring it here would give the client's own
            #                  app the operations that charge its owner. PIM shows the
            #                  RECORD — brand, last four, expiry, state — handed in by
            #                  the host on the `account` fact, and nothing on this
            #                  instance can act on the instrument. The port is the
            #                  grantor package's, on FND's instance, where the binding
            #                  is the operator's act. A client's right to take their
            #                  card back is `instrument.detach`, and it reaches the
            #                  grantor through a door of its own rather than through a
            #                  grant on the client's app.
            #
            # An absence with a recorded reason is a decision; an absence without one is
            # indistinguishable from an oversight, and the next reader cannot tell which
            # they are looking at. See §8 item 6 of the consolidation plan.
        ),
    )


def _quiar_package() -> ToolPackage:
    """CRM — see the week, book work, keep the people (Quiar – Freelancer until 2026-11-29).

    ## Called CRM

    The operator, 2026-11-29: *"rename the Quiar application to CRM and use the handshake
    glyph"*. The package id stays ``quiar`` — install records key on it — and the label, the
    summary and the hub's tabs changed: it opens on Home (the week, a new job, a new
    contact), Contacts is the book, and Domain is the last tab.

    A BUILDER FUNCTION since 2026-10-04, and that is the only change: the declaration
    below is the one that was inline in `catalogue()`. Quiar and brevat were the two
    largest packages in the catalogue and the only two declared inline, which meant
    `TheDepictionMatchesTheDeclaration` in `micyte/tests/unit/test_pim_package.py` —
    the guard that reads a package's PROSE and checks it against the tuple beside it —
    silently skipped both. `_builder_prose` resolves `_<package_id>_package`, returned
    "" for these two, and every assertion over them passed vacuously. A guard that
    cannot see a package reports it clean.

    ## What the hub is, and where two of its tools went

    The hub opens on its DOMAIN: a job's kind is a node the instance mints for itself,
    and a project is a node that can now hold the document saying what the project IS.
    `quiar_overview` and `project_manager` keep their place in `tools` although their
    tabs were folded into Domain on 2026-08-19 — a package lists what an instance may
    REACH, and both are reachable from the menubar search.

    That sentence was false for six weeks and is true again as of 2026-10-04. Measured
    2026-10-03: neither tool was in any hub's tabs, neither was in `LIVE_TOOL_IDS`, and
    the architecture suite listed them as "quiar's Projects tab" and "quiar's default
    tab" — tabs that had been deleted. Three places said they were reachable from the
    menubar and nothing put them there. They are in `LIVE_TOOL_IDS` now, which is where
    this prose always said they were.

    ## Still no port declarations, and still honestly

    No Quiar tab calls a port. The email and hosting seams are declared with the first
    feature that employs them, not before — a declared seam nothing fills is decoration.
    """
    return build_package(
        # v2 of the package that shipped as `handyman_erp` 1.0.0 — the generalized CRM
        # lineage is Quiar, and the package offered to trade instances is
        # Quiar – Freelancer (TASK-2026-08-14-002 Phase 3). Nothing was installed
        # under the old id on any live instance, so the id changes with the version.
        "quiar",
        # 2.1.0: `rolodex` left the tool list when the tool was retired
        # (2026-08-16; a contacts document now opens as the same primitive in
        # the Compendium). The package_id is the identity install records key
        # on and it does not move with a version.
        #
        # 2.2.0: the hub opens on its DOMAIN. `lcl_editor` joins the tool list
        # because the tab is that tool, and `quiar_overview`/`project_manager`
        # stay in it although their tabs went — a package lists what an instance
        # may reach, and both are still reachable from the menubar.
        #
        # 2.6.0 (2026-10-28): `contacts_manager` declares a second write,
        # `request_contact_verification` — the confirmation link's SEND — and the act
        # that offers it on a person's profile. A declaration changed, so the version
        # moves with it (the lock refuses a changed digest under a kept version).
        #
        # 2.6.1 (2026-10-30): no new tool, no new write — the `contacts` requirement's
        # ARCHETYPE PIN moved, because `natural_entity_profile` gained an optional
        # `lcl_id` (D6: a contact with no postal address is kept by a node of its
        # instance's own tree). The pin is part of what a declaration says, so the
        # version moves with it — and it is the point: an instance whose library has not
        # taken that mint is REFUSED this update rather than shown a contacts tool whose
        # addressless row its own store would decline.
        #
        # 2.7.0 (2026-11-29): called CRM, and the hub's tabs changed (Home first, the
        # Calendar tab gone into Home, Contacts the book, Domain last). No new tool, no new
        # write; the label and summary are part of what a declaration says.
        # 2.8.0 (2026-11-29): a contact is filed under tags — the book's Tag face and the
        # card's toggles, through a new declared write (`set_tags`).
        # 2.9.0 (2026-11-30): Home is one page with New contact and New job as pages of
        # their own; a job holds any number of days and times (`dated_event` rows) and may
        # be marked as waiting on its customer, through a new declared write
        # (`set_job_open`). The `job` archetype's pin moved with its two optional fields.
        # 2.9.1 (2026-12-02): no new tool, no new write — the `contacts` requirement's pin
        # moved, because `natural_entity_profile` gained an optional `bio` and `photo_ref`,
        # so a person's profile has the fields a business's has.
        # 2.10.0 (2026-12-04): `contacts_manager` no longer declares
        # `request_contact_verification`, nor the act that offered it. The confirmation
        # link was removed whole (the operator: "I don't like that feature at actually.
        # Just remove it."): a write a package stops declaring is a changed declaration.
        version="2.10.0",
        label="CRM",
        summary=(
            "See the week, book work, and keep the people you book it for — the list, "
            "their addresses and a map of them. Nothing in it is trade-specific: a job's "
            "kind is a node the instance mints for itself."
        ),
        # `lcl_editor` is deliberately NOT here. A tool has ONE owning package —
        # `_tool_owners` refuses a second claim by name — and Oveure owns it. The
        # Domain TAB does not need ownership: a tab is a DECLARATION of a pane, built
        # server-side from that tool's own `panel_payload`, which is the same seam the
        # calendar tab and Oveure's inbox pane already use.
        tools=("quiar", "quiar_overview", "job_manager", "project_manager",
               "contacts_manager", "calendar"),
        icon="quiar",
        hub_tool="quiar",
        app_sandbox=AppSandbox(
            namespace="registrar",
            why=(
                "A booking instance's anchor is copied verbatim from the registrar's, "
                "so its numbering IS the registrar's — installing this app records "
                "that claim instead of a hand edit and a deploy."
            ),
            # The hub opens on its DOMAIN, and a node there can denote a document —
            # so the sandbox is seeded with the reserved `documents` branch beside the
            # operator's own tree rather than growing one on the first write.
        ),
        # Still no port declarations, and still honestly: no Quiar tab calls a port
        # yet. The email and hosting seams are declared with the first feature that
        # employs them, not before — a declared seam nothing fills is decoration.
        scoped_features=(
            ScopedFeature(
                tool_id="calendar",
                scope="app_sandbox",
                why=(
                    "The hub's calendar tab is this instance's own schedule, pinned; "
                    "the standalone calendar tool is the cross-sandbox surface with "
                    "per-sandbox toggles."
                ),
            ),
            ScopedFeature(
                tool_id="contacts_manager",
                scope="app_sandbox",
                why=(
                    "The hub's Clients tab edits this sandbox's own contacts; "
                    "opening a contacts document in the Compendium is the same "
                    "primitive on that document's own books."
                ),
            ),
        ),
    )



def _brevat_package() -> ToolPackage:
    """Brevat — products, supply, sales and the standing offer, for an instance that sells.

    A BUILDER FUNCTION since 2026-10-04, for the reason `_quiar_package` records: the
    depiction guard resolves `_<package_id>_package` and skipped both of these while they
    were inline in `catalogue()`.

    ## The generalized lineage, and the specialization discovered by SHAPE

    This is generic Brevat. The farm specialization — **Brevat – Farmers** — is not a
    second package and not a second hub: a sandbox holding a farm-profile DOCUMENT is a
    farm, so the hub appends the farm tabs built by the agronomics LIBRARY and titles
    itself accordingly. Generic Brevat holds no farm geometry, and does not declare any
    of the farm tools — they are composed, not installed, which is why this package's
    `tools` tuple names none of them.

    ## Its ONE port is DECLARED and fillable by nothing in this catalogue

    `commerce_offering` is the seam the Offering tab consumes, with the PayPal capture
    calls named at the grain an operator would withhold. No extension in this catalogue
    fills it, which `unfillable_ports()` now states out loud rather than leaving an
    operator to find a Ports row that can never be bound. That is a gap in the EXTENSION
    catalogue, not decoration in this declaration: the port has a consumer, and the
    consumer is this app's own tab.
    """
    return build_package(
        # The generalized ERP lineage (TASK-2026-08-14-002 Phase 4). The specialized
        # package for farm instances — Brevat – Farmers, which absorbs the farm panes
        # and retires `agronomics` at live parity — is the Farmers phase's, not this
        # one's: this is generic Brevat, and its ledger tabs render their honest
        # empty/error states until the modern archetype-row ledger lands (see
        # `brevat.py`'s header for what Phase 4 verification found).
        "brevat",
        # 1.1.0 (2026-09-12): the Stock tab and its `stock_log` document — what came
        # in and what went out, and the on-hand figure summed from it.
        # 1.3.1 (2026-12-10): the application is called ERP (the owner: "Rename Brevat to
        # ERP"). The label only: the id, the sandbox and the hub are still `brevat`, the
        # class is still `Brevat`, and nothing declared changed. The published declaration
        # carries the label, so the new word gets a version an instance can compare.
        version="1.3.1",
        label="ERP",
        summary=(
            "Products, supply, sales and the standing offer, for an instance that "
            "sells goods. The commerce seam is DECLARED here and bound — and "
            "granted — by the operator on Ports, never by installing."
        ),
        # The MODERN ledger (Farmers phase): installing provisions invoices/sales/
        # offering as archetype-row documents the three managers append to. The old
        # panes stay registered for the lifted farm tabs, outside this package.
        # `product_catalog` carries the `product_profiles` requirement, so
        # installing PROVISIONS the document its Products tab appends to.
        # Without it the tab is a screen that cannot be filled, which is the
        # state the farm instance was measured in on 2026-09-02.
        # `stock_log` joins 2026-09-12 (TASK-2026-09-12-001): a package provisions the
        # documents ITS TOOLS declare, so the Stock tab's log arrives with the app
        # rather than being minted by the first movement somebody tries to record.
        tools=("brevat", "product_catalog", "stock_log", "supply_ledger",
               "sales_ledger", "offer_ledger"),
        icon="brevat",
        hub_tool="brevat",
        app_sandbox=AppSandbox(
            namespace="farm",
            why=(
                "A goods-selling instance's anchor comes from the farm template "
                "(`bootstrap_farm_sandbox`), whose numbering carries the fiat/price "
                "babelette the ledger writes against — installing records that claim "
                "instead of a hand edit and a deploy."
            ),
            # The app's own datum-doc default BEYOND what its tools require: the
            # planting book (supply-backed planting, batch re-point). The planting
            # tools are the lifted farm tabs — a LIBRARY, not package tools — so
            # their document cannot ride the tools-derived requirements; this seam
            # exists for exactly that ("defaults for datum docs").
            documents=(
                DocumentRequirement(
                    name="plantings", archetype="planting",
                    why="supply batches committed to plots — the planting book "
                        "add_planting appends to"),
            ),
        ),
        # The app's ONE port, and the program's first real declaration: the
        # commerce_offering seam the Offering tab already consumes (catalog +
        # availability through `_offering`), with the payment egress named at the
        # grain an operator would withhold. Declared, never bound: filling it with
        # `DatumOfferingAdapter` (and granting the PayPal calls) is the operator's
        # decision on Ports.
        port_declarations=(
            PortDeclaration(
                port_id="commerce_offering",
                why=(
                    "what this instance offers, published and quotable; payment "
                    "capture rides PayPal when — and only when — an operator binds "
                    "and grants it"
                ),
                calls=(
                    DeclaredCall(service="paypal", operation="order.create"),
                    DeclaredCall(service="paypal", operation="order.capture"),
                ),
            ),
        ),
    )



def _oveure_package() -> ToolPackage:
    """The knowledge shelf (TASK-2026-08-14-002 Phase 5) — the third lineage.

    Its own builder only because its declarations derive from other modules' constants
    (`OVEURE_PROVIDERS`, the port's operation grain) rather than being restated here —
    the `JOB_LOG` rule, applied to a manifest.
    """
    from micyte.ports.ai_provider import OPERATION_MESSAGES_CREATE
    from micyte.ports.email_provider import (
        OPERATION_MAILBOX_LIST as EMAIL_MAILBOX_LIST,
    )
    from micyte.ports.email_provider import (
        OPERATION_MESSAGE_FETCH as EMAIL_MESSAGE_FETCH,
    )
    from micyte.ports.email_provider import (
        OPERATION_MESSAGE_FORWARD as EMAIL_MESSAGE_FORWARD,
    )
    from micyte.ports.email_provider import (
        OPERATION_MESSAGE_SEND as EMAIL_MESSAGE_SEND,
    )
    from micyte.ports.sms_provider import (
        OPERATION_MESSAGE_SEND as SMS_MESSAGE_SEND,
    )

    from .note_books import OVEURE_PROVIDERS

    return build_package(
        "oveure",
        # 1.1.0: the sandbox files its documents on a reserved `documents` branch of its
        # own local domain, so a node DENOTES a document by naming its slot rather than by
        # the document's filename. Universal from 2026-08-20; no longer declared here.
        version="1.3.0",
        label="Oveure",
        summary=(
            "Notes, the domain sheet, and the instance's automation and AI seams. The "
            "AI providers are DECLARED here and bound — and granted — by the operator "
            "on Ports, never by installing."
        ),
        tools=("oveure", "lcl_editor"),
        icon="oveure",
        hub_tool="oveure",
        app_sandbox=AppSandbox(
            # INHERIT ("" — see AppSandbox): the knowledge sandbox's anchor is copied
            # verbatim from the instance's own core anchor, so its numbering is whatever
            # THAT anchor speaks, and the installer resolves it per instance. This
            # shipped as a static "system", which is the namespace of exactly one core
            # anchor (FND's) — one with NO lcl-node vocabulary, so the Domain tab could
            # never have minted there — while the farm anchors speak FARM and the client instance's
            # speaks REGISTRAR. Measured in the gates follow-through, with the seeding
            # decision it gated: the installer now seeds a provisioned local domain with
            # its type root and refuses, by name, a namespace that cannot express one.
            # (`system` names an `lcl_id` since 2026-11-20, so it is no longer such a
            # namespace. INHERIT stays right for its own reason: the numbering is the
            # copied anchor's, whichever that is.)
            namespace="",
            why=(
                "A knowledge sandbox's anchor is copied verbatim from the instance's "
                "own core anchor (scripts/bootstrap_app_sandbox.py), so its namespace "
                "is INHERITED — resolved at install, never stated as a token that "
                "could disagree with the copy."
            ),
            # Oveure's whole substrate: a node denotes a document by naming its slot, and
            # the slots live on the reserved `documents` branch.
        ),
        # The app's ports, each at the withholdable grain: every provider is its own
        # SERVICE, so a grant over one is never a grant over another, and each single
        # operation is the call that sends the operator's text off-box. All declared,
        # none bound: the ask relay ships denied, and the email/SMS seams (the Oveure
        # refinement — declared-available and unused by the operator's explicit wish)
        # have no peripheral, no route and no client behind them at all.
        port_declarations=(
            PortDeclaration(
                port_id="ai_provider",
                why=(
                    "the ask relay — a draft sent to a hosted model, the reply "
                    "returned unsaved; which providers may be asked is the "
                    "operator's grant, per provider"
                ),
                calls=tuple(
                    DeclaredCall(service=provider, operation=OPERATION_MESSAGES_CREATE)
                    for provider in OVEURE_PROVIDERS
                ),
            ),
            # The two messaging seams declare OPERATIONS, not a vendor. Which service
            # actually carries a message is the extension the instance selected on
            # Ports — FND relaying it, or a direct provider adapter — and that choice is
            # made long after this manifest was written. Naming `aws_ses` here (as this
            # shipped) pinned the app to one answer and would have stopped matching the
            # moment an operator picked another.
            PortDeclaration(
                port_id="email_provider",
                why=(
                    "the mail this instance receives and answers: read what arrived, "
                    "reply from the same address, or hand it to a person. Which "
                    "extension carries it, and which of the four an operator permits, "
                    "are both decided on Ports"
                ),
                operations=(
                    EMAIL_MAILBOX_LIST,
                    EMAIL_MESSAGE_FETCH,
                    EMAIL_MESSAGE_SEND,
                    EMAIL_MESSAGE_FORWARD,
                ),
            ),
            PortDeclaration(
                port_id="sms_provider",
                why=(
                    "the text-message rail, same posture: declared before any use "
                    "exists so the seam is visible on Ports, never granted by shipping"
                ),
                operations=(SMS_MESSAGE_SEND,),
            ),
        ),
        scoped_features=(
            ScopedFeature(
                tool_id="lcl_editor",
                scope="app_sandbox",
                why=(
                    "The hub's Domain tab is this sandbox's own sheet, whole; the "
                    "standalone editor follows the instance switcher across sandboxes."
                ),
            ),
        ),
    )


def _almanac_package() -> ToolPackage:
    """Almanac — fields and plots on the local domain, and the taxa the registry holds.

    Operator, 2026-10-19: "The Almanac is meant to allow for the creation of farm fields
    and plots via LCL domain graph and also interfacing and filtering search for the TXA
    domain nodes. Viewing TXA profiles etc." The first DECLARED app (`_declared_hub`),
    and the first with a LINEAGE: it descends from Oveure, the local-domain core it
    specializes into fields and plots, and the marketplace draws it under Oveure's card.

    The farm tools (`farm_profile`, `object_manager`, `plot_overview`, `plot_manager`,
    `planting_map`, `planting_calendar`, `taxa_product_table`) are composed, never
    installed: this package does not declare them, the posture Brevat held for them
    until today. Kept for the reason measured on 2026-10-19 at 1-0-0: a package that
    INSTALLS them carries their requirements, so installing the Almanac on an instance
    that is not a farm provisioned a blank farm profile there and made that sandbox read
    as a farm to every reader that judges by shape. The hub lifts the farm tabs where the sandbox holds a
    farm profile document and nowhere else; the package installs the hub and the taxa browser,
    requires the local domain, and provisions nothing a farm has not already written.
    NO app sandbox: a farm's fields are nodes of the sandbox's own local domain, and the
    taxa are the network's.
    """
    return build_package(
        "almanac",
        # 1.1.0 (2026-10-19): the farm tools are composed, not installed — see above.
        version="1.1.0",
        label="Almanac",
        summary=(
            "Your fields and plots as nodes of your own domain, planned on a map and a "
            "calendar; and every taxon the registry holds, searched, with its level, its "
            "lineage and the profile written for it. Farm and Plan appear where the "
            "sandbox holds a farm profile; Taxa appears everywhere."
        ),
        tools=("almanac", "taxonomy_browser"),
        icon="almanac",
        hub_tool="almanac",
        descends_from="oveure",
    )


def _taxes_package() -> ToolPackage:
    """Taxes: a ledger of what was earned, spent, driven and paid, with the receipts.

    A DECLARED app (`_declared_hub`) on a sandbox of its own. Its own, because a tax
    ledger is one person's private paper: on an instance that shares its core sandbox
    with members or a channel, the ledger and every receipt would otherwise sit among
    documents those others read.

    One ledger holds several PROFILES (yourself, and a business you run as yourself), so
    a year is read with them side by side. A profile is a node of the sandbox's own tree
    and so is every line an entry can be; installing provisions the blank ledger, and the
    app's first act there ("Set up the ledger") adds the two lists. They are not part of
    the base vocabulary every tree is given: a tree that keeps no ledger has no use for
    twenty-seven tax lines.

    Descends from Oveure for the reason the Almanac does: its substance is nodes of the
    local domain.

    1.1.0 adds ``tax_compile``: the year added up against a year's figures
    (:mod:`micyte.domains.tax`). It reads the same ledger and writes nothing, so an
    instance that installed 1.0.0 needs no new document.
    """
    return build_package(
        "taxes",
        version="1.1.0",
        label="Taxes",
        summary=(
            "Write down what you earned, spent, drove and paid, one entry at a time, "
            "with a photo or a PDF of the receipt kept beside each. Yourself and a "
            "business you run as yourself sit in one ledger, and Compile adds the year "
            "up with them side by side: each business's profit, self-employment tax, "
            "income tax, and what to have paid by each date, every rate named with "
            "where it was read. A worksheet, not tax advice."
        ),
        tools=("taxes", "tax_ledger", "tax_compile"),
        icon="taxes",
        hub_tool="taxes",
        descends_from="oveure",
        app_sandbox=AppSandbox(
            # INHERIT, as Oveure's is and for its reason: the sandbox's anchor is a copy
            # of the instance's own core anchor, so its numbering is that anchor's.
            namespace="",
            why=(
                "A tax ledger and its receipts are private paper, kept on a sandbox of "
                "their own so nothing that reads the instance's shared sandbox reads "
                "them. Its anchor is copied from the instance's core anchor, so its "
                "namespace is inherited and resolved at install."
            ),
        ),
    )


def _director_package() -> ToolPackage:
    """Director — a hosting instance managing the profiles of the instances it hosts.

    Operator, 2026-10-19: "The director application being used by hosting instances to
    manage profiles of interfacing instances, like CVCC and FND and soon others." A
    DECLARED app (`_declared_hub`) descending from Enchir — the documents-by-archetype
    manager, specialized to the profiles a host keeps for the instances it established.

    Its tools were LIVE as loose palette entries in no package until today:
    `profile_admin_edit`, `farm_onboarding`, `entity_profile_table`; the Instances tab is
    its own (the roster by relationship — every instance this store holds is one this host
    established — never a list in code). Requires REGISTRAR (a `legal_entity` document)
    through its tools. PUBLISHABLE: any hosting instance is a registrar to the instances
    it hosts; FND's own books stay in the host-only `grantor` package.
    """
    # 1.0.1 (2026-11-11): `legal_entity_profile` took the registrar's standard fields
    # (email and the phone, `nominal`, on every legal row), so the archetype this package
    # pins through REGISTRAR has a new hash.
    # 1.0.2 (2026-11-29): `legal_entity_profile` gained two optional cells, a legal entity's
    # mailing address (`mailing_msn`) and its brand colours (`brand_color`, a run), so the
    # pinned archetype has a new hash again.
    # 1.0.3 (2026-11-30): two changes in one release. `legal_entity_profile` gained its
    # monogram (`monogram`, optional, after the colours), so its hash moved a third time; and
    # the Directory writes no events: a farm's hours moved to AgNet with the rest of the farm
    # material, edited on its AgNet profile, so `registrar_event`'s three writes leave this
    # package's declaration.
    # 1.0.4 (2026-12-02): `legal_entity_profile` gained a business's bio (`bio`, a run of
    # title lines) and its photo (`photo_ref`, an image slot on the registrar's tree), both
    # optional, after the monogram; its hash moved a fourth time, and the profile editor
    # declares the photo's own write (`set_profile_photo`).
    # 1.0.5 (2026-12-10): the application is called Channel Admin. The owner: "it's not just
    # for Handywork, it's a channel admin app. Call it 'Channel Admin'", used over each
    # sandbox a host administers (its own configurations here are Instances and Registrar;
    # a host adds its own). The label only: the id and the hub are still `director`, and
    # nothing declared changed.
    return build_package(
        "director",
        version="1.0.5",
        label="Channel Admin",
        summary=(
            "One application over each sandbox a host administers, chosen at its top: "
            "the instances it established and each one's profile, a way to establish "
            "another, the registrar's entity table, and any channel the host keeps. For "
            "an instance that hosts others; it holds the registrar's legal-entity document."
        ),
        tools=("director", "profile_admin_edit", "farm_onboarding", "entity_profile_table"),
        icon="director",
        hub_tool="director",
        descends_from="enchir",
    )


def _enchir_package() -> ToolPackage:
    """Enchir — the projects a client keeps, and how their website offers them up.

    Operator, 2026-09-01: "a new application called 'Enchir' for people like KKO and BHN
    to manage projects and how they are offered up to their websites". The tool has been
    live since 2026-09-03 as a bare palette entry; this is the manifest that says what it
    EMPLOYS, so the Ports surface can show the seam and an operator can grant it.

    NO app sandbox. Enchir's subject is the documents an instance already keeps, in
    whichever sandbox it is opened over — a sandbox of its own would be a second place for
    a project to live and a second answer to "what do I have". What it employs is the
    site: reading which profiles the site allocates (`page.list`) and rewriting one
    (`profile.edit`). Declared, not bound, and not granted — the same posture as PIM's.
    """
    from micyte.ports.site_hosting import (
        OPERATION_ASSET_UPLOAD,
        OPERATION_PAGE_LIST,
        OPERATION_PROFILE_EDIT,
        OPERATION_PROJECT_EXPORT,
    )

    return build_package(
        "enchir",
        # 1.2.1 (2026-12-10): the reason its `site_hosting` port gives names Client Portal,
        # as the application that was PIM is called now. No operation changed; the reason is
        # declared, so the digest moved with the word.
        version="1.2.1",
        label="Enchir",
        summary=(
            "The projects, commissions and pieces of work an instance keeps, grouped by "
            "what they are — and, when a website is connected, the profiles that site "
            "offers them up through: which photograph stands for each, the order of "
            "the rest, and the short and long description."
        ),
        tools=("enchir",),
        icon="enchir",
        hub_tool="enchir",
        port_declarations=(
            PortDeclaration(
                port_id="site_hosting",
                why=(
                    "the client's own site: which profiles it allocates, the one "
                    "edit that arranges and describes a project on it, and the upload "
                    "that adds a photograph to one. Reading is `page.list` — the same "
                    "disclosure Client Portal's Design tab makes — the edit is fenced to the "
                    "profile's own gallery, and the upload to the site's own pool"
                ),
                operations=(OPERATION_PAGE_LIST, OPERATION_PROFILE_EDIT,
                            OPERATION_ASSET_UPLOAD, OPERATION_PROJECT_EXPORT),
            ),
        ),
    )


class LocalPackageSource:
    """What this build ships. The ``official`` source is the seam, and is not built."""

    source_id = SOURCE_LOCAL

    def available(self) -> tuple[ToolPackage, ...]:
        return catalogue()


def packages_by_tool() -> dict[str, ToolPackage]:
    """``tool_id -> its package``. Raises if two packages claim one tool."""
    return installable_tools(catalogue())


def unfillable_ports(packages: Any = None) -> dict[str, tuple[str, ...]]:
    """``port_id -> the packages that DECLARE it``, for every port nothing here can FILL.

    THE ROW AN OPERATOR CANNOT BIND. Measured 2026-10-03 (TASK-2026-10-02-002): four
    declared ports had no eligible extension anywhere in this catalogue —
    `commerce_offering` (brevat), `payment_instrument` (grantor), `sms_provider` (oveure)
    and the `openai` half of `ai_provider`, whose only fill is `claude`'s `anthropic`.
    Each one puts a row on an app's Ports table that can never be bound, and an operator
    reading that table has no way to tell "nobody has filled this yet" from "you have not
    bound this yet". The first wants a different extension built; the second wants a
    click.

    This is deliberately NOT a refusal. Two of the four declarations carry a written
    reason for being ahead of their fill — oveure's SMS seam is "declared before any use
    exists so the seam is visible on Ports, never granted by shipping", and brevat's
    commerce seam has a real consumer in its own Offering tab. Withdrawing a declaration
    whose consumer exists would hide the gap rather than close it. So the state is
    MEASURED and said out loud: the Ports surface can mark the row, and a test can pin
    the set, so a FIFTH one arriving is a decision somebody makes rather than a row that
    appears.

    An operations-only declaration is counted the same way: `email_provider` is fillable
    because `fnd_service` fills it, regardless of which operations either names. What a
    fill PERMITS is the grant's question, not this one.
    """
    entries = tuple(packages) if packages is not None else catalogue()
    filled: set[str] = set()
    for package in entries:
        for fill in getattr(package, "port_fills", ()) or ():
            port_id = getattr(fill, "port_id", "")
            if port_id:
                filled.add(port_id)
    declared: dict[str, list[str]] = {}
    for package in entries:
        for declaration in getattr(package, "port_declarations", ()) or ():
            port_id = getattr(declaration, "port_id", "")
            if port_id and port_id not in filled:
                declared.setdefault(port_id, []).append(package.package_id)
    return {port: tuple(sorted(ids)) for port, ids in sorted(declared.items())}


def unfilled_services(packages: Any = None) -> dict[str, tuple[str, ...]]:
    """``port_id -> the SERVICE tokens declared on it that no fill answers for``.

    The half `unfillable_ports` cannot see. `ai_provider` IS fillable — `claude` fills it
    — so it is absent from that census, and `oveure` still declares a call against
    `openai` that nothing in this catalogue can carry. A port filled for one vendor and
    declared for two is not a bound port; it is a bound port with a dead row inside it,
    and the operator's grant screen is where that dead row is read as "not permitted yet".

    Only DeclaredCall carries a service; an operations-only declaration names no vendor
    by design (which extension carries a message is the operator's later choice), so it
    contributes nothing here.
    """
    entries = tuple(packages) if packages is not None else catalogue()
    served: dict[str, set[str]] = {}
    for package in entries:
        for fill in getattr(package, "port_fills", ()) or ():
            port_id = getattr(fill, "port_id", "")
            for call in getattr(fill, "calls", ()) or ():
                service = getattr(call, "service", "")
                if port_id and service:
                    served.setdefault(port_id, set()).add(service)
            service = getattr(fill, "service", "")
            if port_id and service:
                served.setdefault(port_id, set()).add(service)
    gaps: dict[str, set[str]] = {}
    for package in entries:
        for declaration in getattr(package, "port_declarations", ()) or ():
            port_id = getattr(declaration, "port_id", "")
            for call in getattr(declaration, "calls", ()) or ():
                service = getattr(call, "service", "")
                if port_id and service and service not in served.get(port_id, set()):
                    gaps.setdefault(port_id, set()).add(service)
    return {port: tuple(sorted(services)) for port, services in sorted(gaps.items())}


# The Protocol is runtime_checkable, so this is a real check rather than a comment.
assert isinstance(LocalPackageSource(), ToolPackageSource)

__all__ = ["LocalPackageSource", "build_package", "catalogue", "host_packages",
           "micyte_packages", "packages_by_tool", "register_host_package",
           "unfillable_ports", "unfilled_services"]
