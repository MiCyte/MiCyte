# 95 — Messages and notifications

> Status: as-built. Messages between the two parties to a contract, delivery to another host, and notifications computed when the page opens. Delivery to another host is refused until its outbound grant is written
>
> [← Overview](00-overview-and-glossary.md) · [Network and contracts](90-network-contract-architecture.md) · [Channels](91-channels.md)

The Network page has two views beside the map: **Messages** and **Notifications**. Both are
about contracts. Two instances that hold a contract can write to each other, and what a
contract carries can bring an instance notices.

The pure part is [`micyte/core/contract_log.py`](../../micyte/core/contract_log.py). The
store, the delivery and the routes are in `fnd_app/instances/_shared/runtime/`
(`contract_messages.py`, `contract_delivery.py`, `contract_notices.py`).

## Who can write to whom

Only the two parties to a contract. An instance's partners are:

- every instance it holds a contract file with, unless the contract was revoked, rejected,
  terminated or expired; and
- for an instance a host keeps, the host itself, by the **default contract**. Every hosted
  instance has it and it leaves no contract file.

A message to anyone else is refused with `not_a_partner`.

## Two copies, each the holder's

Each party keeps their own copy of a conversation: a document named `messages_<partner msn>`
in their own `system` sandbox. A send writes the sender's copy and the recipient's. What
one party does to their copy changes nothing in the other's:

| Act | What it writes |
|---|---|
| Send | a message entry in both copies |
| Read | a read-through marker in the reader's copy (`r`, the last entry read) |
| Delete | a withdrawn marker in the deleter's copy (`x`); the message no longer shows there, and the copy says it was deleted |
| Account closed | a closing entry in each partner's copy (`c`); the partner keeps what they were sent |

A copy only grows. A deleted message is a later entry that says so, not a missing row, so
a copy never has a gap that nothing explains.

### What a row holds

Rows are the `contract_message` archetype: `utc`, `msn_id`, and a run of `title` lines.
`utc` is when it was written, `msn_id` is who wrote it, and the title lines hold the sealed
entry, 64 characters a line. The archetype is not a slot on the owner's tree.

A message is at most **2,048 bytes of UTF-8**. The page counts bytes, not characters,
because that is what a copy holds: 1,025 `é` are 2,050 bytes and are refused.

### Sealed at rest

The entry in a row is `<seq>:<kind>:<body>`, sealed with ChaCha20-Poly1305. Each copy has its
own key, derived with HKDF-SHA256 from the host's root seed, salt `mycite.v2.contract-log.v1`
and info `<owner>|<partner>`. The associated data binds the entry to its copy, its author and
its stamp, so a row moved to another copy, or credited to the other party, does not open.

`seq` is the entry's place in the copy. The row's address is not an order, so the sequence is
sealed inside the entry. Two entries with one sequence, or a row that does not open, are
reported as problems and not shown; the page says how many.

## A partner on another host

When the partner is on another host, the sender's copy is written and the message is
queued, sealed under the **contract's** symmetric key
([90](90-network-contract-architecture.md)) with a sequence number of its own. The outbox
(`private/contracts/outbox.jsonl`) holds sealed envelopes only.

A send tries once, for at most five seconds. What is not taken stays queued, and
`fnd_app/scripts/deliver_contract_messages.py --apply` tries again. The peer's door is
`POST /__instance/contract/message`. It files the message into its instance's copy once: a
replay, a wrong key, an unknown contract or a tampered envelope all get the same refusal.

Delivery calls out as the actor `automation:contract_message_delivery`, operation
`contract.message`. Like every actor that calls out, it is refused until a grant names it:
`fnd_app/scripts/grant_contract_message_delivery.py` writes that grant (dry run by default).
Until then, messages to another host wait in the outbox, and the sender is told so beside
the message.

A message cannot be queued for a contract that has not finished its handshake. With no key
there is nothing to seal it with, and the send is refused.

## Notifications

Notifications are computed when the view opens; nothing is stored for them.

- **Messages unread**, one line per partner, linking to Messages.
- **Updates to what a contract carries.** A pin in one of the instance's sandboxes whose
  source has moved on is offered as an update, when the source is a resource a contract
  carries. A file contract names its resources in `tracked_resource_ids`. The default
  contract names the host's in a `default_contract` document in the host's registrar
  sandbox, one text note a resource id (`rc.<host msn>.<sandbox>`), named by
  `fnd_app/scripts/seed_default_contract.py`. The defaults are the shared libraries the
  host gives every instance: the archetypes, the registrar and the taxonomy.

**Update** moves that one pin to the source's current version, through the same repin the
Sources view uses. Only a pin offered as a notice can be taken this way, and nothing is
taken on its own.

## When an account is deleted

`fnd_app/scripts/close_account_messages.py` is the messages half of an account deletion.
It refuses unless a deletion request is on file. Each partner this host keeps gets the
closing entry in its copy, and the closing instance's own copies are removed. A partner on
another host keeps its copy there. Like every store write, it rehearses on a copy first and
backs the store up before `--apply`.

## Routes

The host names its doors in the page's payload (`view.api`), and the page calls whatever it
is given, so a host serves them where its own door is. Relative to that door:

| Route | What it does |
|---|---|
| `GET messages` | every conversation, with what is unread |
| `GET messages/<partner>` | one conversation |
| `POST messages/<partner>` | `send`, `read` or `withdraw` |
| `GET notices` | the notifications |
| `POST notices` | `update`: take one offered update |

Another host carries a message in at `POST /__instance/contract/message`.

A signed-in client is always their own instance, whatever the request names.
