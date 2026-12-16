"""Who may talk to the vision service.

Every endpoint - `/ws`, `/preview`, `/camera` and all of `/api` - is open only
to pages served from this machine. Without that check, any website open in the
browser could connect to ``127.0.0.1:8765``, read the camera-derived stream and
call the accounts API.

A missing ``Origin`` header means a non-browser client (our tests, the record
and replay tools, curl), which is allowed: those already run with the user's own
file access.
"""

from __future__ import annotations

from urllib.parse import urlsplit

ALLOWED_ORIGIN_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]", "::1"})


def origin_allowed(origin: str | None) -> bool:
    """True when `origin` is a local page, or absent (a non-browser client)."""
    if origin is None:
        return True
    return urlsplit(origin).hostname in ALLOWED_ORIGIN_HOSTS
