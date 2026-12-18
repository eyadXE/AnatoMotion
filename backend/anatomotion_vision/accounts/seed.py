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
from .modules import ModuleStore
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

def seed_demo_data(users: UserStore, profiles: ProfileStore, modules: ModuleStore) -> bool:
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

    # Give the first two students the heart module, so the class view and the
    # student flow both have something in them the first time they are opened.
    for student in students[:2]:
        modules.add(teacher, "heart", student.id)
        modules.set_quiz(teacher, "heart", student.id, True)
    if students:
        modules.record_result(
            students[0],
            "heart",
            {
                "score": 4,
                "total": 5,
                "confused": ["q3"],
                "durationS": 212.0,
                "focus": {
                    "onScreenPct": 88.0,
                    "facePresentPct": 97.0,
                    "lookAways": 2,
                    "longestAwayS": 4.5,
                    "alerts": 1,
                    "calibrated": True,
                },
            },
        )

    log.info(
        "seeded demo accounts: teacher %s / %s, %d students / %s",
        DEMO_TEACHER["username"],
        DEMO_TEACHER["password"],
        len(students),
        DEMO_STUDENTS[0]["password"],
    )
    return True
