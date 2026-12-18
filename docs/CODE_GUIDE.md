# How to read this codebase

Written for someone who has to understand, extend or explain AnatoMotion and has
not written any of it. Start here, then open the files in the order below.

---

## 1. The one-paragraph version

A **Python service** watches the webcam and turns what it sees into a handful of
plain messages — *"the pointer is at (0.42, 0.31)"*, *"a pinch-tap just
happened"*. It sends them over a **WebSocket** to a **React + three.js app** in
the browser, which draws the anatomy and reacts. The browser never sees a camera
image or a hand landmark; the Python side never knows what a button is. That
split is the whole architecture, and almost every design decision follows from
it.

```
  webcam ─► Python vision service ──WebSocket──► React app ─► screen
            (what the camera sees)   (meaning)    (what it means here)
                    :8765                            :5173
```

---

## 2. The seven layers

The code is organised as layers, numbered L0–L7 in [`SPEC.md`](../SPEC.md). Each
one only talks to its neighbours, which is why a change to gesture thresholds
cannot break the 3D viewer.

| Layer | Lives in | Job |
|---|---|---|
| **L0 Capture** | `backend/anatomotion_vision/capture/` | Open the camera, keep only the newest frame, survive unplugging |
| **L1 Perception** | `backend/.../perception/` | Find things in a frame: hand landmarks, the pen tip, the AR marker, the face |
| **L2 Interpretation** | `backend/.../interpretation/` | Turn positions into *meaning*: pointer coordinates, gestures, air-drawn strokes, expression, gaze |
| **L2.5 Services** | `backend/.../services/` | Context awareness, attention analytics |
| **L3 Transport** | `backend/.../transport/` | `/ws`, `/health`, `/preview`, and `/api` for accounts |
| **L4 Input** | `frontend/src/input/` | Receive those messages; dwell, cooldown, hit-testing |
| **L5 Shell** | `frontend/src/core/`, `frontend/src/ui/` | Routing, state, design-system components |
| **L6 Features** | `frontend/src/features/` | One folder per screen |
| **L7 Content** | `frontend/public/content/` | Organ data: JSON text, GLB 3D models, thumbnails |

**The golden rule:** no raw landmark ever reaches a feature. If you find yourself
importing camera data into a screen, something has gone wrong.

---

## 3. Reading order

Give it an hour and read these fifteen files, in this order.

### Start with the contract (15 min)

1. **`backend/anatomotion_vision/transport/protocol.py`** — the messages the two
   halves exchange. Everything else is an implementation detail of these.
2. **`frontend/src/input/types.ts`** — the same contract from the browser's side.
   Four event kinds, and that is all a feature ever sees.
3. **`frontend/src/input/bindings.ts`** — how a screen declares which gestures it
   responds to. Read `useBindings` and `B`.

### Then follow one interaction all the way through (20 min)

Trace what happens when you point at a button and hold still:

4. **`backend/.../capture/camera.py`** — a thread grabs frames into a single slot
   (`wait_newer`). Stale frames are dropped, never queued.
5. **`backend/.../perception/pen/color_tip.py`** — finds the coloured pen tip.
6. **`backend/.../interpretation/pointer.py`** — maps the tip into the
   *interaction box* and smooths it (One-Euro filter). This is where "camera
   pixel" becomes "fraction of the screen".
7. **`backend/.../pipeline.py`** — the worker loop that ties L0→L1→L2 together.
   Read `_run()`.
8. **`frontend/src/input/adapters/WsVisionAdapter.ts`** — receives the messages
   and reconnects with backoff.
9. **`frontend/src/input/InteractionManager.ts`** — *the most important file in
   the frontend*. Dwell timing, the 400 ms cooldown, leave-to-reselect, target
   magnetism, modal layers, hit-test ordering.
10. **`frontend/src/ui/GestureButton.tsx`** — how a button becomes a dwell target
    (`useGestureTarget`).

### Then the app around it (25 min)

11. **`frontend/src/App.tsx`** — what happens when somebody signs in or out,
    and where the camera, the context signals and the heatmap are wired up.
12. **`frontend/src/core/store.ts`** — the route stack and app state.
13. **`frontend/src/core/registry.ts`** — the feature registry. Adding a screen is
    a folder plus one line in `features/index.ts`.
14. **`backend/.../accounts/store.py`** — users, roles, password hashing.
15. **`frontend/src/features/viewer/OrganScene.tsx`** — the three.js scene,
    hover ray-casting and "show inside".

---

## 4. Where to find things

| I want to change… | Look in |
|---|---|
| A context rule (what the app does about a dim room, a quiz, a tired face) | `frontend/src/core/context.ts` — one readable table |
| What an air-drawn stroke does | the screen's `useBindings`, via `B.stroke(...)` |
| A stroke's shape | `backend/.../interpretation/actions/templates.py` |
| AR marker size, camera field of view | `backend/config/default.yaml` → `ar:` |
| Expression or gaze thresholds | `backend/config/default.yaml` → `face:` |
| A gesture threshold, pen colour, dwell default | `backend/config/default.yaml` — **all tunables live here**, never hard-coded |
| What a gesture *does* on a screen | That screen's `useBindings([...])` call |
| The gesture legend text | Nowhere: it is generated from the bindings |
| Colours, spacing, font sizes | `frontend/src/styles/tokens.css` |
| Anatomy text | `frontend/public/content/parts/<organ>/<part>.json` |
| Which organs exist | `frontend/public/content/organs.json` |
| Add a screen | New folder in `features/`, one line in `features/index.ts` |
| Add an info-panel tab | A `panels` entry on a feature module, slot `viewer.info.tabs` |
| Accounts, roles, modules | `backend/anatomotion_vision/accounts/` |
| What the API exposes | `backend/anatomotion_vision/transport/http_api.py` |
| The organ cards, or retraining their CNN | `training/` — see its README |
| Card detection thresholds | `backend/config/default.yaml` → `cards:` |
| What counts as losing attention in a quiz | `frontend/src/core/focusMonitor.ts` |
| How to start the app and demo it | [HOW_TO_RUN.md](HOW_TO_RUN.md) |
| Why a gesture is not firing | `scripts/gesture-doctor.py` — a live read-out |

---

## 5. Five ideas that explain most of the code

**1. The legend cannot lie.** Each screen declares its gestures with
`useBindings`. The bar at the bottom renders *from that list*, and the same list
is sent to the backend, which only evaluates those gestures. So what the screen
says, what the backend listens for, and what actually happens cannot drift
apart. The organ-card detector follows the same rule: it only runs on screens
that asked for it.

**1a. The gesture hand is the hand that is not holding the pen.** With both
hands up that is the non-dominant one. With one hand up and no pen in it, that
hand both points and gestures — otherwise somebody who picks up no pen and
raises one hand gets a cursor and no gestures at all.

**2. Nothing is selected by accident.** Air gestures have no physical click, so
`InteractionManager` enforces: dwell needs 800 ms with under 18 px of drift; after
any selection there is a 400 ms cooldown *and* the cursor must leave the target
before it can select it again (the "Midas touch" problem); losing tracking resets
the dwell rather than pausing it.

**3. Newest frame wins.** Every stage processes the latest frame and drops stale
ones. Queueing frames would add latency that compounds — and in a pointing
interface, latency is the whole experience.

**4. Config over constants.** Thresholds live in `default.yaml` so they can be
tuned without touching code, and so the report can state the exact numbers used.

**5. One face pipeline, three features.** Identification, expression and gaze all read the same
face thread at 10 fps (`pipeline.py → _run_face`). Built separately they would cost three face
passes; built once they cost one.

**6. There is no keyboard.** Signing in is a face scan, and the teacher's
screens are pointed at like everything else. The camera is running before anyone
is signed in, because the face *is* the sign-in. See
[`requirements/01-crud-accounts.md`](requirements/01-crud-accounts.md).

---

## 6. Running and testing

```bash
scripts/setup_ubuntu.sh    # once
scripts/dev.sh             # vision service :8765 + app :5173
scripts/dev.sh --dev       # also enables the mouse simulator (no camera needed)
```

With `--dev`: mouse = pen, left click = pinch-tap, wheel = zoom, right-drag =
rotate, **M** = palm hold, **Backspace** = swipe right, **T** = thumbs-up.

```bash
cd backend  && uv run pytest                      # 318 tests
cd frontend && npm test && npm run typecheck      # 105 tests
cd frontend && npm run test:e2e                   # 16 browser tests
```

The tests are also the best documentation of the rules: `test_accounts.py` states
every role rule as an executable sentence, and `InteractionManager.test.ts` does
the same for dwell and cooldown.

---

## 7. The other documents

| File | What |
|---|---|
| [`../SPEC.md`](../SPEC.md) | The full design spec. The source of truth for behaviour |
| [`DECISIONS.md`](DECISIONS.md) | Every choice that deviates from the spec, and why |
| [`CHANGELOG.md`](CHANGELOG.md) | What shipped in each milestone, with a demo note |
| [`GESTURES.md`](GESTURES.md) | The gesture vocabulary, one page |
| [`requirements/`](requirements/) | One document per Phase IV grading item |
| [`phase1/phase1.html`](phase1/phase1.html) | The Phase I report |
