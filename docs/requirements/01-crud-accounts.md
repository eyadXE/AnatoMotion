# Item 1 — CRUD content based on the context (2 marks)

> **What the brief asks:** *"CRUD Content based on the Context."*
>
> As the course explained it: users can be added and removed, there is a way in
> and a way to register, and there is a management screen backed by storage,
> which may be plain JSON files rather than a database.

**Status: built.** Backend 346 tests, frontend 105 unit tests, 18 Playwright
end-to-end tests.

---

## 1. The constraint that shaped everything

There is **no keyboard and no mouse anywhere in this app**. Not on the way in,
not in the teacher's screens. That is the hard constraint from SPEC §1.3, taken
literally.

So the usual shape of this item — a sign-up form, a username, a password, an
admin table — is not available. What replaced it:

| Usually | Here |
|---|---|
| Type a username and password | **Look at the camera.** Your face is the account |
| Choose a display name | The system issues one: **"Student 07"** |
| An admin edits a table of users | A teacher **dwells on a student's card** to give them a module, and dwells again to take it away |
| Compose an assignment from a form | A **module** is an organ with its material and its quiz already attached |

---

## 2. Getting in, with nothing to type

Three pointing steps, each one an ordinary dwell-or-pinch target:

```
   Welcome                Role                      Face
┌──────────────┐     ┌──────────────┐     ┌────────────────────┐
│  Sign in     │ ──► │  Student     │ ──► │  live preview      │
│  Sign up     │     │  Teacher     │     │  3 … 2 … 1 … scan  │
└──────────────┘     └──────────────┘     └────────────────────┘
```

**Sign up** creates the account from the face alone and issues the name:

```python
def create_by_face(self, role: str, template: list[float], avatar: str | None = None) -> User:
    """Create an account from a face reading alone.

    There is no password: the face *is* the credential. That is a real
    weakening compared with a hashed secret, and it is the price of a
    keyboard-free system - stated here so nobody has to infer it.
    """
```

**The name counts up within a role** and never reuses a label, because the class
list is the only place it is used:

```python
def _next_display_name(self, users: list[User], role: str) -> tuple[str, str]:
    """A generated name and username for a role, e.g. ("Student 07", "student07")."""
```

**The role is picked before the scan**, and it is not decoration: on sign-in it
narrows the search to that group, so there are fewer faces to be confused
between.

```python
enrolled = await asyncio.to_thread(self.users.face_templates, role)
match = identifier.match(result["embedding"], enrolled)
```

**One face, one account.** Without the check, one person would quietly
accumulate profiles and lose their own progress:

```python
if identifier.match(result["embedding"], enrolled) is not None:
    raise AccountError("conflict", "You already have an account. Choose Sign in instead.")
```

**If it does not recognise you, you try again.** There is no password to fall
back to — the team's decision — so the screen says what usually fixes it: more
light, no hat or sunglasses, about an arm's length away.

### The camera is open before anyone is signed in

That inverts the usual order, and it has to: the face *is* the sign-in, so the
welcome screen needs a preview before there is an account to authenticate with.
`/api/session/start` is therefore unauthenticated — but still local-origins
only, and a test asserts a foreign page gets **403**.

---

## 3. The CRUD, done by pointing

A **module** is one organ with everything that belongs to it: the 3D model, the
written material, and the question bank that ends it. *Brain lecture* means the
brain model, the brain parts and the brain questions.

| Letter | Where | Gesture |
|---|---|---|
| **C**reate | Welcome → Sign up | look at the camera |
| **R**ead | Teaching → Modules (who is in each); a student's *My modules* | point |
| **U**pdate | Teaching → Modules → dwell on a student | dwell |
| **D**elete | dwell again on the same student | dwell |

Three screens, all operated the same way as the rest of the app:

* **Teaching** — modules, class progress, start a lecture, sign out.
* **Modules** — pick a module, then the class as a grid of cards. Dwell adds,
  dwell removes, and the card says which it is: *"Has it — not taken the quiz
  yet"* or *"Not in this module"*. An air interface's worst failure is leaving
  you unsure whether anything happened.
* **Class progress** — one row per student, one chip per module: the score, the
  questions they looked stuck on (item 7), and where their attention went
  (item 8).

Two details that matter more than they look:

```python
def add(self, actor: User, module: str, student_id: str) -> dict[str, Any]:
    """Put a student in a module. Idempotent, so a double dwell is harmless."""
```

A dwell fires twice easily. And removal takes the result with it:

```python
def remove(self, actor: User, module: str, student_id: str) -> None:
    """Take a student out of a module.

    Their result goes with them. Keeping a score for a module somebody is
    no longer in would be a number nobody can explain.
    """
```

**"Based on the context"** is the role: a teacher sees Teaching, a student sees
their modules, and the server enforces it rather than the UI hiding a button —
a student calling `PUT /api/modules/heart/students/…` directly gets **403**,
and there is an end-to-end test that does exactly that.

---

## 4. Where the data lives

No database. Plain JSON under `backend/data/` (git-ignored — it is personal
data):

```
backend/data/
├── users.json        accounts: face template, role, issued name
├── modules.json      who is in which module, and their result
├── questions.json    questions a teacher wrote (optional extra)
└── profiles/<id>.json  settings, calibration, progress, attention
```

```jsonc
// users.json - no password anywhere, because there is nothing to type one with
[{ "id": "u_cf0349", "username": "teacher01", "name": "Teacher 01", "role": "teacher",
   "passwordHash": null, "passwordSalt": null,
   "faceTemplate": [0.031, -0.118, …],   // 128 numbers; never sent to a browser
   "faceEnrolledAt": 1766…, "avatarPhoto": "/api/users/u_cf0349/avatar" }]
```

```jsonc
// modules.json - the teacher's two operations, and what came back
{ "heart": { "u_7c3d": { "enrolledAt": 1766…, "by": "u_cf0349",
                         "result": { "score": 4, "total": 5, "confused": ["q3"],
                                     "durationS": 212, "attention": {…} } } } }
```

Writes are **atomic** (temp file, `fsync`, `os.replace`) under a per-file lock,
so a crash mid-write leaves the previous file intact rather than a truncated
one. Module ids are opaque strings — the organ ids the content layer already
uses — so the server keeps no second list of organs to fall out of step.

---

## 5. The API

| Method | Path | Who |
|---|---|---|
| `POST` | `/api/auth/face-signup` | public — `{role}`; issues the name |
| `POST` | `/api/auth/login-face` | public — `{role}`; searches that role only |
| `GET` | `/api/auth/me` | resumes a stored token on reload |
| `GET` | `/api/modules` | teacher: every module and who is in it · student: theirs |
| `PUT` `DELETE` | `/api/modules/{module}/students/{id}` | **teacher** |
| `POST` | `/api/modules/{module}/result` | the student, for a module that is theirs |
| `GET` | `/api/class` | **teacher** — the whole dashboard in one call |
| `GET` `POST` `DELETE` | `/api/users…` | teacher-only management |
| `POST` | `/api/session/start` · `/stop` | opens and releases the camera |

`UserStore.public()` is the only shape allowed to reach a browser, and a test
asserts its exact key set — so `faceTemplate` cannot leak by a later change.

---

## 6. What this costs, said plainly

* **No password means no second factor.** If the camera cannot see you, you
  cannot get in. The team chose retry-only over any fallback.
* **There is no liveness check** (also removed at the team's request), so a
  photograph held up to the camera will sign in. See
  [06-face-id.md §4](06-face-id.md).
* **Anyone can claim the teacher role**, because the access code that used to
  gate it needed a keyboard.

These are the right trade-offs for a single-machine classroom tool with no
sensitive data behind it. They would not be for anything else, and the report
says so rather than leaving a reader to notice.

---

## 7. How to test it

```bash
cd backend  && uv run pytest tests/test_accounts.py tests/test_api_accounts.py -v
cd frontend && npx playwright test accounts
```

The browser tests check what a browser can: **the welcome screen contains no
input fields at all**, signing up asks for a role and then fails in a way that
explains itself when there is no camera, a teacher gives and removes a module by
pointing and the card state follows, a student sees only the modules they were
given, and a student calling the teacher's endpoint directly is refused.

The backend tests cover the rest: names count up within a role, the same face
cannot make two accounts, a face account has no password to guess, a module
given twice keeps its original enrolment, removal takes the result, a result is
clamped to the questions asked, and a deleted student leaves every module.

## 8. Demo script (4 minutes)

1. Open the app. **The welcome screen has nothing to type.**
2. *Sign up* → *Teacher* → look at the camera → you are **Teacher 01**.
3. Sign out. Sign up again as a **Student** → you are **Student 01**.
4. Sign out, sign in as the teacher → **Teaching → Modules → Heart** → dwell on
   Student 01: *"Has it"*. Dwell again: *"Not in this module"*. Dwell once more
   to put it back.
5. Sign in as the student → **My modules** → open the Heart → study it → **Take
   the quiz**.
6. Back as the teacher → **Class progress** → their score, the questions they
   were stuck on, and where they looked.
