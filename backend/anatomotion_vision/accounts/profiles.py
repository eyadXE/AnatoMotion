"""Per-user profile: the state that makes the app *theirs*.

One file per user, ``backend/data/profiles/<userId>.json``:

* ``settings``    - their S7 settings (dwell time, text size, technique, ...).
* ``calibration`` - their interaction box and, later, their gaze mapping.
  Calibration is genuinely per person: the box depends on how far their arm
  reaches, so sharing one box between users was always a bug.
* ``progress``    - last organ, tutorial done, which parts they have opened.
* ``notebook``    - tags a student attaches to parts ("review before exam").
* ``attention``   - their accumulated gaze heatmap (item 8), stored as a coarse
  grid rather than a recording of where they looked moment by moment.

This file is the "content" half of item 1: the data the app reads back and
adapts to, keyed by who signed in.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from .jsonfile import lock_for, read_json, write_json

DEFAULT_PROFILE: dict[str, Any] = {
    "settings": None,  # None = use the app defaults
    "calibration": {"box": None, "gaze": None, "done": False},
    "progress": {"lastOrgan": None, "tutorialDone": False, "partsViewed": [], "sessions": 0},
    "notebook": {},
    #: Phase IV item 8: the accumulated attention heatmap for this person.
    "attention": None,
}

# Only these top-level keys may be written through the API.
WRITABLE = frozenset(DEFAULT_PROFILE)


class ProfileStore:
    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    def _path(self, user_id: str) -> Path:
        safe = "".join(c for c in user_id if c.isalnum() or c in "_-")[:64] or "unknown"
        return self.directory / f"{safe}.json"

    def get(self, user_id: str) -> dict[str, Any]:
        """The user's profile, with any missing key filled from the defaults."""
        path = self._path(user_id)
        with lock_for(path):
            stored = read_json(path, {})
        profile = copy.deepcopy(DEFAULT_PROFILE)
        if isinstance(stored, dict):
            for key, value in stored.items():
                if key in profile and isinstance(profile[key], dict) and isinstance(value, dict):
                    profile[key] = {**profile[key], **value}
                elif key in profile:
                    profile[key] = value
        return profile

    def put(self, user_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        """Merge `patch` into the profile (one level deep) and return the result."""
        path = self._path(user_id)
        with lock_for(path):
            profile = self.get(user_id)
            for key, value in patch.items():
                if key not in WRITABLE:
                    continue
                if isinstance(profile.get(key), dict) and isinstance(value, dict):
                    profile[key] = {**profile[key], **value}
                else:
                    profile[key] = value
            write_json(path, profile)
            return profile

    def delete(self, user_id: str) -> None:
        path = self._path(user_id)
        with lock_for(path):
            path.unlink(missing_ok=True)

    def mark_part_viewed(self, user_id: str, organ: str, part: str) -> None:
        """Record that a part was opened (feeds assignment progress)."""
        key = f"{organ}/{part}"
        profile = self.get(user_id)
        viewed = list(profile["progress"].get("partsViewed", []))
        if key not in viewed:
            viewed.append(key)
            self.put(user_id, {"progress": {**profile["progress"], "partsViewed": viewed}})
