"""Anonymous visitors: the token a visitor holds and the rules around it. Pure: no I/O.

While ``AUTH_MODE=anonymous`` a visitor is identified by a random session token, sent where a
Clerk token would be (``Authorization: Bearer <token>``). Only the token's SHA-256 is stored
(``users.anonymous_token_hash``), so a copy of the database cannot be replayed as a session. The
token is 256 bits of randomness: nobody can guess another visitor's.

A visitor has the ``anonymous`` role. It may own projects (like an administrator, and only its
own); it is never an administrator and never reaches ``/v1/admin`` or the training screens.
"""

from __future__ import annotations

import hashlib
from typing import Final

AUTH_MODE_CLERK: Final = "clerk"
AUTH_MODE_ANONYMOUS: Final = "anonymous"

TOKEN_PREFIX: Final = "anon."
"""Tells the API which verifier a bearer token is for; a Clerk JWT never starts with it."""

ANONYMOUS_EMAIL_DOMAIN: Final = "anonymous.invalid"
"""``.invalid`` is reserved (RFC 2606): it can never be a real, deliverable address."""

LAST_SEEN_RESOLUTION_SECONDS: Final = 3600
"""``last_seen_at`` is refreshed at most this often (not a write per request)."""


def looks_like_token(value: str) -> bool:
    return value.startswith(TOKEN_PREFIX)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def email_for(token_hash: str) -> str:
    """A unique placeholder address: ``users.email`` is required, unique and must look like one.
    Derived from the token's hash (never the token), so the row's id stays the database's UUIDv7."""
    return f"anon-{token_hash[:32]}@{ANONYMOUS_EMAIL_DOMAIN}"


LOOPBACK_HOSTS: Final = frozenset({"127.0.0.1", "::1"})

FORWARDING_HEADERS: Final = frozenset(
    {"x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "forwarded"}
)
"""Headers a reverse proxy adds. Behind one, every caller reaches the API from the proxy's own
(loopback) address, so their presence means "do not trust the address"."""


LOOPBACK_HOST_NAMES: Final = frozenset({"localhost", "127.0.0.1", "[::1]"})


def names_this_machine(host_header: str | None) -> bool:
    """Whether a ``Host`` header (with or without a port) names the loopback interface.

    A web page elsewhere can point its own host name at 127.0.0.1 and have the person's browser
    call this API as if it were same-origin (DNS rebinding). The connection then looks local, but
    the ``Host`` header still carries the attacker's name.
    """
    if not host_header:
        return False
    value = host_header.strip().lower()
    name = value.partition("]")[0] + "]" if value.startswith("[") else value.partition(":")[0]
    return name in LOOPBACK_HOST_NAMES


def local_workspace_applies(
    *,
    environment: str,
    owner_email: str,
    client_host: str | None,
    host_header: str | None,
    header_names: list[str],
) -> bool:
    """Whether an anonymous session may work as the configured local workspace owner.

    Every condition must hold: the feature is configured, the API runs in development, the caller
    is the loopback address itself, it addressed this machine by a loopback name and no proxy has
    forwarded the request. Any doubt means no.
    """
    if not owner_email.strip():
        return False
    if environment != "development":
        return False
    if client_host not in LOOPBACK_HOSTS:
        return False
    if not names_this_machine(host_header):
        return False
    return not any(name.lower() in FORWARDING_HEADERS for name in header_names)


def needs_last_seen_refresh(seconds_since_last_seen: float | None) -> bool:
    """``None`` means the visitor has never been seen since being created."""
    return (
        seconds_since_last_seen is None or seconds_since_last_seen >= LAST_SEEN_RESOLUTION_SECONDS
    )


def is_idle(seconds_since_seen: float, *, days: int) -> bool:
    """Whether a visitor has not been seen for ``days``. (Times are passed in as elapsed seconds:
    the domain reads no clock and does no date arithmetic.)"""
    return seconds_since_seen >= days * 86400
