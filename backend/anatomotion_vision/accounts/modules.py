"""Modules: what a teacher gives a student (Phase IV item 1).

A **module** is one organ bundled with everything that goes with it - the 3D
model, the written material, and the question bank that ends it. "Brain
lecture" means the brain model, the brain parts, and the brain questions.

This replaced the earlier assignment builder, which asked a teacher to tick
structures and compose a quiz by hand. That needed a keyboard, and there is no
longer a keyboard anywhere in the app: a teacher now dwells on a student's card
to put them in a module or take them out, and that is the whole operation.

Stored in ``backend/data/modules.json``::

    { "heart": { "u_7c3d": { "enrolledAt": 1766..., "by": "u_1a2b",
                             "quizAssigned": true,
                             "result": { "score": 4, "total": 5,
                                         "confused": ["q3"], "durationS": 212,
                                         "attention": {...}, "focus": {...},
                                         "completedAt": 1766... } } } }

A module and its quiz are two separate grants. Being in a module means the
model and the material; the quiz only appears once the teacher ticks it, which
is the second of the teacher's operations.

Module ids are opaque strings - the organ ids the content layer already uses.
The backend deliberately does not keep its own list of organs: the content is
the frontend's business, and a second copy would be a second thing to keep in
step.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from .errors import AccountError
from .jsonfile import lock_for, read_json, write_json
from .store import User


def _focus(raw: Any) -> dict[str, Any] | None:
    """Clamp the attention figures a client sends.

    A browser can send anything, so a percentage is forced into 0..100 and the
    counts into non-negative integers. A teacher reading "112 % focused" would
    rightly stop believing the whole page.
    """
    if not isinstance(raw, dict):
        return None

    def pct(key: str) -> float:
        try:
            return round(min(100.0, max(0.0, float(raw.get(key, 0.0)))), 1)
        except (TypeError, ValueError):
            return 0.0

    def count(key: str) -> int:
        try:
            return max(0, int(raw.get(key, 0)))
        except (TypeError, ValueError):
            return 0

    def seconds(key: str) -> float:
        try:
            return round(max(0.0, float(raw.get(key) or 0.0)), 1)
        except (TypeError, ValueError):
            return 0.0

    return {
        "onScreenPct": pct("onScreenPct"),
        "facePresentPct": pct("facePresentPct"),
        "lookAways": count("lookAways"),
        "longestAwayS": seconds("longestAwayS"),
        "alerts": count("alerts"),
        "calibrated": bool(raw.get("calibrated")),
        # The invigilation closed the paper: the student was warned once and
        # looked away again. Recorded because a short score with this flag
        # means something different from a short score without it.
        "endedEarly": bool(raw.get("endedEarly")),
    }


class ModuleStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = lock_for(self.path)

    def _load(self) -> dict[str, dict[str, dict[str, Any]]]:
        raw = read_json(self.path, {})
        return raw if isinstance(raw, dict) else {}

    def _save(self, data: dict[str, dict[str, dict[str, Any]]]) -> None:
        write_json(self.path, data)

    @staticmethod
    def _module_id(raw: Any) -> str:
        module = str(raw or "").strip()
        if not module or len(module) > 64 or not module.replace("_", "").replace("-", "").isalnum():
            raise AccountError("invalid", "That is not a module.")
        return module

    # ---- reads -----------------------------------------------------------

    def enrolled(self, module: str) -> dict[str, dict[str, Any]]:
        """Who is in one module, by user id."""
        with self._lock:
            return dict(self._load().get(self._module_id(module), {}))

    def for_student(self, student_id: str) -> dict[str, dict[str, Any]]:
        """The modules one student has, keyed by module id."""
        with self._lock:
            data = self._load()
        return {module: entry[student_id] for module, entry in data.items() if student_id in entry}

    def overview(self) -> dict[str, dict[str, dict[str, Any]]]:
        """Everything, for the teacher's class view."""
        with self._lock:
            return self._load()

    def is_enrolled(self, module: str, student_id: str) -> bool:
        return student_id in self.enrolled(module)

    # ---- the teacher's two operations ---------------------------------------

    def add(self, actor: User, module: str, student_id: str) -> dict[str, Any]:
        """Put a student in a module. Idempotent, so a double dwell is harmless."""
        if not actor.is_teacher:
            raise AccountError("forbidden", "Only a teacher can give out modules.")
        module = self._module_id(module)
        with self._lock:
            data = self._load()
            students = data.setdefault(module, {})
            entry = students.get(student_id)
            if entry is None:
                entry = {
                    "enrolledAt": time.time(),
                    "by": actor.id,
                    "quizAssigned": False,
                    "result": None,
                }
                students[student_id] = entry
                self._save(data)
            return entry

    def remove(self, actor: User, module: str, student_id: str) -> None:
        """Take a student out of a module.

        Their result goes with them. Keeping a score for a module somebody is
        no longer in would be a number nobody can explain.
        """
        if not actor.is_teacher:
            raise AccountError("forbidden", "Only a teacher can take modules away.")
        module = self._module_id(module)
        with self._lock:
            data = self._load()
            if data.get(module, {}).pop(student_id, None) is not None:
                if not data[module]:
                    data.pop(module)
                self._save(data)

    def set_quiz(self, actor: User, module: str, student_id: str, assigned: bool) -> dict[str, Any]:
        """Tick or untick this module's quiz for one student.

        Separate from being in the module: a teacher hands out the material
        first and sets the quiz when the class is ready for it. Unticking a
        quiz that has already been sat keeps the result - the score is a record
        of something that happened, and deleting it would hide it from the
        student as well as the teacher.
        """
        if not actor.is_teacher:
            raise AccountError("forbidden", "Only a teacher can set a quiz.")
        module = self._module_id(module)
        with self._lock:
            data = self._load()
            entry = data.get(module, {}).get(student_id)
            if entry is None:
                raise AccountError("invalid", "That student is not in this module.")
            entry["quizAssigned"] = bool(assigned)
            self._save(data)
            return entry

    def quiz_assigned(self, module: str, student_id: str) -> bool:
        entry = self.enrolled(module).get(student_id)
        return bool(entry and entry.get("quizAssigned"))

    # ---- results ----------------------------------------------------------------

    def record_result(self, student: User, module: str, result: dict[str, Any]) -> dict[str, Any]:
        """Store a student's quiz result for a module they are actually in."""
        module = self._module_id(module)
        with self._lock:
            data = self._load()
            entry = data.get(module, {}).get(student.id)
            if entry is None:
                raise AccountError("forbidden", "That module is not yours.")
            if not entry.get("quizAssigned"):
                raise AccountError("forbidden", "Your teacher has not set this quiz.")
            total = max(0, int(result.get("total", 0)))
            entry["result"] = {
                "score": max(0, min(total, int(result.get("score", 0)))),
                "total": total,
                "answers": result.get("answers") or [],
                "confused": [str(q) for q in (result.get("confused") or [])],
                "durationS": float(result.get("durationS") or 0.0),
                "attention": result.get("attention") or None,
                # Item 8: how much of the quiz was spent looking at it. Stored
                # as figures, never as a recording of where the eyes went.
                "focus": _focus(result.get("focus")),
                "completedAt": time.time(),
            }
            self._save(data)
            return entry["result"]

    def drop_student(self, student_id: str) -> None:
        """Remove a deleted account from every module."""
        with self._lock:
            data = self._load()
            changed = False
            for module in list(data):
                if data[module].pop(student_id, None) is not None:
                    changed = True
                    if not data[module]:
                        data.pop(module)
            if changed:
                self._save(data)
