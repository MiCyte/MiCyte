"""``email_verification_sync`` — write each mailbox's verification stage onto its person.

A contact carries its email-verification stage as a datum tuple: the ``status_ref`` run
of ``natural_entity_profile`` names a word of the sandbox's ``contact_status`` vocabulary
(``unverified``, ``verification_sent``, ``verified``). Today that tuple is set by whoever
writes the contact (``save_contact(stage=...)``, the demo seed). This routine is the
recurring writer: it reads how far each of the instance's MAILBOXES has got through
send-as verification and sets the word on the contact that mailbox belongs to.

**It declares a CALL and a WRITE.** The call is ``aws:identity.read`` — the one read-only
SES operation, the same one the readiness probe uses — and the write is
``set_contact_stage`` on the ``contact`` kind in the run's sandbox. Declaring both is the
request: an operator grants each separately, and a routine holding the call alone can
observe and not record.

**The join is the PERSON's address, never an email string.** A mailbox profile names its
owner in ``identity.single_user_msn_id``; a contact row names its subject in its
``msn_id`` cell. Those two are joined. Matching ``info@example.org`` against a contact's
email cell would set a stage on whoever typed the same address into a form — a different
person, the same string. A profile with no owner is COUNTED as unjoined and left alone;
the count is in every decision's reason so an operator can see how much of the instance
this routine can reach. Measured 2026-10-27: ``single_user_msn_id`` is empty on all 50
live profiles, so on the live host this routine joins nothing until the operator fills
the field (the profile edit route accepts it) — it ships idle, and says so.

**It ships refusing.** No grant exists until somebody writes one
(``fnd_app/scripts/grant_email_verification_sync.py``), so every line reads DENIED on a
fresh instance. That is the resting state, not a misconfiguration.

**Idempotent.** A contact already at the observed stage is "current" and produces no
effect; a second run after a first has nothing to set. The write itself
(``set_contact_stage``) answers ``changed: []`` on a row at its stage, so even a repeated
effect writes nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from micyte.ports.datum_write_policy import DeclaredWrite
from micyte.ports.external_call_policy import DeclaredCall

from .._contract import RoutineContext, RoutineDecision, RoutineEffect

#: The service token the AWS peripheral is granted under. Host-side (`fnd_app`), and
#: `micyte` may not reach there — pinned by a test that compares the two.
_AWS = "aws"

#: What it writes: the contact kind, through the stage writer's own action. No sandbox:
#: bound to the run's (`--sandbox system`), because the contacts live in the instance's
#: core sandbox and the run names which.
CONTACT_KIND = "contact"
SET_STAGE = "set_contact_stage"

#: Where the host hands the source in. See
#: `fnd_app/instances/_shared/runtime/contact_stage_source.py`.
RESOURCE = "email_verification"


def _as_text(value: object) -> str:
    return "" if value is None else str(value).strip()


class EmailVerificationSyncRoutine:
    """Declared, refusable, and driven by hand until an operator grants it.

    `evaluate` reads nothing itself. The mailbox profiles, the SES probe and the contact
    books all arrive through ``context.resources[RESOURCE]`` — the host wires them, and
    this module never learns where a profile is kept or what a store looks like. That is
    not fastidiousness: `micyte` may not import `fnd_app`, and a routine that reached for
    either directly could not ship in the published package.

    The source offers three verbs:

    * ``observe()`` — one record per mailbox profile: ``address``, ``msn_id`` (the owner,
      or ``""``), ``stage`` (a ``contact_status`` word) and ``via`` (how the stage was
      established: ``email`` / ``domain`` for an SES identity, ``profile`` for the
      profile's own workflow blocks).
    * ``current_stage(msn_id)`` — the word the person's contact row holds, ``""`` when the
      row has no stage yet, ``None`` when no SINGLE contact row names that person (none
      does, or two do — a household — and the join will not guess which).
    * ``set_stage(msn_id, word)`` — the write, applied only inside an effect.
    """

    routine_id = "email_verification_sync"
    label = "Email verification sync"
    summary = (
        "Read how far each of this instance's mailboxes has got through send-as "
        "verification and write that stage onto the contact the mailbox belongs to — "
        "joined by the owner's address, never by an email string."
    )
    writes = (DeclaredWrite(document_kind=CONTACT_KIND, action=SET_STAGE),)
    calls = (DeclaredCall(service=_AWS, operation="identity.read"),)

    def evaluate(self, context: RoutineContext) -> RoutineDecision:
        source = context.resources.get(RESOURCE)
        if source is None:
            return RoutineDecision(
                fired=False,
                reason=(
                    "no email verification source in this run's resources: the host wires "
                    "the mailbox profiles, the SES probe and the contact books, and without "
                    "them this routine has nothing to observe and nowhere to write"
                ),
                effects=(),
            )

        observed = tuple(source.observe())
        joined = [entry for entry in observed if _as_text(entry.get("msn_id"))]
        unjoined = len(observed) - len(joined)
        due: list[Mapping[str, Any]] = []
        nobody = 0
        current = 0
        for entry in joined:
            held = source.current_stage(_as_text(entry.get("msn_id")))
            if held is None:
                nobody += 1
                continue
            if _as_text(held) == _as_text(entry.get("stage")):
                current += 1
                continue
            due.append(entry)

        tally = (
            f"{len(observed)} mailbox profile(s): {len(joined)} joined to a person by "
            f"single_user_msn_id, {unjoined} unjoined, {nobody} whose person has no single "
            f"contact row in these books, {current} already at their stage"
        )
        if not due:
            return RoutineDecision(fired=False, reason=f"nothing to set — {tally}", effects=())

        return RoutineDecision(
            fired=True,
            reason=f"{len(due)} stage(s) to set — {tally}",
            effects=tuple(
                RoutineEffect(
                    write=self.writes[0].bound_to(context.sandbox_id),
                    description=(
                        f"set {_as_text(entry.get('address'))} → {_as_text(entry.get('stage'))} "
                        f"(via {_as_text(entry.get('via')) or 'profile'}) on "
                        f"{_as_text(entry.get('msn_id'))}"
                    ),
                    apply=lambda entry=entry: source.set_stage(
                        _as_text(entry.get("msn_id")), _as_text(entry.get("stage"))),
                )
                for entry in due
            ),
        )


__all__ = ["CONTACT_KIND", "RESOURCE", "SET_STAGE", "EmailVerificationSyncRoutine"]
