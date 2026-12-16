"""One error type for the whole accounts package, carrying an HTTP-ish code."""

from __future__ import annotations


class AccountError(Exception):
    """A request the accounts layer refuses.

    ``code`` is a short machine-readable reason the HTTP layer maps to a status:
    ``invalid`` -> 400, ``auth`` -> 401, ``forbidden`` -> 403,
    ``not_found`` -> 404, ``conflict`` -> 409, ``locked`` -> 423.
    """

    STATUS = {
        "invalid": 400,
        "auth": 401,
        "forbidden": 403,
        "not_found": 404,
        "conflict": 409,
        "locked": 423,
    }

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    @property
    def status(self) -> int:
        return self.STATUS.get(self.code, 400)
