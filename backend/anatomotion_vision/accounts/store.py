"""User accounts: create, read, update, delete - with the role rules.

Storage layout (``backend/data/users.json``)::

    [ { "id": "u_1a2b3c", "username": "nour", "name": "Nour Adel",
        "role": "student", "avatarColor": "cardio",
        "passwordHash": "<hex>", "passwordSalt": "<hex>",
        "createdAt": 1766..., "lastSeenAt": 1766..., "createdBy": "u_teacher",
        "failedAttempts": 0, "lockedUntil": null,
        "faceEnrolledAt": null, "avatarPhoto": null }, ... ]

**Password hashing.** Passwords are never stored. We keep
``scrypt(password, salt)`` with a fresh 16-byte random salt per user. scrypt is
deliberately slow and memory-hard, so guessing the hash back is expensive even
if someone copies ``users.json``. Verification re-runs scrypt on the candidate
password and compares with :func:`hmac.compare_digest`, which takes the same
time whether the first byte or the last byte differs - so an attacker learns
nothing from timing.

**Lockout.** Five wrong passwords lock an account for 60 s (configurable). The
counter lives on the user record, so it survives a restart.

**Role rules** (the "context" half of "CRUD content based on the context"):

===============  ==========================================  ====================
Actor            May create                                  May update / delete
===============  ==========================================  ====================
nobody (signup)  a student, or a teacher with the right code  itself, after login
student          -                                           itself only
teacher          students                                     itself + any student
===============  ==========================================  ====================

A teacher can never touch another teacher's account. That is what removes the
need for an admin role, and with it the "who deletes the last admin?" problem.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .errors import AccountError
from .jsonfile import lock_for, read_json, write_json

ROLES = ("student", "teacher")

# scrypt cost. 128 * N * r bytes of memory = 16 MiB at these settings: slow
# enough to make guessing painful, fast enough that a login feels instant.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32, "maxmem": 64 * 1024 * 1024}

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,19}$")
NAME_RE = re.compile(r"^[^\W\d_][\w .'-]{1,39}$", re.UNICODE)

AVATAR_COLORS = ("cardio", "nervous", "resp", "digest", "urinary", "musculo")


@dataclass
class User:
    id: str
    username: str
    name: str
    role: str
    #: Both None on a face-only account (Phase IV: there is no keyboard, so
    #: there is nothing to type a password with).
    passwordHash: str | None
    passwordSalt: str | None
    createdAt: float
    avatarColor: str = "cardio"
    lastSeenAt: float | None = None
    createdBy: str | None = None
    failedAttempts: int = 0
    lockedUntil: float | None = None
    faceEnrolledAt: float | None = None
    #: 128-number SFace embedding (Phase IV item 6). Never leaves this package:
    #: it is a credential, and `public()` has no key for it.
    faceTemplate: list[float] | None = None
    avatarPhoto: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_teacher(self) -> bool:
        return self.role == "teacher"


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Return ``(hash_hex, salt_hex)`` for `password`, making a salt if needed."""
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return digest.hex(), salt_hex


def verify_password(password: str, hash_hex: str, salt_hex: str) -> bool:
    """Constant-time check of `password` against a stored hash."""
    try:
        candidate, _ = hash_password(password, salt_hex)
    except ValueError:
        return False
    return hmac.compare_digest(candidate, hash_hex)


def normalize_username(raw: str) -> str:
    return unicodedata.normalize("NFKC", str(raw)).strip().lower()


class UserStore:
    """CRUD over ``users.json``, with the role rules applied."""

    def __init__(
        self,
        path: Path,
        *,
        teacher_code: str | None = None,
        max_attempts: int = 5,
        lock_s: float = 60.0,
        min_password: int = 4,
    ) -> None:
        self.path = Path(path)
        self.teacher_code = teacher_code
        self.max_attempts = max_attempts
        self.lock_s = lock_s
        self.min_password = min_password
        self._lock = lock_for(self.path)

    # ---- persistence ---------------------------------------------------

    def _load(self) -> list[User]:
        raw = read_json(self.path, [])
        users: list[User] = []
        if not isinstance(raw, list):
            return users
        for item in raw:
            if not isinstance(item, dict) or "id" not in item:
                continue
            known = {f for f in User.__dataclass_fields__ if f != "extra"}
            fields = {k: v for k, v in item.items() if k in known}
            fields["extra"] = {k: v for k, v in item.items() if k not in known}
            try:
                users.append(User(**fields))
            except TypeError:
                continue
        return users

    def _save(self, users: list[User]) -> None:
        rows = []
        for u in users:
            row = asdict(u)
            row.pop("extra", None)
            row.update(u.extra)
            rows.append(row)
        write_json(self.path, rows)

    # ---- reads ----------------------------------------------------------

    def get(self, user_id: str) -> User | None:
        with self._lock:
            return next((u for u in self._load() if u.id == user_id), None)

    def require(self, user_id: str) -> User:
        user = self.get(user_id)
        if user is None:
            raise AccountError("not_found", "No such user.")
        return user

    def face_templates(self, role: str | None = None) -> dict[str, list[float]]:
        """Enrolled faces, optionally only for one role (item 6).

        Signing in asks for the role first, which narrows the search: fewer
        candidates means fewer ways to be mistaken for someone else, and it
        keeps a large class from slowing the match down.
        """
        with self._lock:
            return {
                u.id: u.faceTemplate
                for u in self._load()
                if u.faceTemplate and (role is None or u.role == role)
            }

    # ---- face-only accounts (Phase IV: no keyboard anywhere) -------------

    def _next_display_name(self, users: list[User], role: str) -> tuple[str, str]:
        """A generated name and username for a role, e.g. ("Student 07", "student07").

        Nobody can type a name, so the system issues one. Numbering continues
        past deleted accounts, so two people never share a label in a class
        list - which is the only place the name is actually used.
        """
        label = role.capitalize()
        taken = {u.username for u in users}
        highest = 0
        for u in users:
            if u.role == role and u.name.startswith(label + " "):
                suffix = u.name[len(label) + 1 :]
                if suffix.isdigit():
                    highest = max(highest, int(suffix))
        n = highest + 1
        while f"{role}{n:02d}" in taken:
            n += 1
        return f"{label} {n:02d}", f"{role}{n:02d}"

    def create_by_face(self, role: str, template: list[float], avatar: str | None = None) -> User:
        """Create an account from a face reading alone.

        There is no password: the face *is* the credential. That is a real
        weakening compared with a hashed secret, and it is the price of a
        keyboard-free system - stated here so nobody has to infer it.
        """
        if role not in ROLES:
            raise AccountError("invalid", f"Role must be one of {', '.join(ROLES)}.")
        if not template or len(template) < 32:
            raise AccountError("invalid", "That face reading is not usable.")
        with self._lock:
            users = self._load()
            name, username = self._next_display_name(users, role)
            user = User(
                id=f"u_{secrets.token_hex(3)}",
                username=username,
                name=name,
                role=role,
                passwordHash=None,
                passwordSalt=None,
                createdAt=time.time(),
                avatarColor=AVATAR_COLORS[len(users) % len(AVATAR_COLORS)],
                faceTemplate=[float(v) for v in template],
                faceEnrolledAt=time.time(),
                avatarPhoto=avatar,
            )
            users.append(user)
            self._save(users)
            return user

    def by_username(self, username: str) -> User | None:
        name = normalize_username(username)
        with self._lock:
            return next((u for u in self._load() if u.username == name), None)

    def list_users(self) -> list[User]:
        with self._lock:
            return sorted(self._load(), key=lambda u: (u.role != "teacher", u.name.lower()))

    def count(self) -> int:
        with self._lock:
            return len(self._load())

    @staticmethod
    def public(user: User) -> dict[str, Any]:
        """The only shape that may be sent to a browser: no hash, no salt."""
        return {
            "id": user.id,
            "username": user.username,
            "name": user.name,
            "role": user.role,
            "avatarColor": user.avatarColor,
            "avatarPhoto": user.avatarPhoto,
            "createdAt": user.createdAt,
            "lastSeenAt": user.lastSeenAt,
            "createdBy": user.createdBy,
            "faceEnrolled": user.faceEnrolledAt is not None,
            "locked": bool(user.lockedUntil and user.lockedUntil > time.time()),
        }

    # ---- validation -------------------------------------------------------

    def _check_new(self, users: list[User], username: str, name: str, password: str, role: str) -> None:
        if role not in ROLES:
            raise AccountError("invalid", f"Role must be one of {', '.join(ROLES)}.")
        if not USERNAME_RE.match(username):
            raise AccountError(
                "invalid", "Username must be 3-20 characters: letters, digits, dot, dash or underscore."
            )
        if not NAME_RE.match(name.strip()):
            raise AccountError("invalid", "Please enter a full name of 2-40 letters.")
        if len(password) < self.min_password:
            raise AccountError("invalid", f"Password must be at least {self.min_password} characters.")
        if any(u.username == username for u in users):
            raise AccountError("conflict", "That username is already taken.")

    # ---- create -----------------------------------------------------------

    def signup(
        self,
        username: str,
        name: str,
        password: str,
        role: str = "student",
        teacher_code: str | None = None,
    ) -> User:
        """Self sign-up from the sign-up screen.

        Claiming ``role="teacher"`` requires the access code from
        ``config/default.yaml``. Without the gate any student could grant
        themselves the class roster.
        """
        if role == "teacher" and self.teacher_code:
            if (teacher_code or "").strip() != self.teacher_code:
                raise AccountError("forbidden", "That teacher access code is not right.")
        return self._insert(username, name, password, role, created_by=None)

    def create_by_teacher(self, actor: User, username: str, name: str, password: str, role: str = "student") -> User:
        """Teacher adds an account from the console. Students only."""
        if not actor.is_teacher:
            raise AccountError("forbidden", "Only a teacher can add accounts.")
        if role != "student":
            raise AccountError("forbidden", "A teacher can only add student accounts.")
        return self._insert(username, name, password, role, created_by=actor.id)

    def _insert(self, username: str, name: str, password: str, role: str, created_by: str | None) -> User:
        username = normalize_username(username)
        name = str(name).strip()
        with self._lock:
            users = self._load()
            self._check_new(users, username, name, password, role)
            digest, salt = hash_password(password)
            user = User(
                id=f"u_{secrets.token_hex(3)}",
                username=username,
                name=name,
                role=role,
                passwordHash=digest,
                passwordSalt=salt,
                createdAt=time.time(),
                avatarColor=AVATAR_COLORS[len(users) % len(AVATAR_COLORS)],
                createdBy=created_by,
            )
            users.append(user)
            self._save(users)
            return user

    # ---- authenticate ------------------------------------------------------

    def authenticate(self, username: str, password: str) -> User:
        """Check a password, counting failures and honouring the lockout."""
        name = normalize_username(username)
        with self._lock:
            users = self._load()
            user = next((u for u in users if u.username == name), None)
            if user is None:
                # Same error as a wrong password, so the form can't be used to
                # discover which usernames exist.
                raise AccountError("auth", "Username or password is not right.")
            now = time.time()
            if user.lockedUntil and user.lockedUntil > now:
                wait = int(user.lockedUntil - now) + 1
                raise AccountError("locked", f"Too many attempts. Try again in {wait} s.")
            if not user.passwordHash or not user.passwordSalt:
                # A face-only account has no password to check.
                raise AccountError("auth", "This account signs in with a face.")
            if not verify_password(password, user.passwordHash, user.passwordSalt):
                user.failedAttempts += 1
                if user.failedAttempts >= self.max_attempts:
                    user.lockedUntil = now + self.lock_s
                    user.failedAttempts = 0
                    self._save(users)
                    raise AccountError("locked", f"Too many attempts. Try again in {int(self.lock_s)} s.")
                self._save(users)
                raise AccountError("auth", "Username or password is not right.")
            user.failedAttempts = 0
            user.lockedUntil = None
            user.lastSeenAt = now
            self._save(users)
            return user

    def touch(self, user_id: str) -> None:
        with self._lock:
            users = self._load()
            for u in users:
                if u.id == user_id:
                    u.lastSeenAt = time.time()
                    self._save(users)
                    return

    # ---- update / delete ----------------------------------------------------

    def _may_manage(self, actor: User, target: User) -> bool:
        """True when `actor` may edit or remove `target`."""
        if actor.id == target.id:
            return True  # always your own account
        return actor.is_teacher and target.role == "student"

    def update(self, actor: User, user_id: str, patch: dict[str, Any]) -> User:
        """Update name, password, avatar colour, face data or (teacher only) role."""
        with self._lock:
            users = self._load()
            target = next((u for u in users if u.id == user_id), None)
            if target is None:
                raise AccountError("not_found", "No such user.")
            if not self._may_manage(actor, target):
                raise AccountError("forbidden", "You cannot change this account.")

            if "name" in patch:
                name = str(patch["name"]).strip()
                if not NAME_RE.match(name):
                    raise AccountError("invalid", "Please enter a full name of 2-40 letters.")
                target.name = name
            if "password" in patch:
                password = str(patch["password"])
                if len(password) < self.min_password:
                    raise AccountError("invalid", f"Password must be at least {self.min_password} characters.")
                target.passwordHash, target.passwordSalt = hash_password(password)
                target.failedAttempts = 0
                target.lockedUntil = None
            if "avatarColor" in patch:
                color = str(patch["avatarColor"])
                if color not in AVATAR_COLORS:
                    raise AccountError("invalid", "Unknown avatar colour.")
                target.avatarColor = color
            if "role" in patch:
                role = str(patch["role"])
                if not actor.is_teacher or actor.id == target.id:
                    # Nobody promotes themselves, and students promote nobody.
                    raise AccountError("forbidden", "You cannot change this role.")
                if role not in ROLES:
                    raise AccountError("invalid", "Unknown role.")
                target.role = role
            if "faceEnrolledAt" in patch:
                value = patch["faceEnrolledAt"]
                target.faceEnrolledAt = None if value is None else float(value)
            if "faceTemplate" in patch:
                value = patch["faceTemplate"]
                if value is None:
                    target.faceTemplate = None
                    target.faceEnrolledAt = None
                else:
                    template = [float(v) for v in value]
                    if len(template) < 32:
                        raise AccountError("invalid", "That face reading is not usable.")
                    target.faceTemplate = template
                    target.faceEnrolledAt = time.time()
            if "avatarPhoto" in patch:
                value = patch["avatarPhoto"]
                target.avatarPhoto = None if value is None else str(value)
            if "unlock" in patch and patch["unlock"]:
                target.failedAttempts = 0
                target.lockedUntil = None

            self._save(users)
            return target

    def delete(self, actor: User, user_id: str) -> User:
        """Remove an account. Teachers may remove students; anyone may remove their own."""
        with self._lock:
            users = self._load()
            target = next((u for u in users if u.id == user_id), None)
            if target is None:
                raise AccountError("not_found", "No such user.")
            if not self._may_manage(actor, target):
                raise AccountError("forbidden", "You cannot remove this account.")
            if target.is_teacher and actor.id != target.id:
                raise AccountError("forbidden", "A teacher cannot remove another teacher.")
            self._save([u for u in users if u.id != user_id])
            return target
