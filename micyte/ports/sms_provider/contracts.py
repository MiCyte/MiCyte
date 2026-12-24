"""SMS provider port — one text message, sent on the instance's behalf. CONTRACT ONLY.

The Oveure refinement (TASK-2026-08-14-002) left this declared-available and unused by the
operator's explicit wish, exactly as ``email_provider``. **That stopped being true on
2026-10-27**, when the operator sold SMS as a metered service (D3/D5 of
TASK-2026-10-26-012): ``fnd_app/packages/peripherals/sms`` now fills it against FND's own
AWS account. The posture this module keeps is the one that matters — contract only: no
peripheral, no route, no HTTP client, and ``external_call_policy`` governing every send.

The SERVICE token is the provider (``aws_sns`` — the operator named AWS text messages);
one operation, the withholdable grain.

## The destination fence, and why it lives HERE

:func:`require_destination` is the port's, not the adapter's, for the reason the port owns
every other refusal: *the port owns the question and the refusal; the host owns the facts*.
The MECHANISM is a dialing-prefix match; the LIST is FND's commercial decision and arrives
from the host at construction.

It exists because a price card written against one country's cost is a rate card that lies
everywhere else. AWS charges per message per destination, and the spread is not a margin
question — a single international send can cost ten to a hundred times a US one, which
inverts the margin on a whole monthly tier. The tiers were priced against US cost, so the
fence ships with the adapter or the card is false.

**``+1`` IS NOT "THE US".** It is the North American Numbering Plan: Canada and some twenty
Caribbean territories dial it, and AWS prices several of them well above the US. So the
match is by PREFIX and LONGEST ONE WINS, with a denial beating an allowance of the same
length — which is what lets ``+1`` be sold while ``+1809`` is refused, without this module
carrying an area-code table that would start drifting the day it was written.

An EMPTY allow-list refuses everything. A fence that defaults to open is not a fence, and
the one mistake available here spends somebody else's money.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

#: The one operation an SMS grant is written against.
OPERATION_MESSAGE_SEND = "message.send"

#: The provider this deployment would bind — AWS SNS is the named text-message rail.
SERVICE_AWS_SNS = "aws_sns"


class SmsProviderError(ValueError):
    """A message is malformed before any provider is asked."""


@dataclass(frozen=True)
class SmsMessage:
    """What a send WOULD carry: an E.164-shaped number and a body, both required."""

    to: str
    body: str

    def __post_init__(self) -> None:
        for name in ("to", "body"):
            if not str(getattr(self, name) or "").strip():
                raise SmsProviderError(f"sms_message.{name} is required")
        if not str(self.to).strip().startswith("+"):
            raise SmsProviderError(
                "sms_message.to must be E.164 (+<country><number>) — a bare local "
                "number is one two carriers dial differently")


def _longest_match(number: str, prefixes: tuple[str, ...]) -> str:
    """The longest prefix in ``prefixes`` that ``number`` starts with, or ``""``."""
    best = ""
    for prefix in prefixes:
        token = str(prefix or "").strip()
        if token and number.startswith(token) and len(token) > len(best):
            best = token
    return best


def require_destination(
    to: str, *, allowed: tuple[str, ...], denied: tuple[str, ...] = (),
) -> str:
    """The dialing prefix that permits ``to``. Raises :class:`SmsProviderError` otherwise.

    Longest prefix wins, and a denial of equal length beats an allowance, so a list may
    sell ``+1`` and still refuse ``+1809``. Returns the allowing prefix because the caller
    that asks "may I send here" usually also wants to say which rate band it fell in.

    Refused BEFORE the provider is asked, and refused with the number ELIDED past its
    prefix: a refusal that echoes a full phone number back into a log is a refusal that
    writes somebody's number somewhere nobody chose.
    """
    number = str(to or "").strip()
    if not number.startswith("+"):
        raise SmsProviderError(
            "sms_message.to must be E.164 (+<country><number>) before a destination can "
            "be judged")
    allow = _longest_match(number, tuple(allowed or ()))
    deny = _longest_match(number, tuple(denied or ()))
    shown = number[: max(len(allow), len(deny), 3)] + "\u2026"
    if not allow:
        raise SmsProviderError(
            f"{shown} is not a destination this instance sends to. The allowed dialing "
            f"prefixes are {', '.join(allowed) or '(none — nothing may be sent)'}; a "
            "message rate is priced per destination, so sending outside them bills FND at "
            "a rate the card never quoted.")
    if deny and len(deny) >= len(allow):
        raise SmsProviderError(
            f"{shown} is refused by the denied prefix {deny!r}, which is at least as "
            f"specific as the allowance {allow!r}. A denial of equal length wins, so a "
            "band inside a sold region can be withheld without withdrawing the region.")
    return allow


@runtime_checkable
class SmsProviderPort(Protocol):
    """The seam a binding fills. ``provider_id`` is the service token a grant names."""

    @property
    def provider_id(self) -> str: ...

    def send_message(self, message: SmsMessage) -> str:
        """Send; return the provider's message id. authorize_external_call FIRST."""


__all__ = [
    "OPERATION_MESSAGE_SEND",
    "SERVICE_AWS_SNS",
    "SmsMessage",
    "SmsProviderError",
    "SmsProviderPort",
    "require_destination",
]
