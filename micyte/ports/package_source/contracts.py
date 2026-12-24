"""Package source port: where this instance's published packages come from.

THE SEAM THAT WAS GOVERNED BY THE WRONG ACTOR. The marketplace pull has worked since
``c040ae47`` — ``package_update_transport`` fetches a publisher's manifest, validates
every entry against its digests before caching, and the surface reads the cache so a
render costs no egress. What it had no shape for was *which source*. The address lived in
a ``private/config.json`` key (``gadget_catalogue``) and the act was granted on the
``instance_network`` binding, which is the same seam every other instance-to-instance call
uses. So an operator could not permit "pull a catalogue" without permitting it through a
seam that does other things, and the Ports surface — the page whose whole job is to show
what this instance reaches out to — did not list it at all.

Operator, 2026-10-22: *"I'd potentially like to have a cloud port type and github port
plugin so that resources like the market place can be forwarded when called upon."* Those
are layers 1 and 2 of the four (``docs/wiki/92-ports-as-four-layers.md``): this module is
the TYPE, and a package declaring a :class:`micyte.ports.tool_package.PortFill` over it is
the EXTENSION.

WHY THIS IS NOT ``tool_package``. ``tool_package`` stays in ``NOT_BINDABLE`` — it is what
an installable package IS, the marketplace's own contract, and a contract cannot be filled
by an adapter. The bindable thing is the SOURCE: one address, one publisher, one manifest.

ONE METHOD, and the omission is the design. A source says WHERE its manifest is; it does
not fetch it. The fetch belongs to the host's transport, which calls ``authorize`` first
and does not catch it — so a denial reaches the caller as a denial. A source that could
pull would be a source that authorized itself, which is the same reason
``ToolPackageSource`` carries ``available()`` and not ``install()``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

#: Ask a publisher for its package manifest.
#:
#: The grain an operator withholds, and it is one act rather than several because there is
#: only one thing to decide about: a pull discloses that this instance exists, which build
#: it runs, and that it is looking for packages. Splitting it into "fetch" and "read" would
#: offer a choice between two halves of a single disclosure.
OPERATION_PACKAGES_PULL = "packages.pull"


class PackageSourceError(ValueError):
    """A source that cannot say where its packages are.

    Raised rather than returned empty: "this source publishes nothing" and "this source is
    misconfigured" are different facts, and only one of them is the operator's to fix.
    """


@dataclass(frozen=True)
class PublishedCatalogue:
    """Where one publisher serves its manifest, and what to call it on a surface.

    ``label`` is for the operator and nothing else — the page says *which* catalogue it is
    listing rather than implying it. It defaults to the address's host, because a source
    that names no label should still draw as something a person recognises rather than as
    a blank cell.

    The URL is NOT validated for scheme or shape here. That rule belongs to the host's
    transport (``catalogue_url_problem``), which is where the egress actually happens and
    where a refusal can stop it; a second copy of the rule in this package would be free to
    disagree with the one that enforces it.
    """

    url: str
    label: str = ""

    def __post_init__(self) -> None:
        url = str(self.url or "").strip()
        if not url:
            raise PackageSourceError(
                "a published catalogue needs an address; a source that names none cannot "
                "be pulled from and would sit on the Ports surface looking configured"
            )
        object.__setattr__(self, "url", url)
        label = str(self.label or "").strip()
        if not label:
            from urllib.parse import urlsplit

            label = urlsplit(url).hostname or url
        object.__setattr__(self, "label", label)


@runtime_checkable
class PackageSourcePort(Protocol):
    """A place published packages come from.

    ``source_id`` is the same identifier ``ToolPackageSource`` carries, so a fill of this
    port and the source object the marketplace reads are recognisably one thing.

    HOW THE HOST BUILDS ONE, and why the constructor is part of this contract. A fill
    names a dotted path in ``PortFill.adapter_id`` — "the path is the package's own
    business, and an operator should never be in a position to type one wrong" — and
    until this port, nothing in the stack ever imported one: the path was recorded and
    never followed. The host now loads it, so there has to be ONE way to construct what
    it finds, or every fill would be a special case in the loader.

    That way is ``cls(url=..., label=...)``. It is the whole of what a package source
    varies by, which is also why phase 3's github fill is a second fill of this seam
    rather than a second implementation of the job.
    """

    source_id: str

    def catalogue(self) -> PublishedCatalogue:
        """The address this source publishes its manifest at.

        Raises :class:`PackageSourceError` when the source has not been told one.
        """
        ...


__all__ = [
    "OPERATION_PACKAGES_PULL",
    "PackageSourceError",
    "PackageSourcePort",
    "PublishedCatalogue",
]
