"""The shell page's Content-Security-Policy: ENFORCED for scripts (2026-11-26), REPORTED for
the rest (2026-11-25).

ENFORCED (``POLICY_HEADER``, :data:`ENFORCED_DIRECTIVES`): a script only from the page's own
origin and never inline (no inline script, no inline event handler, no ``eval``); styles from
the page's origin or inline; no plugin; no ``<base>`` pointing elsewhere. The operator, on
2026-11-26, decided it is enforced once client pages show no reports: the operator's surfaces,
the local host and a client's own pages (PIM and the profile page) all measure zero places, and
the shell's scripts write no inline handler (``micyte/tests/unit/test_the_shell_writes_no_inline_handler.py``).

REPORTED ONLY (``REPORT_ONLY_HEADER``, :data:`SHELL_POLICY_DIRECTIVES`): everything above and
also what a page may fetch, frame or post to, and Trusted Types, which would refuse a string
handed to an HTML sink. The shell still hands HTML strings to ``innerHTML`` in many places, and
an enforced Trusted Types policy would blank the page. The browser reports each violation as a
``securitypolicyviolation`` event and to its console; no report endpoint collects them (an
unauthenticated POST sink is a surface of its own).
``fnd_app/tests/e2e/test_the_shell_policy_violations_only_fall.py`` counts the distinct places
a shell boot and its main surfaces violate it, and that count may fall, never rise.

Every host that serves the shell page sends :func:`shell_policy_headers` with it.
"""

from __future__ import annotations

SHELL_POLICY_DIRECTIVES = (
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob: https:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "frame-src 'self' https:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "require-trusted-types-for 'script'",
)
SHELL_POLICY = "; ".join(SHELL_POLICY_DIRECTIVES)
REPORT_ONLY_HEADER = "Content-Security-Policy-Report-Only"
POLICY_HEADER = "Content-Security-Policy"

#: What the browser REFUSES on the shell page: every way a script could run that is not one of
#: the page's own files. A subset of :data:`SHELL_POLICY_DIRECTIVES`, which is still reported.
ENFORCED_DIRECTIVES = (
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "object-src 'none'",
    "base-uri 'self'",
)
ENFORCED_POLICY = "; ".join(ENFORCED_DIRECTIVES)


def shell_policy_headers() -> dict[str, str]:
    """The headers the shell page is served with."""
    return {POLICY_HEADER: ENFORCED_POLICY, REPORT_ONLY_HEADER: SHELL_POLICY}


__all__ = ["ENFORCED_DIRECTIVES", "ENFORCED_POLICY", "POLICY_HEADER", "REPORT_ONLY_HEADER",
           "SHELL_POLICY", "SHELL_POLICY_DIRECTIVES", "shell_policy_headers"]
