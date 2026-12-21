"""Accounts layer: hashing, validation, role rules, lockout, profiles, modules."""

import json
import time

import pytest

from anatomotion_vision.accounts import AccountError, ProfileStore, SessionStore, UserStore
from anatomotion_vision.accounts.modules import ModuleStore
from anatomotion_vision.accounts.seed import seed_demo_data
from anatomotion_vision.accounts.store import hash_password, verify_password


@pytest.fixture
def users(tmp_path):
    return UserStore(tmp_path / "users.json", teacher_code="TEACH-2026", max_attempts=3, lock_s=30.0)


@pytest.fixture
def teacher(users):
    return users.signup("hani", "Hani Mansour", "teach123", role="teacher", teacher_code="TEACH-2026")


@pytest.fixture
def student(users, teacher):
    return users.create_by_teacher(teacher, "nour", "Nour Adel", "study123")


# ---- passwords ---------------------------------------------------------------


def test_password_round_trip():
    digest, salt = hash_password("study123")
    assert verify_password("study123", digest, salt)
    assert not verify_password("study124", digest, salt)


def test_each_user_gets_a_different_salt(users, teacher, student):
    assert teacher.passwordSalt != student.passwordSalt


def test_password_is_never_stored_in_the_file(users, teacher, student):
    raw = (users.path).read_text()
    assert "teach123" not in raw
    assert "study123" not in raw


def test_public_shape_hides_the_secrets(users, student):
    public = users.public(student)
    assert set(public) == {
        "id", "username", "name", "role", "avatarColor", "avatarPhoto",
        "createdAt", "lastSeenAt", "createdBy", "faceEnrolled", "locked",
    }


# ---- sign-up rules -------------------------------------------------------------


def test_teacher_role_needs_the_access_code(users):
    with pytest.raises(AccountError) as exc:
        users.signup("faker", "Fake Teacher", "pass1234", role="teacher", teacher_code="wrong")
    assert exc.value.code == "forbidden"


def test_signup_without_a_role_is_a_student(users):
    user = users.signup("basma", "Basma Ali", "pass1234")
    assert user.role == "student"


def test_usernames_are_unique_and_case_folded(users, student):
    with pytest.raises(AccountError) as exc:
        users.signup("NOUR", "Another Nour", "pass1234")
    assert exc.value.code == "conflict"


@pytest.mark.parametrize(
    "username,name,password",
    [
        ("ab", "Short Username", "pass1234"),      # username too short
        ("has space", "Bad Username", "pass1234"),  # space not allowed
        ("okname", "X", "pass1234"),                # name too short
        ("okname", "Fine Name", "no"),              # password too short
    ],
)
def test_invalid_input_is_refused(users, username, name, password):
    with pytest.raises(AccountError) as exc:
        users.signup(username, name, password)
    assert exc.value.code == "invalid"


# ---- authentication -------------------------------------------------------------


def test_login_succeeds_and_stamps_last_seen(users, student):
    user = users.authenticate("nour", "study123")
    assert user.id == student.id
    assert user.lastSeenAt is not None


def test_unknown_user_and_wrong_password_look_identical(users, student):
    with pytest.raises(AccountError) as unknown:
        users.authenticate("ghost", "whatever")
    with pytest.raises(AccountError) as wrong:
        users.authenticate("nour", "whatever")
    assert unknown.value.message == wrong.value.message
    assert unknown.value.code == wrong.value.code == "auth"


def test_account_locks_after_too_many_attempts(users, student):
    for _ in range(2):
        with pytest.raises(AccountError):
            users.authenticate("nour", "nope")
    with pytest.raises(AccountError) as exc:
        users.authenticate("nour", "nope")
    assert exc.value.code == "locked"
    # Even the right password is refused while locked.
    with pytest.raises(AccountError) as exc:
        users.authenticate("nour", "study123")
    assert exc.value.code == "locked"


def test_a_good_login_clears_the_failure_count(users, student):
    with pytest.raises(AccountError):
        users.authenticate("nour", "nope")
    users.authenticate("nour", "study123")
    assert users.require(student.id).failedAttempts == 0


# ---- role rules ---------------------------------------------------------------------


def test_teacher_can_only_create_students(users, teacher):
    with pytest.raises(AccountError) as exc:
        users.create_by_teacher(teacher, "second", "Second Teacher", "pass1234", role="teacher")
    assert exc.value.code == "forbidden"


def test_student_cannot_create_accounts(users, student):
    with pytest.raises(AccountError) as exc:
        users.create_by_teacher(student, "x1", "Someone Else", "pass1234")
    assert exc.value.code == "forbidden"


def test_teacher_may_edit_and_remove_a_student(users, teacher, student):
    users.update(teacher, student.id, {"name": "Nour Adel Hassan"})
    assert users.require(student.id).name == "Nour Adel Hassan"
    users.delete(teacher, student.id)
    assert users.get(student.id) is None


def test_teacher_cannot_touch_another_teacher(users, teacher):
    other = users.signup("sara", "Sara Kamel", "teach123", role="teacher", teacher_code="TEACH-2026")
    with pytest.raises(AccountError) as exc:
        users.delete(teacher, other.id)
    assert exc.value.code == "forbidden"
    with pytest.raises(AccountError):
        users.update(teacher, other.id, {"name": "Renamed"})


def test_student_cannot_edit_another_student(users, teacher, student):
    other = users.create_by_teacher(teacher, "omar", "Omar Fathy", "study123")
    with pytest.raises(AccountError) as exc:
        users.update(student, other.id, {"name": "Hacked"})
    assert exc.value.code == "forbidden"


def test_a_student_can_change_their_own_name_and_password(users, student):
    users.update(student, student.id, {"name": "Nour A.", "password": "newpass"})
    assert users.authenticate("nour", "newpass").name == "Nour A."


def test_nobody_promotes_themselves(users, student, teacher):
    with pytest.raises(AccountError) as exc:
        users.update(student, student.id, {"role": "teacher"})
    assert exc.value.code == "forbidden"
    with pytest.raises(AccountError):
        users.update(teacher, teacher.id, {"role": "student"})


def test_teacher_may_promote_a_student(users, teacher, student):
    users.update(teacher, student.id, {"role": "teacher"})
    assert users.require(student.id).role == "teacher"


def test_anyone_may_delete_their_own_account(users, student):
    users.delete(student, student.id)
    assert users.get(student.id) is None


# ---- storage ---------------------------------------------------------------------------


def test_file_is_valid_json_and_survives_a_reload(users, teacher, student, tmp_path):
    rows = json.loads((users.path).read_text())
    assert {r["username"] for r in rows} == {"hani", "nour"}
    reopened = UserStore(users.path)
    assert reopened.by_username("nour").name == "Nour Adel"


def test_a_corrupt_file_does_not_crash_the_store(tmp_path):
    path = tmp_path / "users.json"
    path.write_text("{ this is not json")
    store = UserStore(path)
    assert store.list_users() == []


def test_unknown_fields_in_the_file_are_preserved(users, student):
    rows = json.loads(users.path.read_text())
    rows[-1]["experimentGroup"] = "B"
    users.path.write_text(json.dumps(rows))
    users.update(student, student.id, {"name": "Nour Adel"})
    rows = json.loads(users.path.read_text())
    assert rows[-1]["experimentGroup"] == "B"


# ---- sessions ------------------------------------------------------------------------------


def test_tokens_resolve_and_revoke():
    sessions = SessionStore(ttl_s=60)
    token = sessions.issue("u_1").token
    assert sessions.user_id(token) == "u_1"
    sessions.revoke(token)
    assert sessions.user_id(token) is None
    assert sessions.user_id(None) is None
    assert sessions.user_id("made-up") is None


def test_expired_tokens_stop_working():
    sessions = SessionStore(ttl_s=-1)
    assert sessions.user_id(sessions.issue("u_1").token) is None


# ---- profiles ---------------------------------------------------------------------------------


def test_profile_defaults_then_merge(tmp_path):
    profiles = ProfileStore(tmp_path / "profiles")
    blank = profiles.get("u_1")
    assert blank["progress"]["lastOrgan"] is None
    profiles.put("u_1", {"progress": {"lastOrgan": "heart"}})
    merged = profiles.get("u_1")
    assert merged["progress"]["lastOrgan"] == "heart"
    assert merged["progress"]["tutorialDone"] is False  # untouched keys survive


def test_profile_ignores_unknown_top_level_keys(tmp_path):
    profiles = ProfileStore(tmp_path / "profiles")
    profiles.put("u_1", {"evil": 1})
    assert "evil" not in profiles.get("u_1")


def test_profiles_are_per_user(tmp_path):
    profiles = ProfileStore(tmp_path / "profiles")
    profiles.put("u_1", {"calibration": {"box": [0.1, 0.1, 0.9, 0.9]}})
    assert profiles.get("u_2")["calibration"]["box"] is None

# ---- modules (Phase IV item 1) -------------------------------------------------------------------


@pytest.fixture
def modules(tmp_path):
    from anatomotion_vision.accounts.modules import ModuleStore

    return ModuleStore(tmp_path / "modules.json")


def test_a_teacher_gives_a_module_and_the_student_sees_it(modules, teacher, student):
    entry = modules.add(teacher, "heart", student.id)
    assert entry["by"] == teacher.id and entry["result"] is None
    assert list(modules.for_student(student.id)) == ["heart"]
    assert student.id in modules.enrolled("heart")


def test_giving_the_same_module_twice_changes_nothing(modules, teacher, student):
    # A dwell fires twice easily; it must not reset the enrolment.
    first = modules.add(teacher, "heart", student.id)
    second = modules.add(teacher, "heart", student.id)
    assert first["enrolledAt"] == second["enrolledAt"]
    assert len(modules.enrolled("heart")) == 1


def test_taking_a_module_away_takes_the_result_with_it(modules, teacher, student):
    modules.add(teacher, "brain", student.id)
    modules.set_quiz(teacher, "brain", student.id, True)
    modules.record_result(student, "brain", {"score": 3, "total": 4})
    modules.remove(teacher, "brain", student.id)
    assert modules.for_student(student.id) == {}
    assert modules.enrolled("brain") == {}


def test_removing_somebody_who_was_never_in_it_is_harmless(modules, teacher, student):
    modules.remove(teacher, "liver", student.id)
    assert modules.enrolled("liver") == {}


def test_only_a_teacher_gives_modules_out(modules, student):
    with pytest.raises(AccountError) as exc:
        modules.add(student, "heart", student.id)
    assert exc.value.code == "forbidden"
    with pytest.raises(AccountError):
        modules.remove(student, "heart", student.id)


def test_a_result_needs_the_module_to_be_yours(modules, teacher, student):
    with pytest.raises(AccountError) as exc:
        modules.record_result(student, "heart", {"score": 1, "total": 1})
    assert exc.value.code == "forbidden"


def test_a_result_is_clamped_to_the_questions_asked(modules, teacher, student):
    modules.add(teacher, "kidney", student.id)
    modules.set_quiz(teacher, "kidney", student.id, True)
    stored = modules.record_result(student, "kidney", {"score": 99, "total": 5})
    assert stored["score"] == 5
    negative = modules.record_result(student, "kidney", {"score": -3, "total": 5})
    assert negative["score"] == 0


def test_a_result_keeps_what_the_teacher_needs(modules, teacher, student):
    modules.add(teacher, "heart", student.id)
    modules.set_quiz(teacher, "heart", student.id, True)
    stored = modules.record_result(
        student,
        "heart",
        {"score": 4, "total": 5, "confused": ["q3"], "durationS": 212.0, "attention": {"samples": 10}},
    )
    assert stored["confused"] == ["q3"]
    assert stored["durationS"] == 212.0
    assert stored["attention"] == {"samples": 10}
    assert stored["completedAt"] > 0


def test_the_overview_shows_every_module_and_who_is_in_it(modules, users, teacher, student):
    other = users.create_by_teacher(teacher, "omar", "Omar Fathy", "study123")
    modules.add(teacher, "heart", student.id)
    modules.add(teacher, "heart", other.id)
    modules.add(teacher, "brain", other.id)
    overview = modules.overview()
    assert set(overview) == {"heart", "brain"}
    assert set(overview["heart"]) == {student.id, other.id}


def test_a_deleted_student_leaves_every_module(modules, teacher, student):
    modules.add(teacher, "heart", student.id)
    modules.add(teacher, "brain", student.id)
    modules.drop_student(student.id)
    assert modules.overview() == {}


@pytest.mark.parametrize("bad", ["", "   ", "../etc/passwd", "a" * 80, "heart/../brain"])
def test_a_module_id_that_is_not_a_module_is_refused(modules, teacher, student, bad):
    with pytest.raises(AccountError) as exc:
        modules.add(teacher, bad, student.id)
    assert exc.value.code == "invalid"


# ---- demo seed -----------------------------------------------------------------------------------


def test_seed_creates_one_teacher_five_students_and_a_module(tmp_path):
    from anatomotion_vision.accounts.modules import ModuleStore

    users = UserStore(tmp_path / "users.json", teacher_code="TEACH-2026")
    profiles = ProfileStore(tmp_path / "profiles")
    modules = ModuleStore(tmp_path / "modules.json")
    assert seed_demo_data(users, profiles, modules) is True

    roster = users.list_users()
    assert len([u for u in roster if u.role == "teacher"]) == 1
    assert len([u for u in roster if u.role == "student"]) == 5
    assert users.authenticate("hani", "teach123").is_teacher
    assert users.authenticate("nour", "study123").role == "student"

    overview = modules.overview()
    assert list(overview) == ["heart"]
    assert len(overview["heart"]) == 2  # two students already have it
    assert any(entry["result"] for entry in overview["heart"].values())


def test_seed_runs_only_once(tmp_path):
    args = (
        UserStore(tmp_path / "users.json", teacher_code="TEACH-2026"),
        ProfileStore(tmp_path / "profiles"),
        ModuleStore(tmp_path / "modules.json"),
    )
    assert seed_demo_data(*args) is True
    assert seed_demo_data(*args) is False
    assert args[0].count() == 6


# ---- face enrolment (Phase IV item 6) ---------------------------------------------


def test_a_face_template_is_stored_and_never_published(users, student):
    template = [0.1] * 128
    users.update(student, student.id, {"faceTemplate": template})
    stored = users.require(student.id)
    assert stored.faceTemplate == template
    assert stored.faceEnrolledAt is not None
    public = users.public(stored)
    assert "faceTemplate" not in public
    assert public["faceEnrolled"] is True


def test_face_templates_lists_only_enrolled_users(users, teacher, student):
    users.update(student, student.id, {"faceTemplate": [0.2] * 128})
    templates = users.face_templates()
    assert list(templates) == [student.id]


def test_removing_a_face_clears_the_enrolment_date(users, student):
    users.update(student, student.id, {"faceTemplate": [0.3] * 128})
    users.update(student, student.id, {"faceTemplate": None})
    stored = users.require(student.id)
    assert stored.faceTemplate is None and stored.faceEnrolledAt is None
    assert users.public(stored)["faceEnrolled"] is False


def test_a_nonsense_face_reading_is_refused(users, student):
    with pytest.raises(AccountError) as exc:
        users.update(student, student.id, {"faceTemplate": [1.0, 2.0]})
    assert exc.value.code == "invalid"


def test_a_teacher_may_remove_a_students_face_but_a_student_may_not_touch_another(users, teacher, student):
    users.update(student, student.id, {"faceTemplate": [0.4] * 128})
    users.update(teacher, student.id, {"faceTemplate": None})
    assert users.require(student.id).faceTemplate is None
    other = users.create_by_teacher(teacher, "omar", "Omar Fathy", "study123")
    with pytest.raises(AccountError):
        users.update(student, other.id, {"faceTemplate": [0.5] * 128})


# ---- the teacher's question bank (Phase IV item 1) ---------------------------------


@pytest.fixture
def bank(tmp_path):
    from anatomotion_vision.accounts.questions import QuestionBank

    return QuestionBank(tmp_path / "questions.json")


def mcq(**patch):
    base = {
        "organ": "heart",
        "type": "choice",
        "prompt": "Which valve sits between the left atrium and the left ventricle?",
        "options": ["Mitral valve", "Aortic valve", "Tricuspid valve", "Pulmonary valve"],
        "answer": 0,
    }
    return {**base, **patch}


def test_a_teacher_writes_a_question_and_reads_it_back(bank, teacher):
    created = bank.create(teacher, mcq(topic="Valves"))
    assert created["id"].startswith("q_")
    assert created["authorId"] == teacher.id
    listed = bank.list_for("heart")
    assert [q["id"] for q in listed] == [created["id"]]
    assert bank.list_for("brain") == []


def test_a_student_cannot_write_questions(bank, student):
    with pytest.raises(AccountError) as exc:
        bank.create(student, mcq())
    assert exc.value.code == "forbidden"


def test_only_the_author_can_remove_a_question(bank, users, teacher):
    created = bank.create(teacher, mcq())
    other = users.signup("sara", "Sara Kamel", "teach123", role="teacher", teacher_code="TEACH-2026")
    with pytest.raises(AccountError):
        bank.delete(other, created["id"])
    bank.delete(teacher, created["id"])
    assert bank.list_for() == []


@pytest.mark.parametrize(
    "patch,expected",
    [
        ({"prompt": "   "}, "no text"),
        ({"options": ["Only one"]}, "between 2 and 4"),
        ({"options": ["A", "B", "C", "D", "E"]}, "between 2 and 4"),
        ({"options": ["Same", "Same", "Other"]}, "the same"),
        ({"answer": 9}, "mark which option"),
        ({"answer": None}, "mark which option"),
        ({"type": "essay"}, "point' or 'choice'"),
        ({"organ": ""}, "which organ"),
        ({"prompt": "x" * 400}, "too long"),
    ],
)
def test_a_badly_written_question_is_refused_with_a_reason(bank, teacher, patch, expected):
    with pytest.raises(AccountError) as exc:
        bank.create(teacher, mcq(**patch))
    assert expected in exc.value.message


def test_a_point_at_it_question_needs_a_structure(bank, teacher):
    with pytest.raises(AccountError) as exc:
        bank.create(teacher, {"organ": "heart", "type": "point", "prompt": "Point at it"})
    assert "needs a structure" in exc.value.message
    created = bank.create(
        teacher, {"organ": "heart", "type": "point", "prompt": "Point at the mitral valve", "partId": "mitral_valve"}
    )
    assert created["partId"] == "mitral_valve"


def test_options_are_trimmed_and_blank_ones_dropped(bank, teacher):
    created = bank.create(teacher, mcq(options=["  Mitral valve  ", "Aortic valve", "   ", "Tricuspid valve"]))
    assert created["options"] == ["Mitral valve", "Aortic valve", "Tricuspid valve"]


def test_a_question_keeps_its_shape_through_the_shared_validator(bank, teacher):
    """The bank and the quiz use one validator, so a question cannot be stored
    in a shape the quiz would refuse."""
    from anatomotion_vision.accounts.questions import validate_question

    created = bank.create(teacher, mcq(topic="Valves"))
    revalidated = validate_question(created)
    assert revalidated["prompt"] == created["prompt"]
    assert revalidated["options"] == created["options"]
    assert revalidated["answer"] == created["answer"]


# ---- the quiz is a second grant (R9) ------------------------------------------


def test_a_new_enrolment_has_no_quiz_yet(modules, teacher, student):
    entry = modules.add(teacher, "lungs", student.id)
    assert entry["quizAssigned"] is False
    assert modules.quiz_assigned("lungs", student.id) is False


def test_the_teacher_ticks_the_quiz_and_can_untick_it(modules, teacher, student):
    modules.add(teacher, "lungs", student.id)
    modules.set_quiz(teacher, "lungs", student.id, True)
    assert modules.quiz_assigned("lungs", student.id) is True
    modules.set_quiz(teacher, "lungs", student.id, False)
    assert modules.quiz_assigned("lungs", student.id) is False


def test_a_quiz_cannot_be_sat_before_the_teacher_sets_it(modules, teacher, student):
    modules.add(teacher, "lungs", student.id)
    with pytest.raises(AccountError) as exc:
        modules.record_result(student, "lungs", {"score": 1, "total": 1})
    assert exc.value.code == "forbidden"


def test_only_a_teacher_sets_a_quiz(modules, teacher, student):
    modules.add(teacher, "lungs", student.id)
    with pytest.raises(AccountError) as exc:
        modules.set_quiz(student, "lungs", student.id, True)
    assert exc.value.code == "forbidden"


def test_a_quiz_cannot_be_set_for_somebody_not_in_the_module(modules, teacher, student):
    with pytest.raises(AccountError) as exc:
        modules.set_quiz(teacher, "lungs", student.id, True)
    assert exc.value.code == "invalid"


def test_unticking_a_sat_quiz_keeps_the_result(modules, teacher, student):
    # The score is a record of something that happened.
    modules.add(teacher, "lungs", student.id)
    modules.set_quiz(teacher, "lungs", student.id, True)
    modules.record_result(student, "lungs", {"score": 2, "total": 3})
    entry = modules.set_quiz(teacher, "lungs", student.id, False)
    assert entry["result"]["score"] == 2


# ---- the attention figures (R10) -----------------------------------------------


def test_focus_figures_are_stored_with_the_result(modules, teacher, student):
    modules.add(teacher, "liver", student.id)
    modules.set_quiz(teacher, "liver", student.id, True)
    stored = modules.record_result(
        student,
        "liver",
        {
            "score": 3,
            "total": 4,
            "focus": {
                "onScreenPct": 82.4,
                "facePresentPct": 95.0,
                "lookAways": 3,
                "longestAwayS": 6.25,
                "alerts": 2,
                "calibrated": True,
            },
        },
    )
    assert stored["focus"] == {
        "onScreenPct": 82.4,
        "facePresentPct": 95.0,
        "lookAways": 3,
        "longestAwayS": 6.2,
        "alerts": 2,
        "calibrated": True,
        "endedEarly": False,
    }


def test_a_percentage_a_browser_invents_is_clamped(modules, teacher, student):
    # "112 % focused" would make a teacher stop believing the whole page.
    modules.add(teacher, "liver", student.id)
    modules.set_quiz(teacher, "liver", student.id, True)
    stored = modules.record_result(
        student,
        "liver",
        {"score": 1, "total": 1, "focus": {"onScreenPct": 112, "lookAways": -4, "longestAwayS": "x"}},
    )
    assert stored["focus"]["onScreenPct"] == 100.0
    assert stored["focus"]["lookAways"] == 0
    assert stored["focus"]["longestAwayS"] == 0.0


def test_a_result_without_focus_figures_is_still_accepted(modules, teacher, student):
    modules.add(teacher, "liver", student.id)
    modules.set_quiz(teacher, "liver", student.id, True)
    stored = modules.record_result(student, "liver", {"score": 1, "total": 1})
    assert stored["focus"] is None


def test_a_paper_closed_by_the_invigilation_is_recorded_as_such(modules, teacher, student):
    """A short score because the paper was closed is not the same as a short
    score because the student answered badly, so the teacher is told which."""
    modules.add(teacher, "lungs", student.id)
    modules.set_quiz(teacher, "lungs", student.id, True)
    stored = modules.record_result(
        student,
        "lungs",
        {"score": 1, "total": 8, "focus": {"lookAways": 2, "alerts": 2, "endedEarly": True}},
    )
    assert stored["focus"]["endedEarly"] is True
    assert stored["score"] == 1


def test_a_normal_result_is_not_flagged_as_ended_early(modules, teacher, student):
    modules.add(teacher, "lungs", student.id)
    modules.set_quiz(teacher, "lungs", student.id, True)
    stored = modules.record_result(student, "lungs", {"score": 7, "total": 8, "focus": {"lookAways": 0}})
    assert stored["focus"]["endedEarly"] is False
