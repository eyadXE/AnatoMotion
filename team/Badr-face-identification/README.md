# Badr — Face identification

Read [the shared page](../README.md) first for how the app fits together.

There are no usernames and no passwords, because there is no keyboard. You look
at the camera, and the app knows who you are.

## Where the code is

| File | What it does |
|---|---|
| [`perception/face/identify.py`](../../backend/anatomotion_vision/perception/face/identify.py) | finds the face, describes it, compares it |
| [`pipeline.py`](../../backend/anatomotion_vision/pipeline.py) | `capture_face` takes a few good frames |
| [`transport/http_api.py`](../../backend/anatomotion_vision/transport/http_api.py) | `face_signup` and `login_face` |
| [`accounts/store.py`](../../backend/anatomotion_vision/accounts/store.py) | stores the description, and gives out names |
| [`WelcomeScreen.tsx`](../../frontend/src/features/welcome/WelcomeScreen.tsx) | the screens: sign in or up, role, countdown |
| [`core/auth.ts`](../../frontend/src/core/auth.ts) | remembers who is signed in |

## The models

Two ready-made networks from OpenCV's model collection. We did not train them.

| Model | Job | File |
|---|---|---|
| **YuNet** | finds faces, and five points on each | `face_detection_yunet_2023mar.onnx`, 0.2 MB |
| **SFace** | turns a face into 128 numbers | `face_recognition_sface_2021dec.onnx`, 37 MB |

They run on the computer itself. Nothing is sent anywhere.

## The pipeline

```mermaid
flowchart LR
  A[Camera frame] --> B[YuNet<br/>the largest face]
  B --> C[Straighten it<br/>using 5 points]
  C --> D[SFace<br/>128 numbers]
  D --> E[Average<br/>several frames]
  E --> F{Compare with<br/>everyone enrolled}
  F -- 0.363 or more --> G[Signed in]
  F -- less --> H[Not recognised]
```

### 128 numbers

SFace was trained so that two pictures of the same person give numbers that
point the same way, and two people give numbers that do not. So we compare
**direction**, with cosine similarity:

```python
def cosine_similarity(a, b):
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))   # 1 = same direction
```

At **0.363** or more we call it the same person. That is the value OpenCV
publishes for this model.

### Three choices worth explaining

* **The largest face**, not the first one found. The person at the laptop is the
  one filling the picture, even in a full lecture hall.
* **Several frames, averaged.** One frame may catch a blink or an odd angle.
* **No match is an answer.** The best match below the threshold is a stranger,
  not "probably Student 03".

## Signing up and signing in

```mermaid
sequenceDiagram
  participant P as Person
  participant A as App
  participant S as Vision service
  P->>A: points at Sign up, then Student
  A->>P: countdown 3, 2, 1
  A->>S: POST /api/auth/face-signup
  S->>S: a few frames, 128 numbers
  S->>S: already enrolled?
  S-->>A: a new account, "Student 07"
```

* **The name is given**, counting up for each role, because nobody can type one.
* **One face, one account.** Signing up again says "You already have an account".
* **The role comes first.** Signing in only searches that role, so there are
  fewer people to be mistaken for.

## How it plugs in

* It creates the account that everything in [Amr's part](../Amr-crud-context-anova/README.md)
  belongs to: modules, results, progress.
* Signing in loads the person's profile, including
  [Eyad's gaze calibration](../Eyad-gaze-and-dollar/README.md), so they do it
  only once.
* It is separate from the face thread that reads expression and gaze. That one
  asks *what is this face doing*; this one asks *whose is it*, and only when
  somebody signs in or up.

## Privacy

* What is kept: 128 numbers and one small picture for the class list, in
  `backend/data/` on this computer. That folder is not in git.
* The numbers are never sent to the browser. A test checks that.
* Both are deleted with the account.

## Test it

```bash
cd backend  && uv run pytest tests/test_face_id.py tests/test_api_accounts.py
cd frontend && npx vitest run auth
cd frontend && npx playwright test accounts
```

By hand: [scenario 1, signing up](../../deliverables/01-user-scenarios/01-first-run-sign-up.md).

The tests check every decision using made-up 128-number faces. They cannot check
that it knows *your* face; only signing up can.

## Limits to say out loud

* **A photograph will sign in.** We built a blink test and removed it, because
  it got in the way of signing in. There is a test that records this on purpose.
* There is no other way in. If the camera cannot see you, move or add light.
* Fine for a classroom tool. Not for anything that needs real security.

## Questions you may be asked

**Detection or recognition?** Detection says *there is a face here* (YuNet).
Recognition says *whose* (SFace).

**Did you train it on us?** No. SFace already knows how to describe any face. We
store your description once and compare with it. That is why one sign-up is
enough.

**What if two people look alike?** Raising `threshold` in the config makes it
stricter: fewer mix-ups, more "not recognised". Searching one role at a time
also helps.

**Can someone rebuild my face from the numbers?** Not as a photograph, but they
are still personal data, so we treat them that way.
