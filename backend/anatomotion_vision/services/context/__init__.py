"""Context-awareness service (Phase IV item 2).

Senses the situation a study session is happening in and publishes it; the
browser decides what to do about it. See `docs/requirements/02-context.md`.
"""

from .service import Awareness, ContextService, Debounced

__all__ = ["Awareness", "ContextService", "Debounced"]
