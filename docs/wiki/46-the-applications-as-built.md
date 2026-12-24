# 46 — The applications

> Status: as-built (index)
>
> [← Overview](00-overview-and-glossary.md)

The published catalogue holds ten packages: seven applications, which expose tools, and three extensions, which fill ports and expose no tools. This page lists them and states what installing one changes.

Each package is declared in [`micyte/tools/_packages.py`](../../micyte/tools/_packages.py). The facts on the application pages are read from those declarations.

## Almanac

App. Farm fields and plots on the local domain, planting plans, and the taxonomy search. [Almanac](46a-almanac.md)

## ERP

App. Products, stock, supply, sales and standing offers. [ERP](46b-brevat.md)

## Claude

Extension. Fills `ai_provider` with Anthropic's Messages API. [Claude](46c-claude.md)

## Channel Admin

App. A hosting instance's roster of the instances it established, and the registrar's profiles. [Channel Admin](46d-director.md)

## Enchir

App. Projects on the local domain and how the instance's website presents them. [Enchir](46e-enchir.md)

## FND Service

Extension. Fills `email_provider` and `site_hosting` with FND's hosted mail and website services. [FND Service](46f-fnd-service.md)

## Oveure

App. The local domain editor, the inbox, and the instance's automation and AI seams. [Oveure](46g-oveure.md)

## Client Portal

App. A hosted client's own account, website and mail. [Client Portal](46h-pim.md)

## Published catalogue

Extension, not an application. Fills `package_source` with a pull-only reader of a publisher's catalogue; described on [the marketplace page](93-the-marketplace.md).

## CRM

App. The week, jobs, contacts and canvassing for an instance that sells services (formerly Quiar – Freelancer). [CRM](46i-quiar-freelancer.md)

## What installing changes

Installing does not add code; a declaration enables tools the build already holds ([the marketplace](93-the-marketplace.md)). An install does two things:

1. Writes `tool_exposure` for the package's tools, so the rail and the palette show them.
2. Provisions the tools' declared requirements: the blank documents they need, the `sources` rows they read from other sandboxes, and the app sandbox if the package declares one.

It records the install under `installed_packages` in the instance's configuration. It grants nothing. Exposure is not authorization: datum writes are decided by the write policy ([`micyte/ports/datum_write_policy/`](../../micyte/ports/datum_write_policy/README.md)), and external calls by the grant layer ([the four layers](92-ports-as-four-layers.md)). Both deny when no grant exists.

Uninstalling sets exposure to false. It deletes no data, and it leaves the sandbox's namespace claim (`sandbox_namespaces`) in place.

## An app and the sandboxes it is enabled for

An app is installed once an instance, on one sandbox, and the install provisions what it reads there. It may then be enabled for other sandboxes of the same instance. Enabling provisions nothing and grants nothing: it records the sandbox on the instance's own install (`enabled_for`), and the app can be opened there.

- The opened app's head says which sandbox it is on. Its switch lists the sandboxes the app is enabled for, then the instance's other sandboxes under "Open on another sandbox".
- On a sandbox it is not enabled for, an app draws as it always has, and its head offers **Enable for** that sandbox.
- On a sandbox it is enabled for that does not hold a document it requires, the app is not built. Its panel says which: "CRM reads job_log, contacts, canvass_log and projects, and agnet holds no documents by those names." The sentence is `build_panels`' `lacking` hook in [`micyte/ui/panels.py`](../../micyte/ui/panels.py); the host answers it from the same `unmet_requirements` the install asks, both halves. Where the sandbox's anchor does not define a field the app writes, the sentence names the fields and sends the reader to another sandbox, because no document added to the sandbox changes what its anchor defines.
- **Remove from** takes the app off a sandbox it was enabled for and deletes nothing. The sandbox it was installed on is left by uninstalling.
- An app that declares configurations (Channel Admin) draws no second switch: its configurations are its sandboxes.

Enabling is judged as `install_package` and removing as `uninstall_package`, against the sandbox named. The switch is drawn on the operator's portal. A client's door opens an app on the sandbox its tile opens.

## Why a tool shows on one sandbox and not another

`instance_can_use(tool_id, *, held_documents, sandbox)` in [`micyte/tools/_registry.py`](../../micyte/tools/_registry.py) decides, per sandbox, whether a tool is offered. The rail and the palette both call it.

- Every document in the tool's `documents` must be held.
- At least one document in `documents_any` must be held, when the tool declares any.
- Every field the tool writes must be writable in the sandbox's anchor. This check is skipped when no sandbox is given.
- When the store cannot be read (`held_documents` is `None`), the answer is yes.

An application's tabs therefore vary with the selected sandbox. A tab is absent when the sandbox does not hold what the tab reads.

## App sandboxes

A package may declare an `AppSandbox`. Its `namespace` names the field-registry namespace the sandbox's anchor uses:

- `""` means inherit: the anchor is a copy of the instance's own core anchor, resolved per instance at install (Oveure, Client Portal).
- A token names the anchor to copy: `registrar` (Quiar), `farm` (ERP).

`scripts/bootstrap_app_sandbox.py` performs the copy. An `AppSandbox` may also list documents beyond what its tools require (ERP's `plantings`).

## Scoped features

`scoped_features` with scope `app_sandbox` pins a tool to the app's own sandbox inside the hub. The same tool opened on its own still follows the instance switcher.

| Package | Scoped tool | In the hub | On its own |
|---|---|---|---|
| Quiar | `calendar` | This sandbox's schedule | All sandboxes, with toggles |
| Quiar | `contacts_manager` | This sandbox's contacts | Any contacts document |
| Oveure | `lcl_editor` | This sandbox's tree | The selected sandbox's tree |

## Declared hubs and lineage

Almanac and Channel Admin are declared hubs ([`micyte/tools/_declared_hub.py`](../../micyte/tools/_declared_hub.py)). An `AppDeclaration` lists families; each family is a tool, a lifted tab of another tool, or a pane, optionally drawn only `when` a condition holds. The Domain tab is always last. An app that governs a channel also draws a Channel tab before Domain, which no declaration lists ([91](91-channels.md#the-channel-tab)). An app may have several configurations (`AppVariant`); Channel Admin has two.

`descends_from` names one core package. It affects only where the marketplace draws the package and the manifest; it is one hop deep. Almanac descends from Oveure; Channel Admin descends from Enchir.
