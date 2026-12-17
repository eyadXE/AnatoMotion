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
                             "result": { "score": 4, "total": 5,
                                         "confused": ["q3"], "durationS": 212,
                                         "attention": {...},
                                         "completedAt": 1766... } } } }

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
                entry = {"enrolledAt": time.time(), "by": actor.id, "result": None}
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

    # ---- results ----------------------------------------------------------------

    def record_result(self, student: User, module: str, result: dict[str, Any]) -> dict[str, Any]:
        """Store a student's quiz result for a module they are actually in."""
        module = self._module_id(module)
        with self._lock:
            data = self._load()
            entry = data.get(module, {}).get(student.id)
            if entry is None:
                raise AccountError("forbidden", "That module is not yours.")
            total = max(0, int(result.get("total", 0)))
            entry["result"] = {
                "score": max(0, min(total, int(result.get("score", 0)))),
                "total": total,
                "answers": result.get("answers") or [],
                "confused": [str(q) for q in (result.get("confused") or [])],
                "durationS": float(result.get("durationS") or 0.0),
                "attention": result.get("attention") or None,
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
