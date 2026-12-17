"""Teacher-written quiz questions (Phase IV item 1).

Two sources of questions feed an assignment:

* a **ready-made bank** shipped with the content
  (`frontend/public/content/quizzes/<organ>.json`), so a teacher can set a quiz
  without writing anything;
* **questions a teacher adds**, kept here so they can be reused next term
  instead of retyped.

Stored in ``backend/data/questions.json``, keyed by id::

    { "q_8f12": { "id": "q_8f12", "organ": "heart", "type": "choice",
                  "prompt": "Which valve ...", "options": ["Mitral", ...],
                  "answer": 0, "partId": "mitral_valve", "topic": "Valves",
                  "authorId": "u_1a2b", "createdAt": 1766... } }

Questions are **copied into an assignment** when it is created, not referenced.
Editing or deleting a question later therefore cannot change a quiz a student
has already sat - which would make their score meaningless.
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


def validate_question(raw: Any, index: int | None = None) -> dict[str, Any]:
    """Check one question and return it normalised.

    Shared by the question bank and by assignment creation, so a question
    cannot enter the system one way that the other would reject.
    """
    where = f"Question {index}" if index else "The question"
    if not isinstance(raw, dict):
        raise AccountError("invalid", f"{where} is not an object.")
    qtype = raw.get("type", "choice")
    if qtype not in QUESTION_TYPES:
        raise AccountError("invalid", f"{where}: type must be 'point' or 'choice'.")
    prompt = str(raw.get("prompt", "")).strip()
    if not prompt:
        raise AccountError("invalid", f"{where} has no text.")
    if len(prompt) > 300:
        raise AccountError("invalid", f"{where} is too long (300 characters maximum).")

    item: dict[str, Any] = {"type": qtype, "prompt": prompt}
    if raw.get("topic"):
        item["topic"] = str(raw["topic"])[:60]

    if qtype == "point":
        part = str(raw.get("partId", "")).strip()
        if not part:
            raise AccountError("invalid", f"{where}: a 'point at it' question needs a structure.")
        item["partId"] = part
        return item

    options = raw.get("options")
    if not isinstance(options, list):
        raise AccountError("invalid", f"{where}: give the answer options.")
    cleaned = [str(o).strip() for o in options if str(o).strip()]
    if not 2 <= len(cleaned) <= 4:
        raise AccountError("invalid", f"{where}: give between 2 and 4 options.")
    if len(set(cleaned)) != len(cleaned):
        raise AccountError("invalid", f"{where}: two options are the same.")
    answer = raw.get("answer")
    if not isinstance(answer, int) or not 0 <= answer < len(cleaned):
        raise AccountError("invalid", f"{where}: mark which option is correct.")
    item["options"] = cleaned
    item["answer"] = answer
    if raw.get("partId"):
        item["partId"] = str(raw["partId"])
    return item


class QuestionBank:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = lock_for(self.path)

    def _load(self) -> dict[str, dict[str, Any]]:
        raw = read_json(self.path, {})
        return raw if isinstance(raw, dict) else {}

    def list_for(self, organ: str | None = None) -> list[dict[str, Any]]:
        """Every teacher-written question, newest first, optionally for one organ."""
        with self._lock:
            items = list(self._load().values())
        if organ:
            items = [q for q in items if q.get("organ") == organ]
        return sorted(items, key=lambda q: q.get("createdAt", 0), reverse=True)

    def create(self, actor: User, data: dict[str, Any]) -> dict[str, Any]:
        if not actor.is_teacher:
            raise AccountError("forbidden", "Only a teacher can write quiz questions.")
        organ = str(data.get("organ", "")).strip()
        if not organ:
            raise AccountError("invalid", "Choose which organ the question is about.")
        item = validate_question(data)
        item.update(
            {
                "id": f"q_{secrets.token_hex(3)}",
                "organ": organ,
                "authorId": actor.id,
                "createdAt": time.time(),
            }
        )
        with self._lock:
            all_items = self._load()
            all_items[item["id"]] = item
            write_json(self.path, all_items)
        return item

    def delete(self, actor: User, question_id: str) -> dict[str, Any]:
        with self._lock:
            all_items = self._load()
            item = all_items.get(question_id)
            if item is None:
                raise AccountError("not_found", "No such question.")
            if not actor.is_teacher or item.get("authorId") != actor.id:
                raise AccountError("forbidden", "Only the teacher who wrote it can remove it.")
            all_items.pop(question_id)
            write_json(self.path, all_items)
        return item
