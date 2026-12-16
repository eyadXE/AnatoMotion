# Item 1 — CRUD content based on the context (2 marks)

> **What the brief asks:** *"CRUD Content based on the Context."* In our reading
> (confirmed with the course): users can be added and removed, there is a login
> and a sign-up page, and there is a management page backed by storage — which
> may be plain JSON files rather than a database.

**Status: built.** Backend 130 tests, frontend 52 unit tests, 7 Playwright
end-to-end tests, all green.

---

## 1. What it does

The app has two roles, and **what you can create, read, update and delete
depends on which one signed in** — that dependence *is* the "based on the
context" part of the item.

| | Student | Teacher |
|---|---|---|
| Study organs, viewer, info, tutorial | ✅ | ✅ |
| Own name, password, settings, calibration | CRUD own | CRUD own |
| **Other people's accounts** | — | **Create / read / update / delete students** |
| **Assignments and quizzes** | reads theirs | **creates / updates / deletes** |
| **Class progress** | own only | **whole class** |

A teacher can never touch another teacher's account. That rule is what lets us
drop the idea of an "admin" role altogether, and with it the awkward question of
who may delete the last admin.

### The four letters, and where you see each one

| Letter | Where | File |
|---|---|---|
| **C**reate | Sign-up page; teacher console → *Add student*; *Assign to class* | [`SignUpScreen.tsx`](../../frontend/src/features/signup/SignUpScreen.tsx), [`StudentsTab.tsx`](../../frontend/src/features/console/StudentsTab.tsx), [`AssignmentsTab.tsx`](../../frontend/src/features/console/AssignmentsTab.tsx) |
| **R**ead | Sign in; the roster; *Class progress*; a student's home screen | [`SignInScreen.tsx`](../../frontend/src/features/signin/SignInScreen.tsx), [`ClassTab.tsx`](../../frontend/src/features/console/ClassTab.tsx), [`HomeScreen.tsx`](../../frontend/src/features/home/HomeScreen.tsx) |
| **U**pdate | *Edit* a student (rename, reset password, unlock); your own settings | [`StudentsTab.tsx`](../../frontend/src/features/console/StudentsTab.tsx), [`profileSync.ts`](../../frontend/src/core/profileSync.ts) |
| **D**elete | *Remove* a student (two-step confirm); remove an assignment | [`StudentsTab.tsx`](../../frontend/src/features/console/StudentsTab.tsx) |

---

## 2. The design decision that made this possible

The project has a hard constraint: **no keyboard, mouse or touch as the primary
input** (SPEC §1.3). A login page normally means typing. The rule that resolves
it:

> **The keyboard belongs to the desk stage — sign in, sign up, and the teacher
> console. The camera belongs to the study stage — everything a student does
> with the anatomy. The vision service does not run until the study stage
> starts.**

This is better than a loophole. The camera physically turns on only *after* you
identify yourself, which is a privacy property we can demonstrate, and the
gesture vocabulary of SPEC §4 — the part Phase I was graded on — stays
completely untouched.

```
╔══ DESK STAGE ═══════════════ keyboard + mouse ON · camera OFF ══╗
║   Sign in ⇄ Sign up                                             ║
║      ├─ teacher ─► Teacher console ──────┐                      ║
║      │              Students │ Assignments │ Class progress     ║
║      └─ student ──────────────────────────┤ "Start lecture"     ║
╚═══════════════════════════════════════════╪═════════════════════╝
                                            ▼  camera opens here
╔══ STUDY STAGE ═══════════ pen + gestures ONLY · keyboard OFF ═══╗
║   S0 Boot → S1 Calibration* → S6 Tutorial* → S2 Home → ...      ║
║   Sign out → camera released → back to the desk stage           ║
╚═════════════════════════════════════════════════════════════════╝
                           (*first run for this user)
```

The switch itself is one effect in [`App.tsx`](../../frontend/src/App.tsx):

```tsx
useEffect(() => {
  document.documentElement.dataset.stage = desk ? 'desk' : 'study';
  if (desk) {
    stopInput();              // disconnect pen/gesture adapters
    void stopStudySession();  // POST /api/session/stop  → camera released
  } else {
    void startStudySession(); // POST /api/session/start → camera opens
    startInput();
  }
}, [desk]);
```

`stopInput()` matters more than it looks: the dev mouse simulator listens for
key presses globally, so leaving it connected would turn typing a username into
gestures.

And because "the keyboard does nothing here" should be *visible*, not merely
true, the study stage swallows key presses and says so:

```tsx
const onKey = (ev: KeyboardEvent) => {
  if (ev.ctrlKey || ev.metaKey || ev.altKey || ALLOWED_KEYS.has(ev.key)) return;
  ev.preventDefault();
  if (!warned.current) {
    warned.current = true;
    showToast('The keyboard is off here — point with the pen and gesture with your other hand.');
  }
};
```

---

## 3. Where the data lives

No database. Three kinds of JSON file under `backend/data/` (git-ignored, since
it is personal data):

```
backend/data/
├── users.json              all accounts
├── assignments.json        study lists + quizzes + submissions
└── profiles/
    ├── u_cf0349.json       one per user: settings, calibration, progress
    └── u_a3fead.json
```

```jsonc
// users.json — note there is no password anywhere, only a hash and its salt
[{ "id": "u_cf0349", "username": "hani", "name": "Hani Mansour", "role": "teacher",
   "avatarColor": "cardio",
   "passwordHash": "9f3c…", "passwordSalt": "a71b…",
   "createdAt": 1797462844.12, "lastSeenAt": 1797462847.95, "createdBy": null,
   "failedAttempts": 0, "lockedUntil": null,
   "faceEnrolledAt": null, "avatarPhoto": null }]
```

```jsonc
// profiles/u_cf0349.json — this is what makes the app *theirs*
{ "settings": { "dwell": "slow", "textSize": "large", … },
  "calibration": { "box": [0.21, 0.18, 0.79, 0.83], "gaze": null },
  "progress": { "lastOrgan": "heart", "tutorialDone": true,
                "partsViewed": ["heart/mitral_valve"], "sessions": 3 },
  "notebook": {} }
```

Calibration being per user is not bookkeeping: the interaction box depends on
how far that person's arm reaches, so sharing one box between two students who
use the same laptop was always wrong.

---

## 4. The algorithms

### 4.1 Password storage — scrypt with a per-user salt

Passwords are never stored. We store `scrypt(password, salt)` and compare
hashes. [`accounts/store.py`](../../backend/anatomotion_vision/accounts/store.py):

```python
# 128 * N * r bytes of memory = 16 MiB at these settings: slow enough to make
# guessing painful, fast enough that a login feels instant.
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32, "maxmem": 64 * 1024 * 1024}

def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), **_SCRYPT)
    return digest.hex(), salt_hex

def verify_password(password: str, hash_hex: str, salt_hex: str) -> bool:
    candidate, _ = hash_password(password, salt_hex)
    return hmac.compare_digest(candidate, hash_hex)
```

Three deliberate choices:

1. **scrypt, not a plain hash.** It is *memory-hard*: each guess needs 16 MiB of
   RAM, so an attacker cannot test millions of passwords per second on a GPU.
2. **A fresh random salt per user.** Two people with the same password get
   different hashes, so one cracked hash tells you nothing about the other, and
   precomputed "rainbow" tables are useless.
3. **`hmac.compare_digest`, not `==`.** It takes the same time whether the first
   byte or the last byte differs, so an attacker learns nothing from timing.

Because scrypt deliberately takes 60–100 ms, every call runs off the event loop
([`http_api.py`](../../backend/anatomotion_vision/transport/http_api.py)), or
the 30 Hz camera broadcast would stutter during a login:

```python
user = await asyncio.to_thread(self.users.authenticate, username, password)
```

### 4.2 Lockout, and not leaking which usernames exist

```python
if user is None:
    # Same error as a wrong password, so the form can't be used to
    # discover which usernames exist.
    raise AccountError("auth", "Username or password is not right.")
if user.lockedUntil and user.lockedUntil > now:
    raise AccountError("locked", f"Try again in {wait} s.")
if not verify_password(password, user.passwordHash, user.passwordSalt):
    user.failedAttempts += 1
    if user.failedAttempts >= self.max_attempts:
        user.lockedUntil = now + self.lock_s
        ...
```

Five wrong attempts lock the account for 60 s. The counter lives on the user
record, so restarting the service does not reset it.

### 4.3 Crash-safe writes

Account files must not be destroyed by a crash mid-write.
[`accounts/jsonfile.py`](../../backend/anatomotion_vision/accounts/jsonfile.py):

```python
def write_json(path: Path, data: Any) -> None:
    """Replace `path` with `data`, atomically."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
```

Write to a temporary file, force it to disk, then `os.replace` it over the real
name. `os.replace` is atomic on Linux: a reader sees either the whole old file
or the whole new one, never a half-written one. A process-wide lock registry
(`lock_for(path)`) hands out the same lock for the same file, so the HTTP
handler threads cannot interleave a read-modify-write.

### 4.4 The role rules, in one place

```python
def _may_manage(self, actor: User, target: User) -> bool:
    """True when `actor` may edit or remove `target`."""
    if actor.id == target.id:
        return True                                   # always your own account
    return actor.is_teacher and target.role == "student"
```

Everything else builds on that one predicate: a teacher may add only students,
may never remove another teacher, and nobody can promote themselves. Fifteen
tests in [`test_accounts.py`](../../backend/tests/test_accounts.py) pin those
rules, and the API tests prove the server refuses them too — the hidden button
is not the security boundary.

### 4.5 Quizzes that write themselves

Building a five-question quiz is five ticks, not five forms.
[`core/quiz.ts`](../../frontend/src/core/quiz.ts) turns the parts a teacher
ticks into questions:

```ts
const pointQs = selected.map((part) => ({
  id: `point-${part.id}`, type: 'point',
  prompt: `Point at the ${part.name.toLowerCase()}`,
  partId: part.id,
}));

for (const part of selected) {
  const distractors = shuffle(pool.filter((p) => p.id !== part.id).map((p) => p.name), rand).slice(0, 3);
  const options = shuffle([part.name, ...distractors], rand);
  choiceQs.push({
    type: 'choice',
    prompt: `Which structure is this? "${firstSentence(part.overview)}"`,
    options, answer: options.indexOf(part.name),
  });
}
```

Only two question types exist, and **both are answerable by pointing**, which is
what keeps the study stage free of a keyboard:

* `point` — "Point at the mitral valve": the student points at the 3D model.
* `choice` — four large buttons; `answer` indexes the right one.

Generation is **deterministic**. The shuffle uses a *mulberry32* pseudo-random
generator seeded from the organ id and the sorted part ids:

```ts
function seeded(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
```

Same organ + same ticked parts → same questions, same options, same order,
every time and on every machine. That matters for the Phase IV experiments:
every participant must see an identical quiz, or the comparison is worthless.

---

## 5. The HTTP API

All of it refuses any page that is not served from this machine
([`transport/origins.py`](../../backend/anatomotion_vision/transport/origins.py)),
so no website open in another tab can reach your accounts.

| Method | Path | Who |
|---|---|---|
| `POST` | `/api/auth/signup` | public — teacher role needs the access code |
| `POST` | `/api/auth/login` | public |
| `POST` | `/api/auth/logout` | signed in |
| `GET` | `/api/auth/me` | signed in — resumes a stored token on reload |
| `GET` `POST` | `/api/users` | **teacher** — roster / add a student |
| `PATCH` `DELETE` | `/api/users/{id}` | self, or teacher → student |
| `GET` `PUT` | `/api/users/{id}/profile` | self; a teacher may read a student's |
| `GET` `POST` | `/api/assignments` | read (role-dependent) / **teacher** creates |
| `PATCH` `DELETE` | `/api/assignments/{id}` | **the teacher who made it** |
| `POST` | `/api/assignments/{id}/submit` | the student it was given to |
| `GET` | `/api/class` | **teacher** — one call builds the whole dashboard |
| `POST` | `/api/session/start` · `/stop` | signed in — opens / releases the camera |

A student's view of an assignment is **trimmed** server-side — they never
receive the list of other students or anyone else's submission:

```python
out.append({
    "id": a["id"], "title": a.get("title"), "organ": a.get("organ"),
    "parts": a.get("parts", []), "quiz": a.get("quiz", []),
    "dueAt": a.get("dueAt"), "submission": mine,   # only their own
})
```

Likewise `UserStore.public()` is the only shape allowed to reach a browser, and
a test asserts its exact key set, so a future field cannot leak a hash by
accident.

---

## 6. Context in action: the home screen changes by role

[`HomeScreen.tsx`](../../frontend/src/features/home/HomeScreen.tsx) is the
cheapest, most visible piece of context awareness in the app:

```tsx
// Soonest-due assignment that has not been handed in yet.
const todo = assignments.find((a) => !a.submission);
```

* a **student with work due** sees that assignment as the first, primary button
  (*"Heart valves — assigned work · Heart · 2 structures · due tomorrow"*), and
  "Continue: Liver" drops away;
* a **student with nothing due** sees "Continue: *last organ*", as before;
* a **teacher** sees the way back to their console.

Hick's law still holds: four main items, whoever is signed in.

---

## 7. Demo accounts

On first start, with `users.json` absent,
[`accounts/seed.py`](../../backend/anatomotion_vision/accounts/seed.py) creates
one teacher, five students (the five the experiment needs) and a ready-made
assignment — two students have already "submitted", so the class view is not
empty the first time you open it.

| Role | Username | Password |
|---|---|---|
| Teacher | `hani` | `teach123` |
| Student | `nour` `omar` `salma` `karim` `laila` | `study123` |

Teacher access code for new teacher sign-ups: `TEACH-2026`
(`accounts.teacher_code` in `backend/config/default.yaml`).

To start over, delete `backend/data/` and restart the service.

---

## 8. How to test it

```bash
cd backend  && uv run pytest tests/test_accounts.py tests/test_api_accounts.py -v
cd frontend && npm test            # quiz generation, auth store, stage rules
cd frontend && npm run test:e2e    # the whole loop in a real browser
```

`e2e/accounts.spec.ts` walks the scenario end to end: the teacher signs in, adds
a student, renames them, assigns the heart valves with an auto-written quiz,
reads the class view, removes the student — then a student signs in and finds
that assignment first on their home screen, cannot reach the console (the API
returns **403** even when called directly), and discovers the keyboard does
nothing.

## 9. Demo script (5 minutes)

1. Start: `scripts/dev.sh --dev`, open <http://127.0.0.1:5173>. **The sign-in
   screen says the camera is off.**
2. Sign in as `hani` / `teach123` → the **teacher console** opens.
3. *Students* → add "Test Student" → rename them → remove them (two-step).
4. *Assignments* → organ **Heart** → tick *mitral valve* and *aortic valve* →
   watch the **quiz preview write itself** → *Assign to class*.
5. *Class progress* → scores, time spent, who has handed in.
6. *Sign out* → sign in as `nour` / `study123` → **the assignment is the first
   thing on her home screen, with "due tomorrow"** — and the camera has now
   opened.
7. Press any key → *"The keyboard is off here."*

---

## 10. What later items build on this

* **Item 2 (context awareness)** — role, assignment and due date are the first
  three context signals; the profile is where adaptive state lives.
* **Item 6 (face identification)** — becomes a second way to sign in to these
  same accounts.
* **Items 7–8 (expression, gaze)** — extend the class view with "struggled on
  Q3" and "where attention went", from the same `/api/class` call.
* **Items 9–10 (experiments, ANOVA)** — every log event now carries a real
  `userId` and `role`, so per-subject grouping needs no hand-editing.
