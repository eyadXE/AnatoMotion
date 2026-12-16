"""Assignments and quizzes: the content a teacher creates and a student reads.

One file, ``backend/data/assignments.json``, keyed by assignment id::

    { "a_9f21": {
        "id": "a_9f21", "teacherId": "u_1a2b",
        "title": "Heart valves", "organ": "heart",
        "parts": ["mitral_valve", "aortic_valve"],
        "quiz": [ {"id":"q1","type":"point","prompt":"Point at the mitral valve",
                   "partId":"mitral_valve"},
                  {"id":"q2","type":"choice","prompt":"Which valve ...",
                   "options":["Mitral","Aortic","Tricuspid","Pulmonary"],"answer":0} ],
        "dueAt": 1766620800, "createdAt": 1766534400,
        "assignedTo": ["u_7c3d", ...],
        "submissions": { "u_7c3d": {"score":4,"total":5,"answers":[...],
                                    "confused":["q3"],"completedAt":...} } } }

The two question types are the only ones answerable **by pointing**, which is
what keeps the study stage free of a keyboard:

``point``
    "Point at the mitral valve" - the student points at the 3D model and
    selects. Correct when the selected mesh belongs to ``partId``.
``choice``
    Four large buttons; ``answer`` is the index of the right one.

Questions are generated in the browser (which already loads the organ content)
and stored here as-is: the backend keeps one copy of the content layer, not two.
"""

from __future__ import annotations

import secrets
import time
from pathlib import Path
from typing import Any

from .errors import AccountError
from .jsonfile import lock_for, read_json, write_json
from .store import User

QUESTION_TYPES = ("point", "choice")


def _validate_quiz(raw: Any) -> list[dict[str, Any]]:
    """Accept only well-formed questions; reject the rest loudly."""
    if raw in (None, []):
        return []
    if not isinstance(raw, list):
        raise AccountError("invalid", "Quiz must be a list of questions.")
    out: list[dict[str, Any]] = []
    for i, q in enumerate(raw, start=1):
        if not isinstance(q, dict):
            raise AccountError("invalid", f"Question {i} is not an object.")
        qtype = q.get("type")
        if qtype not in QUESTION_TYPES:
            raise AccountError("invalid", f"Question {i}: type must be 'point' or 'choice'.")
        prompt = str(q.get("prompt", "")).strip()
        if not prompt:
            raise AccountError("invalid", f"Question {i} has no prompt.")
        item: dict[str, Any] = {"id": str(q.get("id") or f"q{i}"), "type": qtype, "prompt": prompt}
        if qtype == "point":
            part = str(q.get("partId", "")).strip()
            if not part:
                raise AccountError("invalid", f"Question {i}: a 'point' question needs a partId.")
            item["partId"] = part
        else:
            options = q.get("options")
            if not isinstance(options, list) or not 2 <= len(options) <= 4:
                raise AccountError("invalid", f"Question {i}: give 2-4 options.")
            answer = q.get("answer")
            if not isinstance(answer, int) or not 0 <= answer < len(options):
                raise AccountError("invalid", f"Question {i}: 'answer' must index one of the options.")
            item["options"] = [str(o) for o in options]
            item["answer"] = answer
        out.append(item)
    return out


class AssignmentStore:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = lock_for(self.path)

    def _load(self) -> dict[str, dict[str, Any]]:
        raw = read_json(self.path, {})
        return raw if isinstance(raw, dict) else {}

    def _save(self, data: dict[str, dict[str, Any]]) -> None:
        write_json(self.path, data)

    # ---- reads ----------------------------------------------------------

    def get(self, assignment_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._load().get(assignment_id)

    def require(self, assignment_id: str) -> dict[str, Any]:
        item = self.get(assignment_id)
        if item is None:
            raise AccountError("not_found", "No such assignment.")
        return item

    def for_teacher(self, teacher_id: str) -> list[dict[str, Any]]:
        with self._lock:
            items = [a for a in self._load().values() if a.get("teacherId") == teacher_id]
        return sorted(items, key=lambda a: a.get("createdAt", 0), reverse=True)

    def for_student(self, student_id: str) -> list[dict[str, Any]]:
        """Assignments given to this student, soonest due first.

        Each one is trimmed: a student may not see the other students on the
        list, nor anybody else's submission.
        """
        with self._lock:
            items = [a for a in self._load().values() if student_id in a.get("assignedTo", [])]
        out = []
        for a in items:
            mine = (a.get("submissions") or {}).get(student_id)
            out.append(
                {
                    "id": a["id"],
                    "title": a.get("title"),
                    "organ": a.get("organ"),
                    "parts": a.get("parts", []),
                    "quiz": a.get("quiz", []),
                    "dueAt": a.get("dueAt"),
                    "createdAt": a.get("createdAt"),
                    "teacherId": a.get("teacherId"),
                    "submission": mine,
                }
            )
        return sorted(out, key=lambda a: (a.get("dueAt") is None, a.get("dueAt") or 0))

    # ---- create / update / delete -----------------------------------------

    def create(self, actor: User, data: dict[str, Any]) -> dict[str, Any]:
        if not actor.is_teacher:
            raise AccountError("forbidden", "Only a teacher can create an assignment.")
        title = str(data.get("title", "")).strip()
        organ = str(data.get("organ", "")).strip()
        if not title:
            raise AccountError("invalid", "The assignment needs a title.")
        if not organ:
            raise AccountError("invalid", "Choose an organ for the assignment.")
        parts = [str(p) for p in (data.get("parts") or []) if str(p).strip()]
        assigned = [str(u) for u in (data.get("assignedTo") or []) if str(u).strip()]
        quiz = _validate_quiz(data.get("quiz"))
        due = data.get("dueAt")
        item = {
            "id": f"a_{secrets.token_hex(3)}",
            "teacherId": actor.id,
            "title": title,
            "organ": organ,
            "parts": parts,
            "quiz": quiz,
            "dueAt": float(due) if due else None,
            "createdAt": time.time(),
            "assignedTo": assigned,
            "submissions": {},
        }
        with self._lock:
            data_all = self._load()
            data_all[item["id"]] = item
            self._save(data_all)
        return item

    def update(self, actor: User, assignment_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data_all = self._load()
            item = data_all.get(assignment_id)
            if item is None:
                raise AccountError("not_found", "No such assignment.")
            if not actor.is_teacher or item.get("teacherId") != actor.id:
                raise AccountError("forbidden", "Only the teacher who created it can change it.")
            if "title" in patch:
                title = str(patch["title"]).strip()
                if not title:
                    raise AccountError("invalid", "The assignment needs a title.")
                item["title"] = title
            if "organ" in patch:
                item["organ"] = str(patch["organ"]).strip()
            if "parts" in patch:
                item["parts"] = [str(p) for p in (patch["parts"] or [])]
            if "assignedTo" in patch:
                item["assignedTo"] = [str(u) for u in (patch["assignedTo"] or [])]
            if "quiz" in patch:
                item["quiz"] = _validate_quiz(patch["quiz"])
            if "dueAt" in patch:
                item["dueAt"] = float(patch["dueAt"]) if patch["dueAt"] else None
            self._save(data_all)
            return item

    def delete(self, actor: User, assignment_id: str) -> dict[str, Any]:
        with self._lock:
            data_all = self._load()
            item = data_all.get(assignment_id)
            if item is None:
                raise AccountError("not_found", "No such assignment.")
            if not actor.is_teacher or item.get("teacherId") != actor.id:
                raise AccountError("forbidden", "Only the teacher who created it can remove it.")
            data_all.pop(assignment_id)
            self._save(data_all)
            return item

    # ---- submissions ---------------------------------------------------------

    def submit(self, student: User, assignment_id: str, result: dict[str, Any]) -> dict[str, Any]:
        """Record a student's quiz result. Students submit only for themselves."""
        with self._lock:
            data_all = self._load()
            item = data_all.get(assignment_id)
            if item is None:
                raise AccountError("not_found", "No such assignment.")
            if student.id not in item.get("assignedTo", []):
                raise AccountError("forbidden", "This assignment is not yours.")
            submission = {
                "score": int(result.get("score", 0)),
                "total": int(result.get("total", 0)),
                "answers": result.get("answers") or [],
                "confused": [str(q) for q in (result.get("confused") or [])],
                "durationS": float(result.get("durationS") or 0.0),
                "attention": result.get("attention") or None,
                "completedAt": time.time(),
            }
            item.setdefault("submissions", {})[student.id] = submission
            self._save(data_all)
            return submission

    def drop_student(self, student_id: str) -> None:
        """Remove a deleted student from every assignment."""
        with self._lock:
            data_all = self._load()
            changed = False
            for item in data_all.values():
                if student_id in item.get("assignedTo", []):
                    item["assignedTo"] = [u for u in item["assignedTo"] if u != student_id]
                    changed = True
                if student_id in (item.get("submissions") or {}):
                    item["submissions"].pop(student_id, None)
                    changed = True
            if changed:
                self._save(data_all)
