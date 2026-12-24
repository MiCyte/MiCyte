# Oveure

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md) · [All applications](46-the-applications-as-built.md)

Oveure edits a sandbox's local domain and the writing attached to its nodes, reads and triages the instance's mail, and shows the automation and AI seams the instance declares.

| | |
|---|---|
| Package | `oveure`, version 1.3.0 |
| Kind | App. Hub tool `oveure` |
| For | Any instance; every instance holds a local domain |
| Own sandbox | Yes. Its namespace is copied from the instance's own core anchor at install (`""`, inherit) |
| Ports | Employs `ai_provider`, `email_provider`, `sms_provider` |
| Preview | [Demo](https://micyte.com/demo?gadget=oveure) |

[Almanac](46a-almanac.md) is listed under Oveure in the marketplace.

## What it turns on

Installing exposes two tools: `oveure` (the hub) and `lcl_editor`. `lcl_editor` is scoped to the app's sandbox: the hub's Domain tab edits that sandbox's tree, while the standalone editor follows the instance switcher across sandboxes.

| Tab | Content |
|---|---|
| Domain (default) | `lcl_editor`, full width. The tree is the navigation, the selection and the editing surface. Documents are created, titled, attached and searched here; a node refers to a document by naming its slot in its own definition row. Writing attached to a node is drawn on that node. |
| Inbox | `inbox_viewer`: received mail, judged against the Domain tab's tree. The pane reads no mail itself; it declares routes and the client requests them. Reading, triaging and answering are separate calls, each separately granted. |
| Config | Read-only: the registered automation routines (declared, refused until granted), scheduling (none; routines run by hand), the AI providers, and the email and SMS ports with their operation counts. Binding and grant status are on the Ports page, not here. |

## What it reads and writes

Requires the `lcl_domain` document (archetype `local_domain_log`). `lcl_editor` declares these writes:

- Types and records: `define_type`, `delete_type`, `define_record_type`, `define_root_type`, `create_instance`, `save_instance`, `delete_instance`
- Nodes: `insert_node`, `rename_node`, `move_node`, `delete_node`, `set_node_icon`
- Documents: `create_document`, `attach_document`, `detach_document`, `file_artifact`
- Notes: `save_note`, `save_node_note`

[Local domain log](43-local-domain-log.md) describes the tree these writes change.

## Ports

| Port | Calls declared | Filled by |
|---|---|---|
| `ai_provider` | `anthropic` `messages.create`, `openai` `messages.create` | [Claude](46c-claude.md) for `anthropic`. No extension fills `openai` |
| `email_provider` | `mailbox.list`, `message.fetch`, `message.send`, `message.forward` | [FND Service](46f-fnd-service.md) |
| `sms_provider` | `message.send` | No extension in the published catalogue |

The AI provider is used by the ask relay (`/portal/api/v2/oveure/ask`), which sends a draft to the bound provider and returns the reply unsaved, and by inbox triage, which asks the provider to choose a node of the tree and refuses any answer that names a node the tree does not hold.

## Status

Built and published. A demo exists. Scheduling of routines is not built.

## Source

- [`micyte/tools/oveure.py`](../../micyte/tools/oveure.py): the hub and the Config tab
- [`micyte/tools/lcl_editor.py`](../../micyte/tools/lcl_editor.py): the Domain tab
- [`micyte/tools/inbox_viewer.py`](../../micyte/tools/inbox_viewer.py): the Inbox tab
- [`micyte/automation/README.md`](../../micyte/automation/README.md): the routine register
- [`micyte/tools/_packages.py`](../../micyte/tools/_packages.py): `_oveure_package`
