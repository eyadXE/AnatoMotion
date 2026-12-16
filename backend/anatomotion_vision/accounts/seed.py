"""Demo accounts, so the app can be tested and demonstrated immediately.

Run once, on first start, when ``users.json`` does not exist yet and
``accounts.seed_demo`` is true in the config. It creates one teacher, five
students (the five the Phase IV experiment needs) and one ready-made
assignment with a quiz - two of the students have already "submitted", so the
teacher's class view has something in it the first time you open it.

Everything here is fake data for testing. Passwords are deliberately simple and
printed in the README; this is a local, offline, single-machine tool.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from .assignments import AssignmentStore
from .errors import AccountError
from .profiles import ProfileStore
from .store import UserStore

log = logging.getLogger(__name__)

DEMO_TEACHER = {"username": "hani", "name": "Hani Mansour", "password": "teach123"}

DEMO_STUDENTS = [
    {"username": "nour", "name": "Nour Adel", "password": "study123"},
    {"username": "omar", "name": "Omar Fathy", "password": "study123"},
    {"username": "salma", "name": "Salma Hegazy", "password": "study123"},
    {"username": "karim", "name": "Karim Nabil", "password": "study123"},
    {"username": "laila", "name": "Laila Mostafa", "password": "study123"},
]

# One assignment on the heart valves: two parts to study, then a five-question
# quiz. Every question is answerable by pointing (no keyboard in the study stage).
DEMO_QUIZ: list[dict[str, Any]] = [
    {"id": "q1", "type": "point", "prompt": "Point at the mitral valve", "partId": "mitral_valve"},
    {"id": "q2", "type": "point", "prompt": "Point at the aortic valve", "partId": "aortic_valve"},
    {
        "id": "q3",
        "type": "choice",
        "prompt": "Which valve sits between the left atrium and the left ventricle?",
        "options": ["Mitral valve", "Aortic valve", "Tricuspid valve", "Pulmonary valve"],
        "answer": 0,
    },
    {
        "id": "q4",
        "type": "choice",
        "prompt": "How many cusps does the mitral valve have?",
        "options": ["One", "Two", "Three", "Four"],
        "answer": 1,
    },
    {
        "id": "q5",
        "type": "choice",
        "prompt": "Where is the mitral valve best heard?",
        "options": ["Right 2nd intercostal space", "Left 2nd intercostal space", "Apex", "Left sternal border"],
        "answer": 2,
    },
]


def seed_demo_data(users: UserStore, profiles: ProfileStore, assignments: AssignmentStore) -> bool:
    """Create the demo accounts. Returns True if anything was created."""
    if users.count() > 0:
        return False

    try:
        teacher = users.signup(
            DEMO_TEACHER["username"],
            DEMO_TEACHER["name"],
            DEMO_TEACHER["password"],
            role="teacher",
            teacher_code=users.teacher_code,
        )
    except AccountError as exc:
        log.warning("could not seed the demo teacher: %s", exc.message)
        return False

    students = []
    for spec in DEMO_STUDENTS:
        try:
            students.append(
                users.create_by_teacher(teacher, spec["username"], spec["name"], spec["password"], role="student")
            )
        except AccountError as exc:
            log.warning("could not seed student %s: %s", spec["username"], exc.message)

    # Give two students a head start so the class view is not empty.
    for student in students[:2]:
        profiles.put(
            student.id,
            {"progress": {"lastOrgan": "heart", "tutorialDone": True, "partsViewed": ["heart/mitral_valve"]}},
        )

    assignment = assignments.create(
        teacher,
        {
            "title": "Heart valves",
            "organ": "heart",
            "parts": ["mitral_valve", "aortic_valve"],
            "quiz": DEMO_QUIZ,
            "dueAt": time.time() + 24 * 3600,
            "assignedTo": [s.id for s in students],
        },
    )

    if len(students) >= 2:
        assignments.submit(
            students[0], assignment["id"], {"score": 4, "total": 5, "confused": ["q3"], "durationS": 212.0}
        )
        assignments.submit(
            students[1], assignment["id"], {"score": 5, "total": 5, "confused": [], "durationS": 178.0}
        )

    log.info(
        "seeded demo accounts: teacher %s / %s, %d students / %s",
        DEMO_TEACHER["username"],
        DEMO_TEACHER["password"],
        len(students),
        DEMO_STUDENTS[0]["password"],
    )
    return True
