"""`/api/*`: sign-up, sign-in, role gating, CRUD over HTTP, CORS and preflight."""

import pytest

from anatomotion_vision.accounts import ProfileStore, SessionStore, UserStore
from anatomotion_vision.accounts.modules import ModuleStore
from anatomotion_vision.config import load_config
from anatomotion_vision.interpretation.frame_source import IdleFrameSource
from anatomotion_vision.transport.http_api import AccountsApi
from anatomotion_vision.transport.ws_server import VisionServer

LOCAL = {"Origin": "http://127.0.0.1:5173"}


@pytest.fixture
def api(tmp_path):
    return AccountsApi(
        UserStore(tmp_path / "users.json", teacher_code="TEACH-2026", max_attempts=3, lock_s=30.0),
        ProfileStore(tmp_path / "profiles"),
        SessionStore(ttl_s=3600),
    )


@pytest.fixture
async def client(aiohttp_client, api):
    server = VisionServer(load_config(), IdleFrameSource(), None, api)
    return await aiohttp_client(server.build_app())


async def signup(client, username, name, password, role="student", code=None):
    body = {"username": username, "name": name, "password": password, "role": role}
    if code:
        body["teacherCode"] = code
    resp = await client.post("/api/auth/signup", json=body, headers=LOCAL)
    return resp, await resp.json()


def auth(token):
    return {**LOCAL, "Authorization": f"Bearer {token}"}


@pytest.fixture
async def teacher(client):
    _, body = await signup(client, "hani", "Hani Mansour", "teach123", "teacher", "TEACH-2026")
    return body


@pytest.fixture
async def student(client, teacher):
    resp = await client.post(
        "/api/users",
        json={"username": "nour", "name": "Nour Adel", "password": "study123"},
        headers=auth(teacher["token"]),
    )
    body = await resp.json()
    return body["user"]


# ---- sign-up and sign-in ------------------------------------------------------


async def test_signup_returns_a_token_a_user_and_a_profile(client):
    resp, body = await signup(client, "basma", "Basma Ali", "pass1234")
    assert resp.status == 200 and body["ok"] is True
    assert body["user"]["role"] == "student"
    assert body["profile"]["progress"]["lastOrgan"] is None
    assert "passwordHash" not in body["user"]
    assert body["token"]


async def test_teacher_signup_needs_the_code(client):
    resp, body = await signup(client, "faker", "Fake Teacher", "pass1234", "teacher", "nope")
    assert resp.status == 403 and body["error"]["code"] == "forbidden"


async def test_duplicate_username_is_a_conflict(client):
    await signup(client, "basma", "Basma Ali", "pass1234")
    resp, body = await signup(client, "basma", "Basma Two", "pass1234")
    assert resp.status == 409 and body["error"]["code"] == "conflict"


async def test_login_then_resume_with_the_token(client):
    await signup(client, "basma", "Basma Ali", "pass1234")
    resp = await client.post("/api/auth/login", json={"username": "basma", "password": "pass1234"}, headers=LOCAL)
    body = await resp.json()
    assert resp.status == 200
    me = await client.get("/api/auth/me", headers=auth(body["token"]))
    assert (await me.json())["user"]["username"] == "basma"


async def test_wrong_password_is_401(client):
    await signup(client, "basma", "Basma Ali", "pass1234")
    resp = await client.post("/api/auth/login", json={"username": "basma", "password": "x"}, headers=LOCAL)
    assert resp.status == 401


async def test_too_many_attempts_locks_with_423(client):
    await signup(client, "basma", "Basma Ali", "pass1234")
    for _ in range(3):
        await client.post("/api/auth/login", json={"username": "basma", "password": "x"}, headers=LOCAL)
    resp = await client.post("/api/auth/login", json={"username": "basma", "password": "pass1234"}, headers=LOCAL)
    assert resp.status == 423


async def test_logout_invalidates_the_token(client):
    _, body = await signup(client, "basma", "Basma Ali", "pass1234")
    await client.post("/api/auth/logout", headers=auth(body["token"]))
    resp = await client.get("/api/auth/me", headers=auth(body["token"]))
    assert resp.status == 401


async def test_endpoints_need_a_token(client):
    assert (await client.get("/api/auth/me", headers=LOCAL)).status == 401
    assert (await client.get("/api/users", headers=LOCAL)).status == 401
    assert (await client.get("/api/modules", headers=LOCAL)).status == 401


async def test_malformed_body_is_a_clean_400(client):
    resp = await client.post(
        "/api/auth/login", data="not json", headers={**LOCAL, "Content-Type": "application/json"}
    )
    assert resp.status == 400
    assert (await resp.json())["error"]["code"] == "invalid"


# ---- CORS ----------------------------------------------------------------------


async def test_preflight_is_answered_for_local_pages(client):
    resp = await client.options(
        "/api/users",
        headers={**LOCAL, "Access-Control-Request-Method": "PATCH", "Access-Control-Request-Headers": "authorization"},
    )
    assert resp.status == 204
    assert resp.headers["Access-Control-Allow-Origin"] == LOCAL["Origin"]
    assert "PATCH" in resp.headers["Access-Control-Allow-Methods"]
    assert "Authorization" in resp.headers["Access-Control-Allow-Headers"]


async def test_foreign_origin_is_refused(client):
    resp = await client.post(
        "/api/auth/login",
        json={"username": "x", "password": "y"},
        headers={"Origin": "https://evil.example"},
    )
    assert resp.status == 403
    assert "Access-Control-Allow-Origin" not in resp.headers


# ---- users (CRUD) ----------------------------------------------------------------


async def test_teacher_lists_the_roster_but_a_student_cannot(client, teacher, student):
    resp = await client.get("/api/users", headers=auth(teacher["token"]))
    body = await resp.json()
    assert {u["username"] for u in body["users"]} == {"hani", "nour"}

    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    student_token = (await login.json())["token"]
    assert (await client.get("/api/users", headers=auth(student_token))).status == 403


async def test_teacher_creates_updates_and_deletes_a_student(client, teacher, student):
    patch = await client.patch(
        f"/api/users/{student['id']}", json={"name": "Nour Adel Hassan"}, headers=auth(teacher["token"])
    )
    assert (await patch.json())["user"]["name"] == "Nour Adel Hassan"

    delete = await client.delete(f"/api/users/{student['id']}", headers=auth(teacher["token"]))
    assert delete.status == 200
    roster = await (await client.get("/api/users", headers=auth(teacher["token"]))).json()
    assert {u["username"] for u in roster["users"]} == {"hani"}


async def test_a_student_cannot_edit_another_student(client, teacher, student):
    other = await client.post(
        "/api/users",
        json={"username": "omar", "name": "Omar Fathy", "password": "study123"},
        headers=auth(teacher["token"]),
    )
    other_id = (await other.json())["user"]["id"]
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    resp = await client.patch(f"/api/users/{other_id}", json={"name": "Hacked"}, headers=auth(token))
    assert resp.status == 403


async def test_deleting_an_account_signs_it_out(client, teacher, student):
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    await client.delete(f"/api/users/{student['id']}", headers=auth(teacher["token"]))
    assert (await client.get("/api/auth/me", headers=auth(token))).status == 401


# ---- profiles -------------------------------------------------------------------------


async def test_profile_is_saved_and_read_back(client, teacher):
    user_id = teacher["user"]["id"]
    put = await client.put(
        f"/api/users/{user_id}/profile",
        json={"progress": {"lastOrgan": "heart"}, "calibration": {"box": [0.2, 0.2, 0.8, 0.8]}},
        headers=auth(teacher["token"]),
    )
    assert (await put.json())["profile"]["progress"]["lastOrgan"] == "heart"
    got = await client.get(f"/api/users/{user_id}/profile", headers=auth(teacher["token"]))
    assert (await got.json())["profile"]["calibration"]["box"] == [0.2, 0.2, 0.8, 0.8]


async def test_students_cannot_write_another_profile(client, teacher, student):
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    resp = await client.put(
        f"/api/users/{teacher['user']['id']}/profile", json={"progress": {}}, headers=auth(token)
    )
    assert resp.status == 403


async def test_teacher_may_read_a_student_profile(client, teacher, student):
    resp = await client.get(f"/api/users/{student['id']}/profile", headers=auth(teacher["token"]))
    assert resp.status == 200


# ---- assignments and the class view --------------------------------------------------------


async def test_a_teacher_gives_a_module_and_sees_the_result(client, teacher, student):
    """The whole loop, in the shape it has now: give out a module, the student
    sits its quiz, the score comes back on the class view."""
    auth_teacher = auth(teacher["token"])

    given = await client.put(f"/api/modules/heart/students/{student['id']}", headers=auth_teacher)
    assert given.status == 200
    assert (await given.json())["enrolled"] is True

    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]

    mine = await (await client.get("/api/modules", headers=auth(token))).json()
    assert list(mine["modules"]) == ["heart"]
    assert mine["modules"]["heart"]["result"] is None
    # The module arrives without its quiz: the teacher ticks that separately.
    assert mine["modules"]["heart"]["quizAssigned"] is False

    ticked = await client.put(
        f"/api/modules/heart/students/{student['id']}/quiz", headers=auth_teacher
    )
    assert ticked.status == 200
    assert (await ticked.json())["quizAssigned"] is True

    handed = await client.post(
        "/api/modules/heart/result",
        json={"score": 4, "total": 5, "confused": ["q3"], "durationS": 212},
        headers=auth(token),
    )
    assert handed.status == 200

    report = await (await client.get("/api/class", headers=auth_teacher)).json()
    row = next(r for r in report["students"] if r["user"]["id"] == student["id"])
    assert row["modules"]["heart"]["result"]["score"] == 4
    assert row["modules"]["heart"]["result"]["confused"] == ["q3"]


async def test_taking_a_module_away_takes_the_result_with_it(client, teacher, student):
    auth_teacher = auth(teacher["token"])
    await client.put(f"/api/modules/brain/students/{student['id']}", headers=auth_teacher)
    await client.put(f"/api/modules/brain/students/{student['id']}/quiz", headers=auth_teacher)
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    await client.post("/api/modules/brain/result", json={"score": 2, "total": 3}, headers=auth(token))

    removed = await client.delete(f"/api/modules/brain/students/{student['id']}", headers=auth_teacher)
    assert removed.status == 200
    mine = await (await client.get("/api/modules", headers=auth(token))).json()
    assert mine["modules"] == {}


async def test_giving_the_same_module_twice_is_harmless(client, teacher, student):
    # A dwell can easily fire twice; it must not matter.
    headers = auth(teacher["token"])
    first = await client.put(f"/api/modules/heart/students/{student['id']}", headers=headers)
    second = await client.put(f"/api/modules/heart/students/{student['id']}", headers=headers)
    assert first.status == second.status == 200
    assert (await first.json())["entry"]["enrolledAt"] == (await second.json())["entry"]["enrolledAt"]


async def test_a_student_cannot_give_out_modules(client, teacher, student):
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    resp = await client.put(f"/api/modules/heart/students/{student['id']}", headers=auth(token))
    assert resp.status == 403


async def test_a_result_for_a_module_you_were_never_given_is_refused(client, teacher, student):
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    resp = await client.post("/api/modules/liver/result", json={"score": 5, "total": 5}, headers=auth(token))
    assert resp.status == 403


async def test_a_score_cannot_exceed_the_number_of_questions(client, teacher, student):
    headers = auth(teacher["token"])
    await client.put(f"/api/modules/kidney/students/{student['id']}", headers=headers)
    await client.put(f"/api/modules/kidney/students/{student['id']}/quiz", headers=headers)
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    await client.post("/api/modules/kidney/result", json={"score": 99, "total": 5}, headers=auth(token))
    report = await (await client.get("/api/class", headers=headers)).json()
    row = next(r for r in report["students"] if r["user"]["id"] == student["id"])
    assert row["modules"]["kidney"]["result"]["score"] == 5


async def test_nonsense_module_ids_are_refused(client, teacher, student):
    headers = auth(teacher["token"])
    assert (await client.put(f"/api/modules/..%2Fetc/students/{student['id']}", headers=headers)).status in (400, 404)


async def test_deleting_a_student_takes_them_out_of_every_module(client, teacher, student):
    headers = auth(teacher["token"])
    await client.put(f"/api/modules/heart/students/{student['id']}", headers=headers)
    await client.delete(f"/api/users/{student['id']}", headers=headers)
    overview = await (await client.get("/api/modules", headers=headers)).json()
    assert all(student["id"] not in entry for entry in overview["modules"].values())


# ---- study session: the camera opens only while somebody studies -------------------


class SpySource(IdleFrameSource):
    """Records start/stop so the test can see the camera being opened and released."""

    def __init__(self):
        super().__init__()
        self.calls: list[str] = []

    def start(self):
        self.calls.append("start")

    def stop(self):
        self.calls.append("stop")


@pytest.fixture
async def session_client(aiohttp_client, tmp_path):
    source = SpySource()
    api = AccountsApi(
        UserStore(tmp_path / "users.json", teacher_code="TEACH-2026"),
        ProfileStore(tmp_path / "profiles"),
        SessionStore(ttl_s=3600),
        source,
    )
    server = VisionServer(load_config(), source, None, api, defer_source=True)
    return await aiohttp_client(server.build_app()), source


async def test_camera_stays_closed_until_a_session_starts(session_client):
    client, source = session_client
    assert source.calls == []  # nothing opened while the sign-in screen is up

    _, body = await signup(client, "nour", "Nour Adel", "study123")
    token = body["token"]

    assert (await client.post("/api/session/start", headers=auth(token))).status == 200
    assert source.calls == ["start"]
    assert (await client.post("/api/session/stop", headers=auth(token))).status == 200
    assert source.calls == ["start", "stop"]


async def test_the_camera_can_be_opened_before_anyone_signs_in(session_client):
    # The face *is* the sign-in, so the welcome screen has to be able to show a
    # camera preview before there is an account to authenticate with.
    client, source = session_client
    assert (await client.post("/api/session/start", headers=LOCAL)).status == 200
    assert source.calls == ["start"]


async def test_a_foreign_page_still_cannot_touch_the_camera(session_client):
    client, source = session_client
    resp = await client.post("/api/session/start", headers={"Origin": "https://evil.example"})
    assert resp.status == 403
    assert source.calls == []


# ---- face identification over HTTP (Phase IV item 6) -------------------------------


class FakeFaceSource(IdleFrameSource):
    """A camera pipeline that returns a face reading we control."""

    def __init__(self, embedding=None, ok=True):
        self.embedding = embedding or [0.1] * 128
        self.ok = ok
        self.captures = 0

    def capture_face(self, frames=5):
        self.captures += 1
        if not self.ok:
            return {"ok": False, "reason": "No face found."}
        return {"ok": True, "embedding": self.embedding, "frames": frames, "avatar": b"\xff\xd8jpeg"}

    def identifier(self):
        from anatomotion_vision.perception.face.identify import FaceIdentifier
        from pathlib import Path

        models = Path(__file__).resolve().parent.parent / "models"
        detector = models / "face_detection_yunet_2023mar.onnx"
        recognizer = models / "face_recognition_sface_2021dec.onnx"
        if not detector.exists() or not recognizer.exists():
            return None
        return FaceIdentifier(detector, recognizer)


@pytest.fixture
def face_setup(aiohttp_client, tmp_path):
    async def build(**kwargs):
        source = FakeFaceSource(**kwargs)
        api = AccountsApi(
            UserStore(tmp_path / "users.json", teacher_code="TEACH-2026"),
            ProfileStore(tmp_path / "profiles"),
            SessionStore(ttl_s=3600),
            source,
            avatars_dir=tmp_path / "avatars",
        )
        server = VisionServer(load_config(), source, None, api)
        return await aiohttp_client(server.build_app()), source

    return build


async def test_enrol_a_face_then_sign_in_with_it(face_setup):
    client, source = await face_setup()
    _, body = await signup(client, "nour", "Nour Adel", "study123")
    token, user_id = body["token"], body["user"]["id"]
    assert body["user"]["faceEnrolled"] is False

    enrolled = await client.post(f"/api/users/{user_id}/face", headers=auth(token))
    assert enrolled.status == 200
    assert (await enrolled.json())["user"]["faceEnrolled"] is True

    # A fresh page, no token: the face alone signs in.
    resp = await client.post("/api/auth/login-face", headers=LOCAL)
    assert resp.status == 200
    signed = await resp.json()
    assert signed["user"]["id"] == user_id
    assert signed["token"] and signed["token"] != token


async def test_a_stranger_is_not_signed_in_as_somebody_else(face_setup):
    client, source = await face_setup()
    _, body = await signup(client, "nour", "Nour Adel", "study123")
    await client.post(f"/api/users/{body['user']['id']}/face", headers=auth(body["token"]))

    source.embedding = [(-1.0) ** i for i in range(128)]  # a different person
    resp = await client.post("/api/auth/login-face", headers=LOCAL)
    assert resp.status == 401
    assert "not recognised" in (await resp.json())["error"]["message"].lower()


async def test_nobody_enrolled_means_no_face_login(face_setup):
    client, _ = await face_setup()
    await signup(client, "nour", "Nour Adel", "study123")
    assert (await client.post("/api/auth/login-face", headers=LOCAL)).status == 401


async def test_no_face_in_front_of_the_camera_says_so(face_setup):
    client, _ = await face_setup(ok=False)
    resp = await client.post("/api/auth/login-face", headers=LOCAL)
    assert resp.status == 400
    assert "No face found" in (await resp.json())["error"]["message"]


async def test_the_password_still_works_after_enrolling_a_face(face_setup):
    client, _ = await face_setup()
    _, body = await signup(client, "nour", "Nour Adel", "study123")
    await client.post(f"/api/users/{body['user']['id']}/face", headers=auth(body["token"]))
    resp = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    assert resp.status == 200


async def test_you_cannot_enrol_somebody_elses_face(face_setup):
    client, _ = await face_setup()
    _, teacher_body = await signup(client, "hani", "Hani Mansour", "teach123", "teacher", "TEACH-2026")
    other = await client.post(
        "/api/users",
        json={"username": "nour", "name": "Nour Adel", "password": "study123"},
        headers=auth(teacher_body["token"]),
    )
    other_id = (await other.json())["user"]["id"]
    resp = await client.post(f"/api/users/{other_id}/face", headers=auth(teacher_body["token"]))
    assert resp.status == 403


async def test_the_avatar_photo_is_served_and_removed_with_the_face(face_setup):
    client, _ = await face_setup()
    _, body = await signup(client, "nour", "Nour Adel", "study123")
    user_id, token = body["user"]["id"], body["token"]
    await client.post(f"/api/users/{user_id}/face", headers=auth(token))

    photo = await client.get(f"/api/users/{user_id}/avatar", headers=LOCAL)
    assert photo.status == 200 and photo.content_type == "image/jpeg"

    removed = await client.delete(f"/api/users/{user_id}/face", headers=auth(token))
    assert (await removed.json())["user"]["faceEnrolled"] is False
    assert (await client.get(f"/api/users/{user_id}/avatar", headers=LOCAL)).status == 404


async def test_face_data_goes_when_the_account_does(face_setup):
    client, _ = await face_setup()
    _, teacher_body = await signup(client, "hani", "Hani Mansour", "teach123", "teacher", "TEACH-2026")
    created = await client.post(
        "/api/users",
        json={"username": "nour", "name": "Nour Adel", "password": "study123"},
        headers=auth(teacher_body["token"]),
    )
    student_id = (await created.json())["user"]["id"]
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    await client.post(f"/api/users/{student_id}/face", headers=auth((await login.json())["token"]))
    assert (await client.get(f"/api/users/{student_id}/avatar", headers=LOCAL)).status == 200

    await client.delete(f"/api/users/{student_id}", headers=auth(teacher_body["token"]))
    assert (await client.get(f"/api/users/{student_id}/avatar", headers=LOCAL)).status == 404


# ---- face-only sign-up: no keyboard anywhere (Phase IV) -----------------------------


async def test_signing_up_with_a_face_issues_a_name_and_a_role(face_setup):
    client, _ = await face_setup()
    resp = await client.post("/api/auth/face-signup", json={"role": "student"}, headers=LOCAL)
    assert resp.status == 200
    body = await resp.json()
    assert body["user"]["name"] == "Student 01"
    assert body["user"]["role"] == "student"
    assert body["user"]["faceEnrolled"] is True
    assert body["token"]


def different_face(seed: int) -> list[float]:
    """A distinct pseudo-face.

    Not a scalar multiple of another one: cosine similarity ignores magnitude,
    so `[k*x]` and `[x]` are the *same* person as far as the recogniser is
    concerned - which is correct, and caught this test out.
    """
    import numpy as np

    return [float(v) for v in np.random.default_rng(seed).normal(size=128)]


async def test_names_count_up_within_a_role(face_setup):
    client, source = await face_setup()
    names = []
    for i in range(3):
        source.embedding = different_face(i)
        resp = await client.post("/api/auth/face-signup", json={"role": "student"}, headers=LOCAL)
        names.append((await resp.json())["user"]["name"])
    source.embedding = different_face(99)
    teacher = await client.post("/api/auth/face-signup", json={"role": "teacher"}, headers=LOCAL)
    assert names == ["Student 01", "Student 02", "Student 03"]
    assert (await teacher.json())["user"]["name"] == "Teacher 01"


async def test_the_same_face_cannot_make_a_second_account(face_setup):
    client, _ = await face_setup()
    await client.post("/api/auth/face-signup", json={"role": "student"}, headers=LOCAL)
    again = await client.post("/api/auth/face-signup", json={"role": "student"}, headers=LOCAL)
    assert again.status == 409
    assert "already have an account" in (await again.json())["error"]["message"]


async def test_signing_up_needs_a_role(face_setup):
    client, _ = await face_setup()
    resp = await client.post("/api/auth/face-signup", json={}, headers=LOCAL)
    assert resp.status == 400
    assert "student or teacher" in (await resp.json())["error"]["message"]


async def test_a_photograph_can_sign_in_and_that_is_accepted(face_setup):
    """There is no liveness check, by the team's choice.

    This test exists so the limitation is recorded rather than discovered: a
    photograph held up to the camera is indistinguishable from the person, and
    face recognition here is a convenience, not a security boundary.
    """
    client, _ = await face_setup()
    resp = await client.post("/api/auth/face-signup", json={"role": "student"}, headers=LOCAL)
    assert resp.status == 200


async def test_signing_in_searches_only_the_chosen_role(face_setup):
    client, source = await face_setup()
    student = await client.post("/api/auth/face-signup", json={"role": "student"}, headers=LOCAL)
    student_id = (await student.json())["user"]["id"]

    # The same person, asked for as a teacher, must not be found.
    as_teacher = await client.post("/api/auth/login-face", json={"role": "teacher"}, headers=LOCAL)
    assert as_teacher.status == 401

    as_student = await client.post("/api/auth/login-face", json={"role": "student"}, headers=LOCAL)
    assert as_student.status == 200
    assert (await as_student.json())["user"]["id"] == student_id


async def test_a_face_account_has_no_password_to_guess(face_setup):
    client, _ = await face_setup()
    signed = await client.post("/api/auth/face-signup", json={"role": "teacher"}, headers=LOCAL)
    username = (await signed.json())["user"]["username"]
    resp = await client.post(
        "/api/auth/login", json={"username": username, "password": "anything"}, headers=LOCAL
    )
    assert resp.status == 401
    assert "signs in with a face" in (await resp.json())["error"]["message"]


async def test_a_student_cannot_sit_a_quiz_the_teacher_has_not_set(client, teacher, student):
    """R9: being in a module is the material; the quiz is a second grant."""
    headers = auth(teacher["token"])
    await client.put(f"/api/modules/lungs/students/{student['id']}", headers=headers)
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    refused = await client.post("/api/modules/lungs/result", json={"score": 1, "total": 1}, headers=auth(token))
    assert refused.status == 403


async def test_unticking_the_quiz_closes_it_again(client, teacher, student):
    headers = auth(teacher["token"])
    await client.put(f"/api/modules/lungs/students/{student['id']}", headers=headers)
    await client.put(f"/api/modules/lungs/students/{student['id']}/quiz", headers=headers)
    cleared = await client.delete(f"/api/modules/lungs/students/{student['id']}/quiz", headers=headers)
    assert cleared.status == 200
    assert (await cleared.json())["quizAssigned"] is False


async def test_a_student_cannot_tick_their_own_quiz(client, teacher, student):
    headers = auth(teacher["token"])
    await client.put(f"/api/modules/lungs/students/{student['id']}", headers=headers)
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    resp = await client.put(f"/api/modules/lungs/students/{student['id']}/quiz", headers=auth(token))
    assert resp.status == 403


async def test_the_focus_figures_reach_the_teacher(client, teacher, student):
    """R10: the class view carries how much of the quiz was spent looking at it."""
    headers = auth(teacher["token"])
    await client.put(f"/api/modules/liver/students/{student['id']}", headers=headers)
    await client.put(f"/api/modules/liver/students/{student['id']}/quiz", headers=headers)
    login = await client.post("/api/auth/login", json={"username": "nour", "password": "study123"}, headers=LOCAL)
    token = (await login.json())["token"]
    await client.post(
        "/api/modules/liver/result",
        json={
            "score": 3,
            "total": 4,
            "focus": {"onScreenPct": 74.2, "lookAways": 4, "longestAwayS": 9.0, "alerts": 2},
        },
        headers=auth(token),
    )
    report = await (await client.get("/api/class", headers=headers)).json()
    row = next(r for r in report["students"] if r["user"]["id"] == student["id"])
    focus = row["modules"]["liver"]["result"]["focus"]
    assert focus["onScreenPct"] == 74.2
    assert focus["lookAways"] == 4
    assert focus["alerts"] == 2
