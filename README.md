# AnatoMotion

Desktop study tool for medical students and their teachers: explore 3D organs with a **pen**
(pointer, tracked by the camera) and **hand gestures** (MediaPipe), with no keyboard, mouse or
touch while studying.

**New to the code? Read [`docs/CODE_GUIDE.md`](docs/CODE_GUIDE.md) first** — it explains the whole
system in a page and gives a reading order through the files.

| | |
|---|---|
| [`docs/CODE_GUIDE.md`](docs/CODE_GUIDE.md) | how the code is organised and how to read it |
| [`team/`](team/README.md) | who did what: one folder per member, explaining their part from the beginning |
| [`deliverables/`](deliverables/) | the Phase IV hand-in: evaluation report, user scenarios, ANOVA workbook, heuristic evaluation |
| [`docs/requirements/`](docs/requirements/) | one document per Phase IV grading item: what it does, how it works, the algorithm |
| [`SPEC.md`](SPEC.md) | the full design spec (source of truth for behaviour) |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | every choice that deviates from the spec, and why |
| [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | what shipped in each milestone |
| [`docs/GESTURES.md`](docs/GESTURES.md) | the gesture vocabulary, one page |

## Quick start (Ubuntu 22.04 / 24.04)

Requirements: [`uv`](https://docs.astral.sh/uv/), Node.js ≥ 20.19, a webcam, and a pen with a
**neon-green cap or tape on the tip**.

```bash
scripts/setup_ubuntu.sh   # once: Python 3.11 env, hand model, npm packages, CUDA check
scripts/dev.sh            # every time: vision service (:8765) + app (:5173)
```

Open **http://127.0.0.1:5173** in Chrome or Firefox, full screen (F11), sitting 50–80 cm from the
screen. Ctrl+C in the terminal stops everything.

**Your face is the account.** There is nothing to type, anywhere. On the welcome screen point at
*Sign up*, choose **Student** or **Teacher**, and look at the camera — the system issues you a name
("Student 07"). Next time, *Sign in* and look at the camera again.

Delete `backend/data/` to start over with no accounts.

**First run for a user:** camera check → calibration (3 steps) → tutorial (6 lessons) → start menu.
Later runs go straight to the start menu. Calibration and settings are stored **per account**, so
two people sharing a laptop each get their own. Settings → Recalibrate repeats calibration.

## No keyboard, anywhere

Every screen is operated with the pen and hand gestures, including signing in and the teacher's
screens. Press a key and the app tells you the keyboard is off. See
[`docs/requirements/01-crud-accounts.md`](docs/requirements/01-crud-accounts.md).

## Teaching

A teacher lands on their own screens instead of the start menu:

- **Modules** — a module is an organ with its model, its material and its quiz. Pick one, then hold
  still on a student to give it to them; hold again to take it away.
- **Class progress** — one row per student, one chip per module: the score, the questions they
  looked stuck on, and where their attention went.
- **Start a lecture** — big labels for the room, and nothing recorded to the teacher's own progress.

A student's start menu leads to **My modules**: open one, study the organ, and take the quiz that
ends it.

## How to use it

- **Pen hand** (right by default): the coloured tip is the cursor. Hold still on anything for
  0.8 s to select it (the ring around the cursor fills).
- **Other hand**: pinch-tap to select instantly, fist + move to rotate, pinch-hold + push/pull to
  zoom, open palm held 1 s for the menu, swipe right for Back, thumbs-up to confirm.
- The bar at the bottom always lists the gestures that work on the current screen.
- No pen? After 3 s your index fingertip becomes the pointer. Settings → Interaction mode →
  *Hand only* uses the fingertip all the time (the comparison condition for the study).

## Testing without a camera (developers)

```bash
scripts/dev.sh --dev
```

Dev mode adds a **mouse simulator** (never shown in the UI): mouse = pen, left click = pinch-tap,
wheel = zoom (Shift+wheel = scroll), right-drag = rotate, **M** = palm hold (menu),
**Backspace** = swipe right (back), **T** = thumbs-up. Without a camera the start-up check
continues after 2.5 s.

## Phase IV features

| Item | What you can do | Where |
|---|---|---|
| 1 | Sign in / sign up; a teacher adds, edits and removes students, sets assignments with auto-written quizzes, and reads class progress | [01-crud-accounts.md](docs/requirements/01-crud-accounts.md) |
| 2 | The app adapts to who you are, what you are doing, when work is due, and the room: lecture layout, quiz mode, dim-room hints, auto-pause | [02-context-awareness.md](docs/requirements/02-context-awareness.md) |
| 3 | **AR view**: hold an organ card up and that organ stands on it at life size; pin it, resize it | [03-ar-object.md](docs/requirements/03-ar-object.md) |
| 4 | YOLO pen detection — works with **any** pen, no coloured cap (needs a trained model) | [04-yolo-pen.md](docs/requirements/04-yolo-pen.md) |
| 5 | **Air-drawn commands**: ◯ reset · ✓ confirm · ✗ clear · ? help · → previous · ← next | [05-dollar-actions.md](docs/requirements/05-dollar-actions.md) |
| 6 | Sign in by looking at the camera | [06-face-id.md](docs/requirements/06-face-id.md) |
| 7 | The app notices when you look stuck or tired, goes quiet after a minute of focus, and the teacher sees which quiz question confused the class | [07-expression.md](docs/requirements/07-expression.md) |
| 8 | **Gaze in the quiz**: a spoken reminder when you look away, the quiz closes the second time, and the teacher gets the heatmap | [08-gaze-heatmap.md](docs/requirements/08-gaze-heatmap.md) |

For the AR view, print or open [`docs/ar-marker.png`](docs/ar-marker.png) on a phone, measure the
black square and set `ar.marker_mm` in `backend/config/default.yaml` — that measurement is what
makes the organ appear at life size.

## What's in v1

| Screen | |
|---|---|
| S0 Boot | camera / hand model / pen detector check, auto-retry |
| S1 Calibration | show pen → raise other hand (thumbs-up or Switch hands) → reach two corners; lighting check; Skip |
| S2 Start menu | Start studying, Continue: last organ, Tutorial, Settings; About and Exit (with confirm) |
| S3 Library | 6 organs: heart, brain, lungs, liver, kidney, arm muscles |
| S4 Viewer | rotate, zoom 0.6–4×, reset, auto-rotate, *Show inside* (see past outer layers); hover = name label, select = highlight + others fade |
| S5 Info panel | Overview / Structure / Function / Clinical, related structures, dwell scroll zones, pinch-scroll |
| S6 Tutorial | 6 interactive lessons |
| S7 Settings | pen hand, mode, dwell time, smoothing, pen detector, camera preview, sound, text size, high contrast, recalibrate, reset |
| S8 About | purpose, team, model credits; hold the pointer 3 s on the logo for the study participant panel |
| S9 Quiz | assigned questions answered by pointing; names hidden while it runs |
| Desk stage | sign in, sign up, teacher console (students · assignments · class progress) |
| Overlays | pause (palm hold), confirm, tracking-lost banner, toasts, adaptation banner |

3D models: HRA (HuBMAP) reference organs, CC BY 4.0, see [`frontend/public/content/CREDITS.md`](frontend/public/content/CREDITS.md).
The arm is a placeholder until the Z-Anatomy model is exported ([`scripts/assets/README.md`](scripts/assets/README.md)).
**The anatomy text is a draft** and still needs review by the team's medical-student collaborator
(`reviewedBy` in each part file).

## Layout

| Path | What |
|---|---|
| `backend/` | Python 3.11 vision service (L0–L3): camera → hands + pen → gestures → WebSocket |
| `frontend/` | Vite + React 18 + TypeScript + three.js app (L4–L6) |
| `frontend/public/content/` | organ manifests, part info, GLB models, thumbnails (L7) |
| `scripts/` | `dev.sh`, `setup_ubuntu.sh`, `assets/fetch_models.sh` |
| `docs/` | decisions, changelog, gestures |

## Configuration

All thresholds live in `backend/config/default.yaml` (gestures, pen colour, pointer box,
smoothing, camera). Override with `uv run anatomotion-vision --config my.yaml`. Pen colour presets:
`pen.color_tip.color: green | magenta | orange | blue`. Calibration is saved to
`backend/config/calibration.json`.

## Tests

```bash
cd backend  && uv run pytest                 # 318 tests
cd frontend && npm test && npm run typecheck # 105 tests
cd frontend && npm run test:e2e              # 16 Playwright tests (starts both servers)
```

The end-to-end suite starts the vision service with `--no-camera` and its own account data
(`backend/config/e2e.yaml`), so it never touches a real session's users.

## Interaction logs (Phase III/IV)

Every session writes `backend/logs/session-<id>.jsonl`. Summarize to CSV:

```bash
cd backend && uv run python tools/export_logs.py -o sessions.csv
```

## Recording gestures as tests

Stop the vision service, then record landmarks only (no images):

```bash
cd backend
uv run python tools/record_session.py tests/fixtures/recorded/palm_hold_1.jsonl \
    --seconds 4 --expect palm_hold:end --note "open palm held still"
uv run python tools/replay_session.py tests/fixtures/recorded/palm_hold_1.jsonl --all-phases
```

## Still to do

- **The trained YOLO pen model.** The detector, the tracking, the tip geometry and the capture and
  training tools are written and tested; what is missing is the model file, which needs the
  physical pen, labelled photos and a GPU run. See
  [04-yolo-pen.md §4](docs/requirements/04-yolo-pen.md). Until it exists, `auto` uses colour mode
  and says so on the boot screen.
- **Items 9–11** (the five-user experiment, the ANOVA, the heuristic evaluation) are the team's.
  The app already logs everything they need: `backend/logs/session-*.jsonl`, exported with
  `tools/export_logs.py`.
- Chatbot and dissection (the info-tab slot is ready for "Ask AI").
