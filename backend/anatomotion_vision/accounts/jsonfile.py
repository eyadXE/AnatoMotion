"""Crash-safe JSON files.

Every store in this package keeps its state in one JSON file. Two rules make
that safe enough to trust with user accounts:

1. **Atomic writes.** We write a sibling ``*.tmp`` file, ``fsync`` it, then
   ``os.replace`` it over the real name. ``os.replace`` is atomic on POSIX, so a
   crash (or a pulled power cable) mid-write leaves the *old* file intact rather
   than a half-written one.
2. **One lock per path.** A process-wide registry hands out the same
   ``threading.RLock`` for the same file, so the aiohttp handler thread and the
   vision threads can never interleave a read-modify-write.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Any

_locks: dict[Path, threading.RLock] = {}
_locks_guard = threading.Lock()


def lock_for(path: Path) -> threading.RLock:
    """The one lock that guards `path`, created on first use."""
    key = path.resolve()
    with _locks_guard:
        lock = _locks.get(key)
        if lock is None:
            lock = _locks[key] = threading.RLock()
        return lock


def read_json(path: Path, fallback: Any) -> Any:
    """Parse `path`, or return `fallback` if it is missing or corrupt."""
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return fallback


def write_json(path: Path, data: Any) -> None:
    """Replace `path` with `data`, atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
