# 92 — Ports: type, extension, binding, grant

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md)

A port is a seam through which an instance uses an outside service (email, SMS, an AI
provider, site hosting, payments, a package source). Whether a port works on an instance is
four separate facts, each in its own module:

| # | Layer | Question | Module |
|---|---|---|---|
| 1 | **Type** | Which ports can exist. | [`micyte/ports/port_catalog/contracts.py`](../../micyte/ports/port_catalog/contracts.py) |
| 2 | **Extension** | Which installed package can fill a port. | [`micyte/ports/tool_package/contracts.py`](../../micyte/ports/tool_package/contracts.py) (`PortFill`) |
| 3 | **Binding** | Which extension this instance chose for a port. | [`micyte/ports/port_binding/contracts.py`](../../micyte/ports/port_binding/contracts.py) |
| 4 | **Grant** | Whether the bound calls may be made. | [`micyte/ports/external_call_policy/`](../../micyte/ports/external_call_policy/) |

A port works when all four hold.

## 1. Type

`port_types()` returns the declared port types, in display order:

| Port | Kind |
|---|---|
| `email_provider` | Mail aliases, forwarding, held delivery. |
| `sms_provider` | Text messages. |
| `ai_provider` | Model messages. |
| `site_hosting` | A published website. |
| `commerce_offering` | A storefront. Its operations are the payment vendor's (for example `paypal:order.capture`), so `PortType.names_its_operations` is false. |
| `package_source` | Where packages are pulled from ([93](93-the-marketplace.md)). |
| `payment_instrument` | A stored means of payment. |

The list is written in the module, not derived from the `micyte/ports/` directory.
`NOT_BINDABLE` lists the port modules that are not bindable, each with a reason (for
example `datum_write_policy` and `port_binding`, which are the policies a binding is judged
by). `fnd_app/tests/unit/test_port_catalog.py` asserts the two lists together cover the
directory exactly. Each type's operations are imported from its port's contract module.
`port_type()` raises `UnknownPortType` for an id that is not declared.

## 2. Extension

An extension is a package whose manifest declares `PortFill` entries: which port it fills
and the functions it performs. It installs no tools. `eligible_fills(port_id, packages)`
returns the installed packages that can fill a port, and raises `ToolPackageError` for an
unknown port.

## 3. Binding

A `PortBinding` records which extension fills which port for which msn. Its calls are built
from the extension's declared functions; the operator does not type them.
`declared_call_requests(binding)` and `declared_write_requests(binding)` turn a binding into
the requests layer 4 and the datum write policy check. The Ports surface writes bindings
through `fnd_app/instances/_shared/runtime/port_binding_write_runtime.py`
(`bind_extension`, `unbind_port`). Neither form writes a grant.

## 4. Grant

`require_external_call` checks an `ExternalCallRequest` against the instance's
`ExternalCallGrant` entries and raises `ExternalCallDenied` when none matches. There is no
default grant: every actor is denied until an `external_call_grants` entry is added to the
instance's configuration. `fnd_app/scripts/check_external_call_grants.py` prints the entry a
binding needs.

Datum writes differ: their policy derives a default from the store (the operator may write
the instance's own sandboxes). Nothing in the store implies a right to call an outside
service, so external calls have no default.

The host derives the actor for each call site. A grant written for a different actor than
the one a call site resolves to matches nothing and the call is refused.

Binding and granting are separate writes, so a port can be bound and not granted. The Ports
surface shows that state as waiting, not as a fault.

## The instance graph

Home opens on the instance, drawn as a graph of discs. Its facts are gathered by
[`micyte/tools/instance_diagram.py`](../../micyte/tools/instance_diagram.py) and turned into
the drawing by [`micyte/tools/instance_graph.py`](../../micyte/tools/instance_graph.py). The
instance stands in the middle with its parts around it. A part that has a level of its own
opens it: the part in the middle, a small house that goes back, and what the part holds.

| Part | Its level holds | Selecting one of those opens |
|---|---|---|
| Apps | Each app installed on this msn, and the Marketplace | An overlay: where the app lives, the ports it uses, its version and state, and the link that configures it |
| Data | Each sandbox the instance holds, under the name its own page prints | That sandbox's tree, in the same discs |
| Ports | A socket for each port an installed app uses or a binding fills, with what fills it | An overlay: what fills it, what could, and which apps use it |
| Devices | Each manager seated in the instance with the modules it manages, and each module seated with no manager | An overlay: where the device sits, who manages it, what it last said and how full its document is |
| Extensions | Each installed extension that fills or could fill a socket, with the sockets it fills | An overlay: what it fills here and what it could |
| Settings | The pages the instance is set on | That page |

Network and Profile are parts too, and open their pages. Devices is joined to Ports, because
a device reaches the instance through a port. Extensions is a level that is not on the first
ring: the side bar's Extensions row opens it. The first level draws Data with up
to three discs for what it holds; past that the third says how many more there are and opens
Data's level. The level is the page's `group`, set through the shell, so the address says
where the reader is, Back undoes it and a reload keeps it.

A sandbox opened from Data's level is drawn as its tree in the same discs
([43](43-local-domain-log.md#where-the-name-is-printed)): the sandbox's disc at the head, and
over it a smaller disc that is Data. `way_back_to(level)` states that disc (the level's own
name, glyph and `group`), and the host hands it to the tree as `back` with the address of
the level, so a press on it returns there. The page that draws the graph is titled Home.

Socket states:

| State | Label | Layers |
|---|---|---|
| open | "nothing fills it yet" | 1–2: no binding |
| refused | "waiting to be allowed" | 3 without 4 |
| working | "working" | 3 and 4 for every bound function |

A line is structure: the instance to a part, a part to what it holds. A relation (what fills
a port, which app uses it) is said in the overlay. A working socket and one that waits to be
allowed wear a ring, with the state written beneath the name; an open socket wears neither.
With `static=True` the graph has no links, no overlays and nothing focusable, and its first
level draws every part with all it holds; accounts that cannot change their instance see
this form ([96](96-accounts-and-hosting.md)).
