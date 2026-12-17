"""`/api/*` - accounts, profiles, assignments and quizzes over plain HTTP JSON.

Mounted on the same aiohttp app as `/ws`, so there is one process and one port.

Three things worth knowing about this layer:

1. **It never does real work on the event loop.** Reading a user runs scrypt,
   which deliberately takes ~60-100 ms. On the event loop that would stall the
   30 Hz frame broadcast, so every store call goes through
   ``asyncio.to_thread``.
2. **Authentication is a bearer token** issued by :class:`SessionStore`:
   ``Authorization: Bearer <token>``. :meth:`_actor` resolves it to a
   :class:`User`, and handlers that need a signed-in user call it first.
3. **Browsers need CORS and preflight.** The app is served from
   ``127.0.0.1:5173`` and the API lives on ``127.0.0.1:8765``, so every
   non-simple request (PATCH, DELETE, JSON PUT) is preceded by an ``OPTIONS``
   request. :func:`cors_middleware` answers those and attaches the headers,
   still only for local origins.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Awaitable, Callable

from aiohttp import web

from ..accounts import AccountError, ModuleStore, ProfileStore, QuestionBank, SessionStore, UserStore
from ..accounts.assignments import AssignmentStore
from ..accounts.store import User
from ..interpretation.frame_source import FrameSource
from .origins import origin_allowed

log = logging.getLogger(__name__)

API_PREFIX = "/api/"
ALLOW_METHODS = "GET, POST, PATCH, PUT, DELETE, OPTIONS"
ALLOW_HEADERS = "Content-Type, Authorization"


def _cors_headers(request: web.Request) -> dict[str, str]:
    origin = request.headers.get("Origin")
    if not origin or not origin_allowed(origin):
        return {}
    return {
        "Access-Control-Allow-Origin": origin,
        "Access-Control-Allow-Methods": ALLOW_METHODS,
        "Access-Control-Allow-Headers": ALLOW_HEADERS,
        "Access-Control-Max-Age": "600",
        "Vary": "Origin",
    }


@web.middleware
async def cors_middleware(
    request: web.Request, handler: Callable[[web.Request], Awaitable[web.StreamResponse]]
) -> web.StreamResponse:
    """Answer `/api` preflights and attach CORS headers to `/api` responses."""
    if not request.path.startswith(API_PREFIX):
        return await handler(request)
    if not origin_allowed(request.headers.get("Origin")):
        return web.json_response({"ok": False, "error": {"code": "forbidden", "message": "origin not allowed"}}, status=403)
    if request.method == "OPTIONS":
        return web.Response(status=204, headers=_cors_headers(request))
    response = await handler(request)
    for key, value in _cors_headers(request).items():
        response.headers.setdefault(key, value)
    return response


def _fail(request: web.Request, code: str, message: str, status: int) -> web.Response:
    return web.json_response(
        {"ok": False, "error": {"code": code, "message": message}}, status=status, headers=_cors_headers(request)
    )


def api_route(handler: Callable[..., Awaitable[web.Response]]) -> Callable[..., Awaitable[web.Response]]:
    """Turn :class:`AccountError` into a JSON error with the right status."""

    async def wrapped(self: "AccountsApi", request: web.Request) -> web.Response:
        try:
            return await handler(self, request)
        except AccountError as exc:
            return _fail(request, exc.code, exc.message, exc.status)
        except web.HTTPException:
            raise
        except Exception:  # noqa: BLE001 - never leak a stack trace to the page
            log.exception("unhandled error in %s %s", request.method, request.path)
            return _fail(request, "error", "Something went wrong on the vision service.", 500)

    wrapped.__name__ = handler.__name__
    wrapped.__doc__ = handler.__doc__
    return wrapped


class AccountsApi:
    """Routes for users, profiles and assignments."""

    def __init__(
        self,
        users: UserStore,
        profiles: ProfileStore,
        assignments: AssignmentStore,
        sessions: SessionStore,
        source: FrameSource | None = None,
        *,
        questions: QuestionBank | None = None,
        modules: ModuleStore | None = None,
        avatars_dir: Path | None = None,
        face_frames: int = 4,
        enrol_frames: int = 6,
    ) -> None:
        self.users = users
        self.profiles = profiles
        self.assignments = assignments
        self.sessions = sessions
        # Teacher-written quiz questions, kept so they can be reused (item 1).
        self.questions = questions or QuestionBank(profiles.directory.parent / "questions.json")
        # Modules: what a teacher gives a student (Phase IV item 1).
        self.modules = modules or ModuleStore(profiles.directory.parent / "modules.json")
        # The camera pipeline, so a study session can open and release the device.
        self.source = source
        # Face identification (item 6).
        self.avatars_dir = Path(avatars_dir or (profiles.directory.parent / "avatars"))
        self.face_frames = face_frames
        self.enrol_frames = enrol_frames

    # ---- wiring -----------------------------------------------------------

    def add_routes(self, app: web.Application) -> None:
        r = app.router
        r.add_post("/api/auth/signup", self.signup)
        r.add_post("/api/auth/login", self.login)
        r.add_post("/api/auth/logout", self.logout)
        r.add_get("/api/auth/me", self.me)
        r.add_get("/api/users", self.list_users)
        r.add_post("/api/users", self.create_user)
        r.add_patch("/api/users/{id}", self.update_user)
        r.add_delete("/api/users/{id}", self.delete_user)
        r.add_get("/api/users/{id}/profile", self.get_profile)
        r.add_put("/api/users/{id}/profile", self.put_profile)
        r.add_get("/api/assignments", self.list_assignments)
        r.add_post("/api/assignments", self.create_assignment)
        r.add_patch("/api/assignments/{id}", self.update_assignment)
        r.add_delete("/api/assignments/{id}", self.delete_assignment)
        r.add_post("/api/assignments/{id}/submit", self.submit_assignment)
        r.add_get("/api/class", self.class_view)
        # Modules: the teacher's two operations, and the student's results
        r.add_get("/api/modules", self.list_modules)
        r.add_put("/api/modules/{module}/students/{id}", self.add_to_module)
        r.add_delete("/api/modules/{module}/students/{id}", self.remove_from_module)
        r.add_post("/api/modules/{module}/result", self.submit_module_result)
        # Teacher-written quiz questions
        r.add_get("/api/questions", self.list_questions)
        r.add_post("/api/questions", self.create_question)
        r.add_delete("/api/questions/{id}", self.delete_question)
        r.add_post("/api/session/start", self.session_start)
        r.add_post("/api/session/stop", self.session_stop)
        # Face identification (Phase IV item 6). `face-signup` and `face-login`
        # are the product flow: there is no keyboard, so a face is the account.
        r.add_post("/api/auth/face-signup", self.face_signup)
        r.add_post("/api/auth/login-face", self.login_face)
        r.add_post("/api/users/{id}/face", self.enrol_face)
        r.add_delete("/api/users/{id}/face", self.forget_face)
        r.add_get("/api/users/{id}/avatar", self.avatar)
        # One catch-all so a stray preflight on an unknown /api path still answers.
        r.add_route("OPTIONS", "/api/{tail:.*}", self.preflight)

    async def preflight(self, request: web.Request) -> web.Response:
        return web.Response(status=204, headers=_cors_headers(request))

    # ---- helpers ------------------------------------------------------------

    async def _body(self, request: web.Request) -> dict[str, Any]:
        if not request.can_read_body:
            return {}
        try:
            data = await request.json()
        except Exception as exc:  # noqa: BLE001
            raise AccountError("invalid", "Expected a JSON body.") from exc
        if not isinstance(data, dict):
            raise AccountError("invalid", "Expected a JSON object.")
        return data

    def _token(self, request: web.Request) -> str | None:
        header = request.headers.get("Authorization", "")
        if header.lower().startswith("bearer "):
            return header[7:].strip()
        return None

    async def _actor(self, request: web.Request) -> User:
        """The signed-in user, or 401."""
        user_id = self.sessions.user_id(self._token(request))
        if user_id is None:
            raise AccountError("auth", "Please sign in again.")
        user = await asyncio.to_thread(self.users.get, user_id)
        if user is None:
            # Account deleted while signed in.
            self.sessions.revoke(self._token(request))
            raise AccountError("auth", "That account no longer exists.")
        return user

    async def _teacher(self, request: web.Request) -> User:
        actor = await self._actor(request)
        if not actor.is_teacher:
            raise AccountError("forbidden", "Only a teacher can do that.")
        return actor

    def _ok(self, request: web.Request, **payload: Any) -> web.Response:
        return web.json_response({"ok": True, **payload}, headers=_cors_headers(request))

    async def _session_payload(self, request: web.Request, user: User) -> web.Response:
        session = self.sessions.issue(user.id)
        profile = await asyncio.to_thread(self.profiles.get, user.id)
        return self._ok(request, token=session.token, user=self.users.public(user), profile=profile)

    # ---- auth ----------------------------------------------------------------

    @api_route
    async def signup(self, request: web.Request) -> web.Response:
        """Create an account from the sign-up screen (keyboard stage)."""
        body = await self._body(request)
        user = await asyncio.to_thread(
            self.users.signup,
            str(body.get("username", "")),
            str(body.get("name", "")),
            str(body.get("password", "")),
            str(body.get("role", "student")),
            body.get("teacherCode"),
        )
        log.info("signup: %s (%s)", user.username, user.role)
        return await self._session_payload(request, user)

    @api_route
    async def login(self, request: web.Request) -> web.Response:
        body = await self._body(request)
        user = await asyncio.to_thread(
            self.users.authenticate, str(body.get("username", "")), str(body.get("password", ""))
        )
        log.info("login: %s (%s)", user.username, user.role)
        return await self._session_payload(request, user)

    @api_route
    async def logout(self, request: web.Request) -> web.Response:
        self.sessions.revoke(self._token(request))
        return self._ok(request)

    @api_route
    async def me(self, request: web.Request) -> web.Response:
        """Resume a session from a stored token (called on page load)."""
        actor = await self._actor(request)
        profile = await asyncio.to_thread(self.profiles.get, actor.id)
        return self._ok(request, user=self.users.public(actor), profile=profile)

    # ---- users (CRUD) ------------------------------------------------------------

    @api_route
    async def list_users(self, request: web.Request) -> web.Response:
        """Teacher only: the roster."""
        await self._teacher(request)
        users = await asyncio.to_thread(self.users.list_users)
        return self._ok(request, users=[self.users.public(u) for u in users])

    @api_route
    async def create_user(self, request: web.Request) -> web.Response:
        """Teacher adds a student from the console."""
        actor = await self._teacher(request)
        body = await self._body(request)
        user = await asyncio.to_thread(
            self.users.create_by_teacher,
            actor,
            str(body.get("username", "")),
            str(body.get("name", "")),
            str(body.get("password", "")),
            str(body.get("role", "student")),
        )
        return self._ok(request, user=self.users.public(user))

    @api_route
    async def update_user(self, request: web.Request) -> web.Response:
        actor = await self._actor(request)
        body = await self._body(request)
        user = await asyncio.to_thread(self.users.update, actor, request.match_info["id"], body)
        return self._ok(request, user=self.users.public(user))

    @api_route
    async def delete_user(self, request: web.Request) -> web.Response:
        actor = await self._actor(request)
        target_id = request.match_info["id"]
        user = await asyncio.to_thread(self.users.delete, actor, target_id)
        # Clean up everything that belonged to them, face data included.
        self._avatar_path(target_id).unlink(missing_ok=True)
        await asyncio.to_thread(self.profiles.delete, target_id)
        await asyncio.to_thread(self.assignments.drop_student, target_id)
        await asyncio.to_thread(self.modules.drop_student, target_id)
        self.sessions.revoke_user(target_id)
        log.info("deleted account %s (%s)", user.username, user.role)
        return self._ok(request, user=self.users.public(user))

    # ---- profiles ------------------------------------------------------------------

    @api_route
    async def get_profile(self, request: web.Request) -> web.Response:
        actor = await self._actor(request)
        target_id = request.match_info["id"]
        if actor.id != target_id and not actor.is_teacher:
            raise AccountError("forbidden", "You cannot read this profile.")
        if actor.id != target_id:
            await asyncio.to_thread(self.users.require, target_id)
        profile = await asyncio.to_thread(self.profiles.get, target_id)
        return self._ok(request, profile=profile)

    @api_route
    async def put_profile(self, request: web.Request) -> web.Response:
        actor = await self._actor(request)
        target_id = request.match_info["id"]
        if actor.id != target_id:
            raise AccountError("forbidden", "You can only change your own profile.")
        body = await self._body(request)
        profile = await asyncio.to_thread(self.profiles.put, target_id, body)
        return self._ok(request, profile=profile)

    # ---- assignments -------------------------------------------------------------------

    @api_route
    async def list_assignments(self, request: web.Request) -> web.Response:
        """Teachers get the ones they made; students get the ones given to them."""
        actor = await self._actor(request)
        if actor.is_teacher:
            items = await asyncio.to_thread(self.assignments.for_teacher, actor.id)
        else:
            items = await asyncio.to_thread(self.assignments.for_student, actor.id)
        return self._ok(request, assignments=items)

    @api_route
    async def create_assignment(self, request: web.Request) -> web.Response:
        actor = await self._teacher(request)
        body = await self._body(request)
        item = await asyncio.to_thread(self.assignments.create, actor, body)
        return self._ok(request, assignment=item)

    @api_route
    async def update_assignment(self, request: web.Request) -> web.Response:
        actor = await self._teacher(request)
        body = await self._body(request)
        item = await asyncio.to_thread(self.assignments.update, actor, request.match_info["id"], body)
        return self._ok(request, assignment=item)

    @api_route
    async def delete_assignment(self, request: web.Request) -> web.Response:
        actor = await self._teacher(request)
        item = await asyncio.to_thread(self.assignments.delete, actor, request.match_info["id"])
        return self._ok(request, assignment=item)

    @api_route
    async def submit_assignment(self, request: web.Request) -> web.Response:
        """A student hands in a quiz result."""
        actor = await self._actor(request)
        body = await self._body(request)
        submission = await asyncio.to_thread(self.assignments.submit, actor, request.match_info["id"], body)
        return self._ok(request, submission=submission)

    # ---- face identification (item 6) --------------------------------------------------

    def _avatar_path(self, user_id: str) -> Path:
        safe = "".join(c for c in user_id if c.isalnum() or c in "_-")[:64] or "unknown"
        return self.avatars_dir / f"{safe}.jpg"

    async def _capture(self, frames: int) -> dict[str, Any]:
        """Ask the pipeline for a face reading, off the event loop."""
        capture = getattr(self.source, "capture_face", None)
        if not callable(capture):
            raise AccountError("invalid", "This machine has no camera pipeline.")
        result = await asyncio.to_thread(capture, frames)
        if not result.get("ok"):
            raise AccountError("invalid", str(result.get("reason", "Could not read a face.")))
        return result

    def _role_of(self, body: dict[str, Any]) -> str:
        role = str(body.get("role", "")).strip().lower()
        if role not in ("student", "teacher"):
            raise AccountError("invalid", "Choose student or teacher first.")
        return role

    async def _save_avatar(self, user_id: str, data: bytes | None) -> str | None:
        if not data:
            return None
        path = self._avatar_path(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)
        return f"/api/users/{user_id}/avatar"

    @api_route
    async def face_signup(self, request: web.Request) -> web.Response:
        """Create an account from a face and a role, with nothing typed.

        The person picks student or teacher by pointing at it, looks at the
        camera, and the system issues them a name ("Student 07"). There is no
        username and no password, because there is no keyboard to enter one
        with - see `docs/requirements/01-crud-accounts.md`.
        """
        body = await self._body(request)
        role = self._role_of(body)
        result = await self._capture(self.enrol_frames)
        # Refuse to make a second account for a face we already know, or one
        # person could quietly accumulate profiles and lose their own work.
        identify = getattr(self.source, "identifier", None)
        identifier = identify() if callable(identify) else None
        if identifier is not None:
            enrolled = await asyncio.to_thread(self.users.face_templates)
            if identifier.match(result["embedding"], enrolled) is not None:
                raise AccountError("conflict", "You already have an account. Choose Sign in instead.")

        user = await asyncio.to_thread(self.users.create_by_face, role, result["embedding"])
        photo = await self._save_avatar(user.id, result.get("avatar"))
        if photo:
            user = await asyncio.to_thread(self.users.update, user, user.id, {"avatarPhoto": photo})
        log.info("face signup: %s (%s)", user.name, user.role)
        return await self._session_payload(request, user)

    @api_route
    async def login_face(self, request: web.Request) -> web.Response:
        """Sign in by looking at the camera.

        The role is chosen first, by pointing, which narrows the search to that
        group: fewer candidates, fewer ways to be mistaken for someone else.
        """
        body = await self._body(request)
        role = str(body.get("role", "")).strip().lower() or None
        if role is not None and role not in ("student", "teacher"):
            raise AccountError("invalid", "Choose student or teacher first.")

        result = await self._capture(self.face_frames)
        identify = getattr(self.source, "identifier", None)
        identifier = identify() if callable(identify) else None
        if identifier is None:
            raise AccountError("invalid", "Face recognition is not available on this machine.")

        enrolled = await asyncio.to_thread(self.users.face_templates, role)
        match = identifier.match(result["embedding"], enrolled)
        if match is None:
            raise AccountError(
                "auth", "Not recognised. Face the camera with some light on you and try again."
            )
        user_id, score = match
        user = await asyncio.to_thread(self.users.get, user_id)
        if user is None:
            raise AccountError("auth", "Not recognised. Try again.")
        await asyncio.to_thread(self.users.touch, user.id)
        log.info("face login: %s (similarity %.3f)", user.username, score)
        response = await self._session_payload(request, user)
        return response

    @api_route
    async def enrol_face(self, request: web.Request) -> web.Response:
        """Record the signed-in user's face so they can sign in with it."""
        actor = await self._actor(request)
        target_id = request.match_info["id"]
        if actor.id != target_id:
            raise AccountError("forbidden", "You can only enrol your own face.")

        result = await self._capture(self.enrol_frames)
        patch: dict[str, Any] = {"faceTemplate": result["embedding"]}
        if result.get("avatar"):
            path = self._avatar_path(actor.id)
            path.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(path.write_bytes, result["avatar"])
            patch["avatarPhoto"] = f"/api/users/{actor.id}/avatar"
        user = await asyncio.to_thread(self.users.update, actor, actor.id, patch)
        return self._ok(request, user=self.users.public(user), frames=result.get("frames", 0))

    @api_route
    async def forget_face(self, request: web.Request) -> web.Response:
        """Delete a face template and its photo. Yours, or a teacher deleting a student's."""
        actor = await self._actor(request)
        target_id = request.match_info["id"]
        user = await asyncio.to_thread(
            self.users.update, actor, target_id, {"faceTemplate": None, "avatarPhoto": None}
        )
        self._avatar_path(target_id).unlink(missing_ok=True)
        return self._ok(request, user=self.users.public(user))

    @api_route
    async def avatar(self, request: web.Request) -> web.Response:
        """The small photo taken at enrolment. Local file, local origins only."""
        path = self._avatar_path(request.match_info["id"])
        if not path.exists():
            raise AccountError("not_found", "No photo for that account.")
        data = await asyncio.to_thread(path.read_bytes)
        return web.Response(
            body=data,
            content_type="image/jpeg",
            headers={"Cache-Control": "no-store", **_cors_headers(request)},
        )

    # ---- study session (camera on / off) -------------------------------------------------

    @api_route
    async def session_start(self, request: web.Request) -> web.Response:
        """Open the camera: the signed-in user is entering the study stage.

        The camera is deliberately closed during sign-in, sign-up and the
        teacher console (the "desk stage"), so the device LED is only on while
        somebody is actually studying.
        """
        # Deliberately not authenticated: the welcome screen needs the camera
        # to show a preview *before* anyone can sign in, because the face is
        # the sign-in. Local origins only, as everywhere else.
        if self.source is not None:
            await asyncio.to_thread(self.source.start)
        return self._ok(request, camera="starting")

    @api_route
    async def session_stop(self, request: web.Request) -> web.Response:
        """Release the camera: back to the desk stage, or signing out."""
        if self.source is not None:
            await asyncio.to_thread(self.source.stop)
        return self._ok(request, camera="stopped")

    # ---- modules (item 1) ------------------------------------------------------------

    @api_route
    async def list_modules(self, request: web.Request) -> web.Response:
        """A teacher sees every module and who is in it; a student sees theirs."""
        actor = await self._actor(request)
        if actor.is_teacher:
            overview = await asyncio.to_thread(self.modules.overview)
            users = await asyncio.to_thread(self.users.list_users)
            students = [self.users.public(u) for u in users if u.role == "student"]
            return self._ok(request, modules=overview, students=students)
        mine = await asyncio.to_thread(self.modules.for_student, actor.id)
        return self._ok(request, modules=mine)

    @api_route
    async def add_to_module(self, request: web.Request) -> web.Response:
        actor = await self._teacher(request)
        student = await asyncio.to_thread(self.users.require, request.match_info["id"])
        if student.role != "student":
            raise AccountError("forbidden", "Modules are given to students.")
        entry = await asyncio.to_thread(
            self.modules.add, actor, request.match_info["module"], student.id
        )
        return self._ok(request, enrolled=True, entry=entry)

    @api_route
    async def remove_from_module(self, request: web.Request) -> web.Response:
        actor = await self._teacher(request)
        await asyncio.to_thread(
            self.modules.remove, actor, request.match_info["module"], request.match_info["id"]
        )
        return self._ok(request, enrolled=False)

    @api_route
    async def submit_module_result(self, request: web.Request) -> web.Response:
        """A student hands in the quiz that ends a module."""
        actor = await self._actor(request)
        body = await self._body(request)
        result = await asyncio.to_thread(
            self.modules.record_result, actor, request.match_info["module"], body
        )
        return self._ok(request, result=result)

    # ---- the question bank ------------------------------------------------------------

    @api_route
    async def list_questions(self, request: web.Request) -> web.Response:
        """Questions teachers have written, optionally for one organ.

        The ready-made bank lives with the content in the frontend; this is only
        what the teachers here have added.
        """
        await self._actor(request)
        organ = request.query.get("organ") or None
        items = await asyncio.to_thread(self.questions.list_for, organ)
        return self._ok(request, questions=items)

    @api_route
    async def create_question(self, request: web.Request) -> web.Response:
        actor = await self._teacher(request)
        body = await self._body(request)
        item = await asyncio.to_thread(self.questions.create, actor, body)
        return self._ok(request, question=item)

    @api_route
    async def delete_question(self, request: web.Request) -> web.Response:
        actor = await self._teacher(request)
        item = await asyncio.to_thread(self.questions.delete, actor, request.match_info["id"])
        return self._ok(request, question=item)

    # ---- class view ----------------------------------------------------------------------

    @api_route
    async def class_view(self, request: web.Request) -> web.Response:
        """Teacher dashboard: every student with their progress and submissions.

        One call so the console renders in a single round trip.
        """
        await self._teacher(request)
        users = await asyncio.to_thread(self.users.list_users)
        students = [u for u in users if u.role == "student"]
        overview = await asyncio.to_thread(self.modules.overview)
        rows = []
        for student in students:
            profile = await asyncio.to_thread(self.profiles.get, student.id)
            rows.append(
                {
                    "user": self.users.public(student),
                    "progress": profile.get("progress", {}),
                    # One row per student: their modules, and the result of each.
                    "modules": {
                        module: entry[student.id]
                        for module, entry in overview.items()
                        if student.id in entry
                    },
                }
            )
        return self._ok(request, students=rows)
