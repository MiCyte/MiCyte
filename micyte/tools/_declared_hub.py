"""A hub DERIVED from a declaration — the pattern Almanac and Director are built on.

THE DISCONNECT THIS ANSWERS (operator, 2026-10-19; `applications_true_to_form.md`). An
application was a hand-written hub class whose tabs each hand-built a payload, so what a
package DECLARED (its tools, writes, ports) and what a user SAW (tabs) were kept in
agreement by tests rather than by derivation, and the user met three vocabularies that
never pointed at each other: an app's tabs, the Compendium's documents, Utilities'
packages. Here an application is a declaration — the families it shows, in order, and
the rule for when each is present — and the hub is built from it. A tab is a family; a
family is drawn by the tool that already draws that kind of document (composed, the way
Oveure and Quiar compose the lcl editor), by a composite's lifted tab, or by the app's own
pane for a projection no tool draws yet. The sandbox's local domain is always the last tab.

A CHANNEL TAB is added, undeclared, to an app that governs a channel (2026-11-12): the
channel names the app (`governed_by`), and `micyte.channels.preview` draws what one of the
channel's members sees, in a window, by the channel's own builder.

A HOST MAY ADD A CONFIGURATION to an app that has configurations (2026-11-28): one app,
opened over a sandbox only that host keeps, chosen on the same selector as the declared ones
(`register_app_variant`), and a declared configuration may read under the host's own name
(`relabel_app_variant`). Both are asked at request time, as the governed channels are,
because a host registers after micyte loads.

What this does NOT do: invent a second way to draw a document. A family's `tool` is a
registered tool; `composes` is derived from the declaration, so the depiction tests that
hold every hub to its claims hold these too.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from micyte.core.datum_ops.datum_resolve import as_text
from micyte.core.instance_scope import resolve_msn
from micyte.engine import Engine, as_engine, engine_handed, panel_kwargs
from micyte.ports.tool_package import ToolRequirement
from micyte.state_machine.portal_shell.shell_schemas import WORKBENCH_UI_TOOL_ROUTE

from ._composition import composed_ids
from .lcl_editor import LclEditorViewer

_TENANT_DEFAULT = "fnd"

#: What a family's `when` and `pane` receive: the hub's call, as one mapping.
Context = dict[str, Any]


@dataclass(frozen=True)
class Family:
    """One tab of a declared app.

    Exactly one of ``tool``, ``lift`` or ``pane`` says how it is drawn:

    * ``tool`` — a registered tool CLASS; its own pane, composed (the tab is that tool);
    * ``lift`` — ``(composite class, tab id)``: one tab lifted whole from a composite
      tool's payload (the agronomics builder's ``farm`` tab, say), the way Brevat lifted
      the farm tabs until 2026-10-19;
    * ``pane`` — the app's own builder, ``f(context) -> payload``, for a projection no tool
      draws yet (a lens kind in waiting).

    ``when`` is the presence rule, ``f(context) -> bool``; a family whose rule says no is
    not drawn and not listed — absence, not an empty tab.
    """

    id: str
    label: str
    tool: type | None = None
    lift: tuple[type, str] | None = None
    pane: Callable[[Context], dict[str, Any]] | None = None
    when: Callable[[Context], bool] | None = None
    #: For a LIFT: the registered tools that one tab draws, named — a composite composes
    #: more than any one of its tabs, and a claim over all of it would be unfollowable.
    composes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        ways = sum(1 for w in (self.tool, self.lift, self.pane) if w is not None)
        if ways != 1:
            raise ValueError(f"family {self.id!r} must be drawn exactly one way (tool, lift or pane)")


@dataclass(frozen=True)
class AppVariant:
    """ONE CONFIGURATION of a declared app — the same application over another sandbox.

    Operator, 2026-10-27: *"Since I am using the director app for both the registrar
    sandbox hosting and the Grantee sandbox hosting, the actual app should be considered
    as two different application, configured for both sandboxes. The actual switch is done
    by having the app name read as 'Director ~ <Sandbox_name>'."*

    So a variant is not a tab and not a filter: it is the app, configured. It carries its
    own FAMILIES (the two configurations manage different things and a tab that belongs to
    one has no meaning in the other) and its own `domain_sandbox`.

    ONE `tool_id` ACROSS BOTH, deliberately. Ids are PERSISTED — an install record keys a
    client's configuration by `installed_packages.<tool_id>`, the Compendium address names
    it, and the rail pins it — so splitting Director into `director_registrar` and
    `director_grantee` would silently un-install the app wherever it stands today. The two
    applications are told apart by their NAME, which is presentation, and selected by a
    surface param, which is a reading. Both are free; a re-key is a migration.
    """

    id: str
    #: What follows the tilde in the app's name: `Director ~ Registrar`.
    name: str
    families: tuple[Family, ...]
    #: This configuration's host-root sandbox, read exactly as `AppDeclaration.domain_sandbox`.
    domain_sandbox: str = ""
    #: One line on what this configuration manages, for the selector's title text.
    summary: str = ""
    #: THE APP WHOSE CHANNELS this configuration's Channel tab draws, when that is not the
    #: app declaring it. "" is the declaring app, read with this configuration's id — every
    #: declared configuration. A configuration a host adds to draw ANOTHER app's families
    #: inside this one names that app here, so the channels that name it as their governor
    #: are drawn as they are in the app itself (read as that app's own, unconfigured).
    governs: str = ""
    #: THE ONE CHANNEL this configuration is about, by id. Set only on a configuration the
    #: app has BECAUSE the channel exists (`AppDeclaration.over_channels`): its Channel tab
    #: draws that channel and no other, and its Domain tab draws the channel's own sandbox
    #: over the instance that keeps it. "" is every configuration a person wrote.
    channel: str = ""


@dataclass(frozen=True)
class AppDeclaration:
    """What a declared app states; `declared_hub` builds the tool class from it."""

    tool_id: str
    label: str
    summary: str
    icon: str
    families: tuple[Family, ...]
    requires: ToolRequirement
    default_tab: str
    #: The sandbox's local domain, always, as the last tab (Quiar's and Enchir's rule).
    domain: bool = True
    #: THE HOST-ROOT READING of the Domain tab, not an override: the sandbox this app
    #: manages ON THE HOST'S OWN INSTANCE, drawn when the app is opened there and only
    #: then. Opened over a HOSTED instance (`msn_filter` naming one the host serves) the
    #: Domain tab draws the shell's sandbox as every other family does — that instance's
    #: own tree, which is what a client's Director is about. "" is the shell's sandbox
    #: everywhere, right for an app a client runs over its own sandbox.
    #:
    #: Why both halves. On the operator's system root the shell's sandbox is `system`,
    #: the one FND sandbox with no local domain, and the Director's Domain tab painted
    #: "msn magnitude (1-1-5) missing or undecodable" (measured 2026-10-26); applied to
    #: EVERY instance, the same name drew the host's card index over a client's Director
    #: (critic, 2026-10-27) when the client's own `contacts` were the tree to draw.
    #: Decided here, server-side, from the portal's own msn (its private config, handed
    #: through `host_context`) against the instance in focus — never a literal msn and
    #: never whichever `sandbox_filter` a client-side rewrite happened to send.
    domain_sandbox: str = ""
    #: THE CONFIGURATIONS this app has, in order; the first is the default. Empty means
    #: one configuration, which is every app but Director — `families` and
    #: `domain_sandbox` are then read from the declaration as they always were, so adding
    #: this field changed no existing app.
    variants: tuple[AppVariant, ...] = ()
    #: The surface param that selects one. Defaults to `<tool_id>_app`.
    variant_query: str = ""
    #: THIS APP IS OPENED OVER THE CHANNELS NOBODY WROTE A CONFIGURATION FOR (the owner,
    #: 2026-12-10, of Channel Admin: "it's a channel admin app … Depending on the type of
    #: channel, content, or configuration for a sandbox, tabs or structure, etc. might
    #: differ"). A registered channel app that NAMES THE INSTANCE THAT KEEPS IT and that no
    #: configuration already draws is given one, after the rest: its Channel tab and its
    #: sandbox's tree. That is a channel a sandbox declares from its own document, which
    #: has no module to write it a configuration. A channel a module registers as a class
    #: names no keeper and is given nothing: its module places it, by a configuration or a
    #: governor, and only it knows whose sandbox the class reads. A configuration written
    #: for a channel replaces the given one, at the same address when it takes the
    #: channel's id. Read only where `variants` is not empty: an app that is one
    #: application is not made several by its channels.
    over_channels: bool = False
    #: Archetypes this app applies to (the rail lights where one is held).
    applies_to_archetype: tuple[str, ...] = ()
    schema: str = ""
    tab_query: str = ""
    #: The lifted composites, so `composes` can name what they compose.
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def query_param(self) -> str:
        return self.tab_query or f"{self.tool_id}_tab"

    @property
    def variant_param(self) -> str:
        return self.variant_query or f"{self.tool_id}_app"

    def configurations(self) -> tuple[AppVariant, ...]:
        """Every configuration this app has NOW, in the selector's order: the declared ones,
        then those a host registered (`register_app_variant`), each under the name a host
        gave it (`relabel_app_variant`); then, for an app over channels, one for each
        channel app none of those draws (`over_channels`).

        Asked at request time, never at import: a host registers after micyte loads. An app
        that declares no configuration has none here either — it is one application, and a
        host's addition cannot make it two (registering one is refused). A registered id
        that a declared configuration already uses is not read: the declared one stands.
        """
        if not self.variants:
            return ()
        declared = {v.id for v in self.variants}
        added = tuple(v for v in _HOST_VARIANTS.get(self.tool_id, ()) if v.id not in declared)
        out: list[AppVariant] = []
        for variant in (*self.variants, *added):
            name = _RELABELS.get((self.tool_id, variant.id), "")
            out.append(replace(variant, name=name) if name else variant)
        if self.over_channels:
            out.extend(_channel_configurations(self, out))
        return tuple(out)

    def variant_for(self, asked: str) -> AppVariant | None:
        """The configuration named, else the first. ``None`` when the app has only one.

        An unknown name resolves to the DEFAULT rather than to an error, because the param
        arrives from a URL a person can edit and a stale bookmark should open the app, not
        a refusal. The default is the first DECLARED configuration, which a host's
        addition never displaces.
        """
        variants = self.configurations()
        if not variants:
            return None
        wanted = as_text(asked)
        for variant in variants:
            if variant.id == wanted:
                return variant
        return variants[0]

    @property
    def payload_schema(self) -> str:
        return self.schema or f"mycite.v2.portal.workbench.tool.{self.tool_id}.v1"


#: CONFIGURATIONS A HOST ADDED to a declared app: ``tool_id -> (variant, ...)``, in the order
#: registered. Tuples, so a test that sets the table aside and restores it restores exactly
#: what was there.
_HOST_VARIANTS: dict[str, tuple[AppVariant, ...]] = {}
#: The names a host gives configurations: ``(tool_id, variant id) -> name``.
_RELABELS: dict[tuple[str, str], str] = {}


def register_app_variant(tool_id: str, variant: AppVariant) -> AppVariant:
    """Add ``variant`` to the declared app ``tool_id``'s configurations; returns it.

    The app's selector offers it after the declared ones, and choosing it draws its
    families, its Channel tab (`AppVariant.governs`) and its Domain tab exactly as a
    declared configuration's are drawn. The ``tool_id`` does not move: an addition is a new
    reading of the same installed app, never a second registration.

    Refused (``ValueError``) when the app is registered and either declares no
    configurations — it is one application, and adding a second would rename the first —
    or already declares one with this id, which an addition may not shadow. Registering
    the same id again replaces the earlier addition in its place, as re-registering a
    tool does. A host's configuration is drawn but not in the app's ``composes``, which is
    the declaration's claim: draw a family by ``pane``, or by a tool the app composes.
    """
    if not isinstance(variant, AppVariant):
        raise TypeError(f"register_app_variant() expected an AppVariant, got {type(variant).__name__}")
    tool_id = as_text(tool_id)
    from ._registry import get

    declaration = getattr(get(tool_id), "declaration", None)
    if isinstance(declaration, AppDeclaration):
        if not declaration.variants:
            raise ValueError(f"{tool_id!r} declares no configurations, so none can be added to it")
        if any(v.id == variant.id for v in declaration.variants):
            raise ValueError(f"{tool_id!r} declares a configuration {variant.id!r}; an added "
                             "one may not shadow it")
    held = list(_HOST_VARIANTS.get(tool_id, ()))
    at = next((i for i, v in enumerate(held) if v.id == variant.id), len(held))
    held[at:at + 1] = [variant]
    _HOST_VARIANTS[tool_id] = tuple(held)
    return variant


def relabel_app_variant(tool_id: str, variant_id: str, name: str) -> None:
    """Read the configuration ``variant_id`` of ``tool_id`` as ``<label> ~ <name>``.

    A NAME, not an id: the id stays what bookmarks, the selector's value and a channel's
    ``governed_by`` already say, so a relabel moves nothing persisted. Applies to a
    declared configuration or an added one; a later relabel replaces an earlier one.
    """
    name = as_text(name)
    if not name:
        raise ValueError("a configuration's name may not be blank")
    _RELABELS[(as_text(tool_id), as_text(variant_id))] = name


def _governor(channel: Any) -> tuple[str, str]:
    """``(app, configuration)`` a channel names as its governor; blank where it names none."""
    governed = getattr(channel, "governed_by", ()) or ()
    if isinstance(governed, str):
        governed = (governed, "")
    return (as_text(governed[0]) if len(governed) > 0 else "",
            as_text(governed[1]) if len(governed) > 1 else "")


def _channel_configurations(decl: AppDeclaration, held: list[AppVariant]) -> list[AppVariant]:
    """A configuration for each registered channel APP that names its keeper and that none
    of ``held`` draws.

    Asked at request time, as `configurations` is: a sandbox declares a channel whenever
    its document says so. A channel is already drawn when it names this app as its governor
    under a configuration the app has (or under none, which every configuration draws), or
    names an app one of ``held`` carries (`AppVariant.governs`). A protocol surface (no
    `channel_type`) is no channel app and is given nothing.

    Nor is a channel that names no keeper (``host_msn``), which is one a module registers
    as a class. Where such a class keeps what it reads is its own business (one serves a
    roster that each of several hosted instances keeps), so a configuration given for it
    would draw the host's own sandbox of that name, which may be nobody's. Its module
    places it.

    The id is the channel's, so a configuration somebody later writes for it under that id
    answers the same address. Where a configuration that does not draw the channel already
    holds the id, the given one reads ``<id>-channel`` rather than going unoffered.
    """
    from micyte.channels import all_channels
    from micyte.channels.types import type_of

    written = {v.id for v in held}
    carried = {v.governs for v in held if v.governs}
    taken = set(written)
    out: list[AppVariant] = []
    for channel in all_channels():
        kind = type_of(channel)
        channel_id = as_text(getattr(channel, "channel_id", ""))
        keeper = as_text(getattr(channel, "host_msn", ""))
        if kind is None or not channel_id or not keeper:
            continue
        app, configuration = _governor(channel)
        if app in carried or (app == decl.tool_id
                              and (not configuration or configuration in written)):
            continue
        given = channel_id
        while given in taken:
            given += "-channel"
        taken.add(given)
        sandbox = as_text(getattr(channel, "sandbox", ""))
        out.append(AppVariant(
            id=given, name=as_text(getattr(channel, "label", "")) or channel_id, families=(),
            domain_sandbox=sandbox, channel=channel_id,
            summary=(f"{kind.label} channel on the {sandbox} sandbox." if sandbox
                     else f"{kind.label} channel.")))
    return out


def _in_focus_keeps(channel: Any, query: dict[str, Any]) -> bool:
    """Whether the instance in focus is the one that keeps ``channel`` (its ``host_msn``).

    The instance in focus is read as `on_the_hosts_own_root` reads it: the query's, else
    the scoped one. A channel that names no keeper is kept by nobody this can name.
    """
    keeper = as_text(getattr(channel, "host_msn", ""))
    in_focus = resolve_msn(as_text(query.get("msn_filter")) or as_text(query.get("msn_id")))
    return bool(keeper) and in_focus == keeper


def _composes(decl: AppDeclaration) -> tuple[str, ...]:
    """Every tool this app composes, ACROSS ALL ITS CONFIGURATIONS.

    One class is registered, so one composition claim is made, and it must name what any
    configuration can draw — a claim covering only the default would under-report the app
    the moment the selector moved. The depiction tests read this.
    """
    out: list[str] = []
    families = list(decl.families)
    for variant in decl.variants:
        families.extend(f for f in variant.families if f not in families)
    for fam in families:
        if fam.tool is not None:
            ids: tuple[str, ...] = composed_ids([fam.tool()])
        elif fam.lift is not None:
            ids = fam.composes
        else:
            ids = ()
        out.extend(i for i in ids if i not in out)
    if decl.domain:
        out.extend(i for i in composed_ids([LclEditorViewer()]) if i not in out)
    return tuple(out)


def on_the_hosts_own_root(query: dict[str, Any], host_context: Any) -> bool:
    """Whether the instance in focus is the one this portal IS.

    Two readings the codebase already makes, compared. The host's own msn is the one its
    private config carries — `artifacts_viewer._instance_msn`, "which instance this
    portal IS, from its own config, never from the row" — reached through the
    `private_dir` the host hands a tool in ``host_context``. The instance in focus is the
    query's `msn_filter` (or `msn_id`), else the scoped one: `instance_scope`'s rule, an
    explicit msn wins. The shell fills a request that names no instance with the
    portal's own before any tool runs, so a focus still blank here names nothing.

    No host context, no readable config, no instance in focus: ``False``. A hub that
    cannot name the host does not claim to be on it, and draws the shell's sandbox — the
    ordinary answer, not a recovery.
    """
    from .artifacts_viewer import _instance_msn

    context = host_context if isinstance(host_context, dict) else {}
    own = _instance_msn(context.get("private_dir"))
    if not own:
        return False
    in_focus = resolve_msn(as_text(query.get("msn_filter")) or as_text(query.get("msn_id")))
    return bool(in_focus) and in_focus == own


def declared_hub(decl: AppDeclaration) -> type:
    """The tool class for ``decl``: register the instance, as every hub module does.

    The class is stamped with the CALLER's module, so the composition-claims check reads
    the declaring module's source (and its one-hop imports), as it does for every hub.
    """
    import sys

    caller_module = sys._getframe(1).f_globals.get("__name__", __name__)
    query_param = decl.query_param
    variant_param = decl.variant_param
    schema = decl.payload_schema

    class DeclaredHub:
        tool_id = decl.tool_id
        label = decl.label
        summary = decl.summary
        route = WORKBENCH_UI_TOOL_ROUTE
        container = "tabbed"
        composes: tuple[str, ...] = _composes(decl)
        applies_to_archetype: tuple[str, ...] = decl.applies_to_archetype
        applies_to_source_kind: tuple[str, ...] = ()
        wants_surface_query = True
        #: For `private_dir` — the host-root reading of `domain_sandbox` needs the
        #: portal's own msn, which only the host's private config carries.
        wants_host_context = True
        icon = decl.icon
        requires = decl.requires
        declaration = decl

        @engine_handed
        def build_panel_payload(
            self, *, engine: Engine, sandbox_id: str, document_id: str,
            datum_address: str, extra_query: dict[str, Any] | None = None,
            host_context: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            query = dict(extra_query or {})
            sandbox = as_text(sandbox_id)
            # WHICH CONFIGURATION of this app (2026-10-27). One registered tool, two
            # applications: the variant decides the families drawn, the host-root sandbox
            # and the name. `None` for every app that declares no variants, which is all
            # of them but Director — and then nothing below changes.
            variant = decl.variant_for(as_text(query.get(variant_param)))
            # The Domain tab's sandbox: the configuration's, on the host's own root; the
            # shell's, like every other family, over a hosted instance or when the hub
            # cannot say which it is on. See `AppDeclaration.domain_sandbox`.
            declared_domain = (variant.domain_sandbox if variant is not None
                               else decl.domain_sandbox)
            # A configuration the app has because a CHANNEL exists (`over_channels`) is
            # about that one channel. Its Domain tab is the channel's own sandbox over the
            # instance that keeps the channel, and is not drawn over any other: the same
            # sandbox name there would be another party's tree, or nobody's.
            from micyte.channels import get as channel_named

            about = (channel_named(variant.channel)
                     if variant is not None and variant.channel else None)
            domain_sandbox = sandbox
            if about is not None:
                domain_sandbox = (as_text(getattr(about, "sandbox", ""))
                                  if _in_focus_keeps(about, query) else "")
            elif declared_domain and on_the_hosts_own_root(query, host_context):
                domain_sandbox = declared_domain
            active_query = as_text(query.get(query_param))
            context: Context = {
                # `engine` for every section; `authority_db_file` still for the sections not
                # yet handed it — Director's, whose file this migration may not edit — and
                # read from the engine here, the one place the package asks for the file.
                "engine": engine, "authority_db_file": engine.sqlite_path, "sandbox": sandbox,
                "document_id": document_id, "datum_address": datum_address,
                "query": query, "tenant_id": _TENANT_DEFAULT, "schema": schema,
            }
            panes: list[dict[str, Any]] = []
            lifted: dict[type, dict[str, Any]] = {}
            families = list(variant.families if variant is not None else decl.families)
            # THE DEFAULT CHANNEL TAB (operator, 2026-11-11: channel interfaces "should be a
            # defaulted 'channel' tab under any governing channel application"). A channel
            # names the app that governs it (`governed_by`); this app draws one Channel tab
            # for whatever it governs, before Domain. Asked at request time, because a host
            # registers its own channels after micyte loads. No app declares it, so none
            # can leave it out.
            from micyte.channels.preview import channel_preview, channels_governed_by

            # A configuration that draws ANOTHER app's families draws that app's channels
            # (`AppVariant.governs`), read as the app itself reads them.
            if about is not None:
                # The one channel the configuration is about, whoever governs it.
                governed = [about]
            else:
                if variant is not None and variant.governs:
                    governor = (variant.governs, "")
                else:
                    governor = (decl.tool_id, variant.id if variant is not None else "")
                governed = channels_governed_by(*governor)
            if governed and not any(f.id == "channel" for f in families):
                families.append(Family(
                    "channel", "Channel",
                    pane=lambda ctx, _governed=tuple(governed): channel_preview(list(_governed), ctx)))
            domain_family = (Family("domain", "Domain", tool=LclEditorViewer)
                             if decl.domain and (about is None or domain_sandbox) else None)
            if domain_family is not None:
                families.append(domain_family)
            for fam in families:
                # Every family draws the shell's sandbox but one: the Domain tab draws
                # the sandbox decided above.
                fam_sandbox = domain_sandbox if fam is domain_family else sandbox
                try:
                    if fam.when is not None and not fam.when(context):
                        continue
                    if fam.pane is not None:
                        payload, pane_tool_id = fam.pane(context), f"{decl.tool_id}_{fam.id}"
                    elif fam.lift is not None:
                        composite, tab_id = fam.lift
                        if composite not in lifted:
                            lifted[composite] = composite().build_panel_payload(
                                engine=engine, sandbox_id=sandbox,
                                document_id=document_id, datum_address=datum_address,
                                extra_query=query)
                        tab = next((t for t in (lifted[composite].get("tabs") or ())
                                    if as_text(t.get("id")) == tab_id), None)
                        if tab is None:
                            raise KeyError(f"{composite.__name__} draws no {tab_id!r} tab")
                        payload, pane_tool_id = tab.get("panel_payload") or {}, as_text(
                            tab.get("tool_id")) or f"{decl.tool_id}_{fam.id}"
                    else:
                        instance = fam.tool()
                        pane_tool_id = instance.tool_id
                        editing = active_query == fam.id
                        kwargs: dict[str, Any] = {
                            **panel_kwargs(instance, engine), "sandbox_id": fam_sandbox,
                            # Only the pane the operator is editing gets the row address —
                            # the composite rule every hub carries.
                            "document_id": document_id if editing else "",
                            "datum_address": datum_address if editing else "",
                        }
                        if getattr(instance, "wants_surface_query", False):
                            kwargs["extra_query"] = query
                        payload = instance.build_panel_payload(**kwargs)
                except Exception as exc:  # pragma: no cover — defensive
                    payload = {"schema": schema, "error": f"{fam.id} pane failed: {exc}"}
                    pane_tool_id = fam.id
                panes.append({"id": fam.id, "label": fam.label, "tool_id": pane_tool_id,
                              "panel_payload": payload})
            ids = [p["id"] for p in panes]
            active = active_query or decl.default_tab
            if active not in ids:
                active = ids[0] if ids else decl.default_tab
            payload: dict[str, Any] = {
                "schema": schema, "container": "tabbed", "title": decl.label,
                "sandbox_id": sandbox, "active_tab": active, "tab_query_param": query_param,
                "tabs": panes,
            }
            if variant is not None:
                # THE APP'S NAME IS THE SWITCH. `Director ~ Registrar`, with the other
                # configuration a choice on the same control — the operator's words, and
                # the reason the name is not just a label: a person reading the name is
                # already looking at the thing that changes it.
                payload["title"] = f"{decl.label} ~ {variant.name}"
                payload["app_selector"] = {
                    "param": variant_param,
                    "current": variant.id,
                    "label": payload["title"],
                    "options": [{"value": v.id, "label": f"{decl.label} ~ {v.name}",
                                 "note": v.summary} for v in decl.configurations()],
                }
            return payload

    DeclaredHub.__name__ = "".join(part.title() for part in decl.tool_id.split("_"))
    DeclaredHub.__qualname__ = DeclaredHub.__name__
    DeclaredHub.__module__ = caller_module
    DeclaredHub.__doc__ = decl.summary
    return DeclaredHub


def context_engine(context: Context) -> Engine:
    """The engine an app section is handed in its context (a context built before the
    engine, by a host, still carries the path)."""
    return as_engine(context.get("engine") or context.get("authority_db_file"))


def sandbox_holds(name: str) -> Callable[[Context], bool]:
    """A presence rule: the sandbox holds a document named ``name`` (shape, not a list)."""

    def rule(context: Context) -> bool:
        engine, sandbox = context_engine(context), as_text(context.get("sandbox"))
        if not engine.configured or not sandbox:
            return False
        from .job_manager import _document_named

        return bool(_document_named(engine.store, tenant_id=_TENANT_DEFAULT, sandbox=sandbox,
                                    name=name))

    return rule


__all__ = ["AppDeclaration", "AppVariant", "Context", "Family", "context_engine", "declared_hub",
           "on_the_hosts_own_root", "register_app_variant", "relabel_app_variant",
           "sandbox_holds"]
