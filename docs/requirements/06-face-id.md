# Item 6 — Capture user ID with face identification (1 mark)

> **What the brief asks:** *"Capture user ID using Face Identification."*

**Status: built.** 20 backend unit tests + 9 HTTP tests, all green.

---

> **Since this was written** the password form was removed: the face is the only
> way in, and the role is chosen first. See [01-crud-accounts.md](01-crud-accounts.md).
> Passwords below survive only for the browser tests, which have no camera.

## 1. What it does

Instead of typing a username and password, you look at the camera and the app
knows who you are, then loads **your** account — your settings, your
calibration, your assignments.

The strongest case for it is in the scenario: Dr. Hani is at the front of a
lecture hall with the laptop **projected on a big screen**. Typing a password
there means 200 students watching him type it. He clicks *Sign in with your
face*, the camera looks at him for a second, and he is in.

**It is never the only way in.** The password form is right there, so a dark
room, a bad angle or a camera that will not open cannot lock anybody out.

---

## 2. How it works

Two small models that **ship inside OpenCV** — no new Python dependency, and
nothing goes online:

```
frame ──► YuNet ──► the largest face ──► SFace ──► 128 numbers ──► compare
          (detect)   + 5 keypoints       (embed)   (an embedding)   with the
                                                                    enrolled
```

1. **YuNet** finds faces and five keypoints (eyes, nose, mouth corners). The
   **largest** face is used, not the first: in a lecture room, the person at the
   laptop is the one filling the frame.
2. **SFace** aligns that face from the keypoints and turns it into a **128-number
   embedding**.
3. Two faces are the same person when the **cosine similarity** of their
   embeddings clears a threshold. OpenCV's published figure for SFace is
   **0.363**, which is the default here.

```python
def cosine_similarity(a, b) -> float:
    """1.0 means identical direction, 0.0 unrelated."""
    na, nb = np.linalg.norm(va), np.linalg.norm(vb)
    return float(np.dot(va, vb) / (na * nb))
```

Cosine, not Euclidean distance: it compares *direction*, so it is unaffected by
the overall magnitude of the embedding — which varies with lighting.

**Enrolment averages several frames**, because a single one may catch a blink or
an odd angle:

```python
@staticmethod
def average(embeddings: list[list[float]]) -> list[float]:
    mean = np.asarray(embeddings, dtype=np.float32).mean(axis=0)
    return [float(v) for v in (mean / np.linalg.norm(mean))]
```

**Matching returns nobody when nobody is close enough**, which is the right
answer for a stranger — and the reason the password never goes away:

```python
if best_id is None or best_score < self.threshold:
    return None
```

---

## 3. The camera, and when it is allowed to open

Sign-in happens in the **desk stage**, where the camera is deliberately closed
(item 1). So *Sign in with your face* opens the camera for a couple of seconds
and then releases it:

```python
started_here = not self.camera.running
if started_here:
    self.camera.start()
...
finally:
    if started_here:
        self.camera.stop()
```

The camera still never runs silently: you ask for it, it opens, it closes.

---

## 4. No liveness check — stated, not hidden

A blink test was built and then **removed at the team's request**: it got in
the way of signing in, which is the thing it was protecting.

The consequence is straightforward and belongs in the report rather than in a
footnote: **a photograph held up to the camera will sign in.** Face recognition
here is a convenience that saves typing a password — and since there is no
password at all, it is the whole front door. For a single-machine classroom
tool with no sensitive data behind it, the team judged the trade worth making.

There is a test asserting that a photograph *does* get in, so the limitation is
recorded in the suite rather than discovered during a demo.

## 5. Privacy

| | |
|---|---|
| **What is stored** | 128 numbers per enrolled user, on their account record. An embedding **cannot be turned back into a photograph** — it is a point in a 128-dimensional space, not a compressed image. |
| **The photo** | A 160×160 avatar is saved as well, because the team chose to show faces in the class list. It lives in `backend/data/avatars/`, is served only to local pages, and is deleted with the account. |
| **Where it goes** | Nowhere. Everything stays on the machine; `backend/data/` is git-ignored. |
| **Consent** | Opt-in, from Settings, with the copy on screen stating what is kept before you agree. |
| **Deletion** | *Settings → Delete face data* removes the template and the photo. Deleting the account removes both too. |
| **Exposure** | `UserStore.public()` has **no key** for `faceTemplate`, and a test asserts its exact key set, so a future change cannot leak it by accident. |

---

## 6. Code map

| File | What |
|---|---|
| `perception/face/identify.py` | YuNet + SFace, similarity, averaging, matching, the blink check |
| `pipeline.py` → `capture_face()` | opens the camera if needed, embeds a few frames, crops an avatar, closes it again |
| `transport/http_api.py` | `POST /api/auth/login-face`, `POST`/`DELETE /api/users/{id}/face`, `GET /api/users/{id}/avatar` |
| `accounts/store.py` | `faceTemplate` on the record, kept out of `public()`; `face_templates()` for matching |
| `features/signin/SignInScreen.tsx` | the *Sign in with your face* button and the privacy note |
| `features/settings/SettingsScreen.tsx` | opt-in enrolment and deletion |

---

## 7. How to test it

```bash
cd backend && uv run pytest tests/test_face_id.py tests/test_api_accounts.py -v
```

The parts that decide *who you are* are tested in full with embeddings:
identical embeddings match; similarity ignores scale; two different people fall
below the threshold while the same person on another day stays above it;
averaging enrolment frames gives a unit template that matches better than any
single frame; the right person is picked out of a class of five; **a stranger is
matched to nobody**; and a tightened threshold rejects even a good match.

Over HTTP: enrol then sign in with the face alone; a stranger is told to use
their password; **a photograph is refused because it does not blink**; no face in
front of the camera says so; the password still works afterwards; you cannot
enrol somebody else's face; the avatar is served and then removed with the face;
and deleting the account deletes the face data with it.

The models are loaded for real in these tests (an empty frame and a noise frame
must contain no face). End-to-end identification of an actual person needs a
real camera and a real face, which no test here can fake.

## 8. Demo script

1. Sign in with `nour` / `study123`, go to **Settings → Face sign-in → Set up**.
   Look at the camera. "Face sign-in is on. Your password still works."
2. Sign out. On the sign-in screen press **◉ Sign in with your face** and blink.
   You are in, as Nour, with her settings and her assignment.
3. Ask someone else to try: *"Face not recognised. Sign in with your password."*
4. Hold up a photo of yourself: **it signs you in** — the honest limitation, and
   worth demonstrating rather than hiding.
