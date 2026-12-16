"""Login tokens.

A successful sign-in returns an opaque token (24 random bytes, URL-safe). The
browser keeps it in ``localStorage`` and sends it as ``Authorization: Bearer
<token>`` on every ``/api`` call.

Tokens live in memory only, so restarting the vision service signs everyone out.
That is the right trade for a local, offline, single-machine study tool: there
is no token file to steal, and a restart is a deliberate act by whoever is
sitting at the machine.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass


@dataclass
class Session:
    token: str
    user_id: str
    created_at: float
    expires_at: float


class SessionStore:
    def __init__(self, ttl_s: float = 12 * 3600) -> None:
        self.ttl_s = ttl_s
        self._by_token: dict[str, Session] = {}

    def issue(self, user_id: str) -> Session:
        self._sweep()
        now = time.time()
        session = Session(secrets.token_urlsafe(24), user_id, now, now + self.ttl_s)
        self._by_token[session.token] = session
        return session

    def user_id(self, token: str | None) -> str | None:
        """The signed-in user for `token`, or None if unknown or expired."""
        if not token:
            return None
        session = self._by_token.get(token)
        if session is None:
            return None
        if session.expires_at <= time.time():
            self._by_token.pop(token, None)
            return None
        return session.user_id

    def revoke(self, token: str | None) -> None:
        if token:
            self._by_token.pop(token, None)

    def revoke_user(self, user_id: str) -> None:
        """Drop every session of a user (used when the account is deleted)."""
        for token in [t for t, s in self._by_token.items() if s.user_id == user_id]:
            self._by_token.pop(token, None)

    def _sweep(self) -> None:
        now = time.time()
        for token in [t for t, s in self._by_token.items() if s.expires_at <= now]:
            self._by_token.pop(token, None)
