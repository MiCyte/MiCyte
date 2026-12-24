"""Director — a hosting instance managing the profiles of the instances it interfaces with.

Operator, 2026-10-19: "The director application being used by hosting instances to manage
profiles of interfacing instances, like CVCC and FND and soon others." A DECLARED app
(`_declared_hub`); it descends from Enchir (the documents-by-archetype manager it
specializes to the profiles a host keeps — `_packages.py`, D2). Its families were LIVE as
loose palette tools in no package until today.

Instances — the roster BY RELATIONSHIP, not by a list in code: every instance this store
holds is one this host established (`micyte.core.instances.list_portal_instances`), the
host's own first; OPENING a row draws that instance's own `msn_profile`, backable to the
roster. Directory — the registrar's card index, which is where an entity with no instance
of its own lives. Establish — the onboarding tool (a new instance, minted by the
registrar). Network — the entity table. Domain — the registrar sandbox's local domain when
the app is opened on the host's own root, and a hosted instance's own domain when it is
opened over one (`AppDeclaration.domain_sandbox` is a host-root reading), last.

TWO READINGS OF "the msn_profile", and they now have two addresses rather than one tab
that guesses. The Instances row opens the DOCUMENT an instance holds of itself; the
Directory tab browses the registrar's ASSEMBLED cards. Until 2026-10-25 the Instances
notice sent a reader to a tab that reads the registrar sandbox and nothing else.

Requires REGISTRAR (a `legal_entity` document): a hosting instance is a registrar to the
instances it hosts. Publishable: the capability is general; FND's books (`grantor`) are not.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from micyte.core.datum_ops.datum_resolve import as_text

from ._client_profile import read_client_profile
from ._declared_hub import AppDeclaration, AppVariant, Context, Family, declared_hub
from ._editable_table import editable_table, editable_table_error, field
from ._registry import register
from ._requirements import REGISTRAR
from .entity_profile_table import EntityProfileTable
from .onboarding import FarmOnboardingTool
from .profile_admin_edit_viewer import ProfileAdminEditViewer
from .registrar_profile_types import ProfileTypesView

TOOL_ID = "director"
TAB_QUERY = "director_tab"
DEFAULT_TAB = "instances"
_TENANT_DEFAULT = "fnd"

#: Which instance the roster is OPENED on. A selection, not a tab — the operator on
#: Enchir: "far too many tabs… A user should have a gallery of projects, where … in a
#: page that can be backed out of, the project is opened." Two sibling Profile tabs would
#: answer the same question and lose exactly that.
INSTANCE_QUERY = "director_instance"

#: Where a hosted instance's own profile is written. The TARGET is in the path, never in
#: the body: the editable table's save injects `msn_id` from the shell's ACTIVE instance,
#: which for this app is the HOST — so a target read from the body would be the host's msn
#: on every save, and the host would edit its own profile while looking at a client's.
PROFILE_SAVE_ROUTE = "/portal/api/v2/director/client_profile"

#: What the profile row offers, in the order an operator reads it. One per column, which
#: `editable_table` enforces; the labels are the operator's words and the names are the
#: field registry's.
_PROFILE_COLUMNS = ("Name", "Domain", "Email", "Website")
_PROFILE_FIELDS = ("title", "dns", "email", "website")


def _every_instance(db: Path, *, tenant_id: str) -> list[Any]:
    """The store's documents ACROSS every instance, rows loaded only where the instances
    reader needs them (the registrar's legal_entity binding, each `msn_profile`): the
    rows-free index is the set of sandboxes, which is identity, and the few row-reads are
    named by `rows_required` — the host shell's own recipe, kept in micyte so a published
    Director reads a host's world the way the host does."""
    from micyte.adapters.sql import open_mos_store
    from micyte.core.document_naming import CanonicalNameError, parse_canonical_document_id
    from micyte.core.instances import rows_required
    from micyte.ports.datum_store import AuthoritativeDatumDocumentRequest

    store = open_mos_store(db, cache=True)
    index = store.read_document_index(AuthoritativeDatumDocumentRequest(tenant_id=tenant_id))
    documents = list(index.documents)
    for position, entry in enumerate(documents):
        document_id = as_text(getattr(entry, "document_id", ""))
        try:
            parsed = parse_canonical_document_id(document_id)
        except CanonicalNameError:
            continue
        if not rows_required(parsed.sandbox, parsed.name):
            continue
        loaded = store.read_authoritative_document(tenant_id=tenant_id, document_id=document_id)
        if loaded is not None:
            documents[position] = loaded
    return documents


#: What the roster says about itself, in one place because two panes print it.
#:
#: It named the wrong tab from 2026-10-19 to 2026-10-25: a hosted instance's profile is
#: "edited on the Profile tab", and that tab is `ProfileAdminEditViewer`, which reads the
#: REGISTRAR sandbox and says so in its own docstring — so it could not reach the document
#: this sentence named. Two readings of "the msn_profile" have two addresses now, and the
#: notice is where a reader is told which is which.
_ROSTER_NOTICE = (
    "Every instance here is one this host established. Open one to edit the profile it "
    "keeps of ITSELF — the msn_profile in its own core sandbox. The Directory tab is a "
    "different thing: the registrar's card index, which is where an entity with no "
    "instance of its own lives."
)


def _instances_pane(context: Context) -> dict[str, Any]:
    """Every instance this store holds — the host's roster by the fact of hosting."""
    from micyte.core.instances import list_portal_instances

    db = context.get("authority_db_file")
    schema = as_text(context.get("schema"))
    selected = as_text((context.get("query") or {}).get(INSTANCE_QUERY))
    if db is None:
        # ASKED BEFORE the roster is built, so an opened instance still draws its own
        # pane — carrying the reason AND the way back. Checking it after this early
        # return left the operator looking at an empty roster with no statement that
        # anything had been opened, which reads as a selection that silently failed.
        if selected:
            return _client_profile_pane(context, msn_id=selected, roster=[])
        # The SAME container as the roster below, with nothing in it. A pane that fell
        # back to a table when it had nothing to show would tell a reader the surface
        # changed shape, when what changed is that there is no store.
        return _roster_cards(schema, [], title="Instances", notice=_ROSTER_NOTICE,
                             empty_text="No store to read.")
    tenant_id = as_text(context.get("tenant_id")) or _TENANT_DEFAULT
    rows = []
    for inst in list_portal_instances(_every_instance(Path(db), tenant_id=tenant_id)):
        if not inst.is_provisioned:
            continue
        rows.append({
            "instance": inst.label,
            "msn": inst.msn_id,
            "sandboxes": ", ".join(sorted({s.sandbox for s in inst.sandboxes})),
            "kind": "farm" if inst.is_farm else "instance",
            "msn_id": inst.msn_id,
        })
    if selected:
        return _client_profile_pane(context, msn_id=selected, roster=rows)
    return _roster_cards(schema, rows, title="Instances", notice=_ROSTER_NOTICE,
                         empty_text="This store holds no established instance yet.")


def _roster_cards(schema: str, rows: list[dict[str, Any]], *, title: str,
                  notice: str, empty_text: str) -> dict[str, Any]:
    """THE HANDLED PROFILES AS CARDS, not table entries.

    Operator, 2026-10-27: *"the handled profiles for each should be cards and not
    entries."* The same instruction Enchir already carries — *"a user should have a
    gallery of projects, where … in a page that can be backed out of, the project is
    opened"* — so this draws the container that instruction produced
    (`project_gallery`), not a second one that looks like it.

    THE DRILL-IN DOES NOT MOVE. A card sets `INSTANCE_QUERY`, exactly as the table's
    `pick` did, and `_client_profile_pane` still answers it with `back` to here. The
    change is what a roster LOOKS like, not what opening one means — so a bookmark into
    an opened instance keeps working.

    What a card carries is what a table row carried, re-read as a card: the instance's
    name where the title goes, and its msn and sandboxes as the line beneath. `excerpt`
    is the writing-card field (no photograph to show), `meta` replaces the photograph
    count — both are the gallery's own vocabulary and need no renderer change.
    """
    cards = [{
        "slug": as_text(row.get("msn_id")),
        "name": as_text(row.get("instance")) or as_text(row.get("msn_id")),
        # THE ADDRESS AND WHAT IT HOLDS, where a writing card puts its first lines. The
        # gallery draws `excerpt` in place of a photograph and gives it a shallower box
        # for the stated reason that "words are not a photograph"; an instance has no
        # picture either, and these two lines are what identifies one — the msn it
        # answers at, and the sandboxes standing under it.
        "excerpt": " \u00b7 ".join(part for part in (
            as_text(row.get("msn")), as_text(row.get("sandboxes"))) if part),
        "meta": as_text(row.get("kind")),
    } for row in rows]
    return {
        "schema": schema,
        "container": "project_gallery",
        "title": title,
        "count_label": (f"{len(cards):,} instance" + ("" if len(cards) == 1 else "s"))
        if cards else "",
        "pick_param": INSTANCE_QUERY,
        "projects": cards,
        "empty_text": empty_text,
        "notice": notice,
    }


def _client_profile_pane(
    context: Context, *, msn_id: str, roster: list[dict[str, Any]]
) -> dict[str, Any]:
    """ONE hosted instance's own profile, opened from the roster and backable to it.

    Read and written through `micyte.tools._client_profile`, which resolves every marker
    under the TARGET instance's own numbering — the host's does not apply, and reading a
    registrar-numbered row under SYSTEM would put a title in the website slot without
    erroring.

    A tabulation, because the brief asked for one where a surface is a static holder of
    dynamic things: the profile IS a fixed set of cells whose values move. It is an
    `editable_table` and not a form for the same reason the ledgers are — one container,
    one renderer, the field set travelling in the payload.
    """
    schema = as_text(context.get("schema"))
    db = context.get("authority_db_file")
    named = next((r["instance"] for r in roster if r.get("msn_id") == msn_id), msn_id)
    back = {"label": "All instances", "param": INSTANCE_QUERY, "value": ""}
    if db is None:
        return editable_table_error(schema, "No store to read.")
    profile = read_client_profile(Path(db), msn_id=msn_id,
                                  tenant_id=as_text(context.get("tenant_id")) or _TENANT_DEFAULT)
    if profile is None:
        return {**editable_table_error(
            schema, f"{named} holds no msn_profile; it is not a provisioned instance."),
            "back": back}
    if not profile.namespace:
        # NAMED, not guessed. Without a claim for (msn, sandbox) every cell in the row
        # resolves under the wrong anchor, so the honest surface is the reason and not a
        # table of plausible-looking values.
        return {**editable_table_error(
            schema,
            f"No field-registry namespace is claimed for ({msn_id}, {profile.sandbox}), "
            "so this profile cannot be read: every cell would be resolved under another "
            "anchor's numbering. The claim is replayed from the instance's config at "
            "boot."), "back": back}
    row = {"datum_address": profile.datum_address,
           **{name: profile.fields.get(name, "") for name in _PROFILE_FIELDS}}
    return editable_table(
        schema=schema,
        sandbox_id=profile.sandbox,
        title=f"{named} — its own profile",
        columns=list(_PROFILE_COLUMNS),
        # `strict=True` because the two tuples ARE one declaration written twice, and
        # `editable_table` refuses a field set that cannot fill its columns anyway --
        # raising here names which pair is short instead of letting zip drop the tail
        # and the container report a count that does not match either list.
        fields=[field(name, label=label)
                for name, label in zip(_PROFILE_FIELDS, _PROFILE_COLUMNS, strict=True)],
        rows=[row] if profile.has_row else [],
        save_route=f"{PROFILE_SAVE_ROUTE}/{msn_id}",
        # An empty profile is a thing to FILL. One live instance holds this document with
        # no rows at all, and until there was a door it could only ever draw as "System".
        empty_text=("This instance keeps no profile of itself yet. Add one: the name is "
                    "what the roster, the switcher and every page that lists instances "
                    "will call it."),
        add_label="Add this instance's profile",
        identity_column=False,
        back=back,
        notice=(f"Edited in {profile.namespace} numbering, which is what this instance's "
                "own anchor speaks. Clearing a cell removes it."),
    )


#: The two configurations, named by the sandbox each one hosts.
#:
#: Operator, 2026-10-27: *"Since I am using the director app for both the registrar
#: sandbox hosting and the Grantee sandbox hosting, the actual app should be considered as
#: two different application, configured for both sandboxes."*
#:
#: THE SPLIT IS BY WHAT IS HOSTED, which is what makes them two applications rather than
#: one app with a filter:
#:
#: * **Instances** — the instances this host ESTABLISHED, and each one's own profile. A
#:   roster by the fact of hosting; opening a row reaches that instance's own
#:   `system/msn_profile`, in that instance's own numbering. `Establish` belongs here
#:   because minting an instance is how a row arrives. No host-root sandbox: every family
#:   reads the shell's, which over a hosted instance is that instance's own tree.
#:
#:   THE OPERATOR CALLS THIS SIDE "the Grantee sandbox", and this package may not.
#:   `grantee` is one host's word for its own clients — FND's — and `micyte` is the cut
#:   that is published to every other host, which is the rule
#:   `test_micyte_carries_no_hosting_business` holds this directory to and why that file
#:   allows this module none of it. `instances` is the published word for the same thing
#:   (`micyte.core.instances.list_portal_instances`, `INSTANCE_QUERY`), and it is what the
#:   tab is already called. The LABEL is the operator's to change; the id is persisted and
#:   is not.
#: * **Registrar** — the registrar's CARD INDEX, which is where an entity with no
#:   instance of its own lives (121 of 123 farm legal entities), and the entity table
#:   beside it. `domain_sandbox="registrar"` is the host-root reading the Domain tab has
#:   carried since 2026-10-19.
#:
#: The two readings of "the msn_profile" that this app has had to keep apart since
#: 2026-10-25 are now in two different APPLICATIONS, which is the clearest place for them:
#: a tab cannot be mistaken for its sibling when the sibling is not on the screen.
INSTANCES_VARIANT = "instances"
REGISTRAR_VARIANT = "registrar"

VARIANTS = (
    AppVariant(
        id=INSTANCES_VARIANT,
        name="Instances",
        summary="The instances this host established, and the profile each keeps of itself.",
        families=(
            Family("instances", "Instances", pane=_instances_pane),
            Family("establish", "Establish", tool=FarmOnboardingTool),
        ),
        domain_sandbox="",
    ),
    AppVariant(
        id=REGISTRAR_VARIANT,
        name="Registrar",
        summary="The registrar's card index, and the entities on it that hold no instance.",
        families=(
            # RENAMED 2026-10-25. It browses the registrar's card index — its own
            # docstring says so — which is where the 121 of 123 farm legal entities with
            # no instance of their own live. A tab named Profile beside a profile it
            # cannot reach was the whole defect.
            Family("directory", "Directory", tool=ProfileAdminEditViewer),
            # 2026-11-10: the registrar's entity types, each with its archetype, its
            # document and its counts — the Directory's own tool, by type first.
            Family("types", "Profile types", tool=ProfileTypesView),
            Family("network", "Network", tool=EntityProfileTable),
        ),
        domain_sandbox="registrar",
    ),
)

DECLARATION = AppDeclaration(
    tool_id=TOOL_ID,
    label="Channel Admin",
    # What it IS, since 2026-12-10 (the owner: "it's not just for Handywork, it's a channel
    # admin app"): one application, opened over one of the sandboxes a host administers. Its
    # own two are below; a host adds a configuration for each sandbox it keeps.
    summary=("One application over each sandbox a host administers, chosen at its top: the "
             "instances it established, the registrar, and any channel the host keeps."),
    icon="director",
    # The DEFAULT configuration's families. Read only by an app with no variants, which
    # this one has — kept as the union so a caller that builds the declaration without a
    # variant (a test, a published reader) still draws something whole rather than empty.
    families=tuple(f for v in VARIANTS for f in v.families),
    variants=VARIANTS,
    # And each channel a sandbox declares that nobody wrote a configuration for
    # (2026-12-12): it is administered here from the day it is declared, by its Channel tab
    # and its sandbox's tree, until somebody writes it families of its own. A channel a
    # module registers as a class is placed by its module.
    over_channels=True,
    requires=REGISTRAR,
    default_tab=DEFAULT_TAB,
    tab_query=TAB_QUERY,
    applies_to_archetype=("legal_entity_profile",),
    # THE HOST-ROOT SANDBOX NOW BELONGS TO THE CONFIGURATION (2026-10-27), and the two
    # answers differ — which is most of why these are two applications rather than one.
    # `VARIANTS` above carries each: `registrar` for the card index, "" (the shell's) for
    # the grantee roster. This remains as the DECLARATION-level default for a caller that
    # builds the hub without naming a configuration, and it keeps the reading the
    # 2026-10-26 fix established:
    #
    #   THE REGISTRAR'S tree ON THE HOST'S OWN ROOT, not the shell's `system` there. Until
    #   2026-10-26 the hub handed every family the shell's sandbox — on the operator's
    #   system root that is `system`, the one FND sandbox with no local domain, so the
    #   live tab painted "msn magnitude (1-1-5) missing or undecodable". A host manages
    #   the sandbox it keeps its hosted instances' cards in; that is the domain this app
    #   draws AT HOME. Opened over a hosted instance (`msn_filter` naming one) it draws
    #   that instance's own tree, as every other tab does (critic, 2026-10-27). A
    #   host-root reading, decided by the hub from the portal's own msn — never an
    #   override, never a literal.
    domain_sandbox="registrar",
)

Director = declared_hub(DECLARATION)
COMPOSES = Director.composes

register(Director())

__all__ = ["COMPOSES", "DECLARATION", "DEFAULT_TAB", "INSTANCES_VARIANT",
           "INSTANCE_QUERY", "PROFILE_SAVE_ROUTE", "REGISTRAR_VARIANT", "TAB_QUERY",
           "TOOL_ID", "VARIANTS", "Director"]
