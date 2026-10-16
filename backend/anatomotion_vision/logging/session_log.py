"""Interaction log sink (SPEC §10): appends frontend events to logs/session-<id>.jsonl."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)
_SAFE = re.compile(r"[^A-Za-z0-9_.-]")


class SessionLog:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def append(self, session_id: str, events: list[dict[str, Any]]) -> int:
        name = _SAFE.sub("_", session_id)[:80] or "unknown"
        path = self.directory / f"session-{name}.jsonl"
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with path.open("a") as fh:
                for e in events:
                    if isinstance(e, dict):
                        fh.write(json.dumps(e, separators=(",", ":")) + "\n")
        except OSError as exc:
            log.warning("could not write session log: %s", exc)
            return 0
        return len(events)
