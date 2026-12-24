# The Localitor (`lcltr_id`) — withdrawn

The Localitor was an instance's own tree, specified as a tree of its own and kept beside the
local domains. It was withdrawn before any version of the standard was published: an
instance already keeps a tree for each of its sandboxes, and the one its `system` sandbox
keeps can say where everything inside the instance is.
[`system-tree.md`](system-tree.md) is that page now.

| The Localitor said | The system tree says |
|---|---|
| `1`, the instance | `1`, the root of the system sandbox's local domain |
| `1-s`, a sandbox | `1-4-s` |
| `1-s-r`, a source | `1-4-s-r` |
| `1-s-r-v`, a version | `1-4-s-r-v` |
| an `lcltr_id` | an `lcl_id` |
| every document of a sandbox is a source, minted with the document | a document is a source once it is given an address (§4) |
| §5, §6, §7 and §8 | §5, §7, §8 and §9 |

The library's draft table had a structure, a space and an id for the Localitor. Their
addresses are withdrawn and are given to nothing else ([`msl.md`](msl.md) §7). A store made
while the reference kept a Localitor was made from that earlier draft, and is not read with
this one.

No field, code or status of a frame changed ([`frame.md`](frame.md)). A path that names a
node beneath the instance is one ordinal longer.
