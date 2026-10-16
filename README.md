# AnatoMotion

Desktop study tool for medical students: explore 3D organs with a **pen** (pointer, tracked by the
camera) and **hand gestures** (MediaPipe), with no keyboard, mouse or touch. The full design is in
[`SPEC.md`](SPEC.md). Implementation decisions are in [`docs/DECISIONS.md`](docs/DECISIONS.md) and
progress is in [`docs/CHANGELOG.md`](docs/CHANGELOG.md).

## Layout

| Path | What |
|---|---|
| `backend/` | Python 3.11 vision service (L0–L3): camera → semantic input events over WebSocket |
| `frontend/` | Vite + React 18 + TypeScript app (L4–L6) |
| `frontend/public/content/` | Organ manifests, part info, GLB models (L7) |
| `scripts/` | `dev.sh` (run both), `setup_ubuntu.sh` (one-time setup) |
| `docs/` | Decisions log and changelog |
| `*.pdf`, `Lab 2.pptx`, `Deliverables_on_elearning.save` | Course material (not part of the app) |

## Setup (Ubuntu 22.04 / 24.04)

Requirements: [`uv`](https://docs.astral.sh/uv/) and Node.js ≥ 20.19 (LTS).

```bash
scripts/setup_ubuntu.sh
```

This creates `backend/.venv` with Python 3.11, downloads the MediaPipe hand model to
`backend/models/hand_landmarker.task`, installs the frontend packages and checks CUDA (the GPU
check only matters from M7, when the YOLO pen detector arrives).

## Run

```bash
scripts/dev.sh          # vision service on :8765 + frontend on :5173
scripts/dev.sh --dev    # same, plus the dev-only mouse simulator (VITE_DEV_INPUT=1)
```

Open http://127.0.0.1:5173. Ctrl+C stops both. If either side exits, the other is stopped too.

- WebSocket: `ws://127.0.0.1:8765/ws` (protocol v1, SPEC §6.2)
- Health: http://127.0.0.1:8765/health
- Camera preview (MJPEG): http://127.0.0.1:8765/preview

Backend options: `uv run anatomotion-vision --no-camera` runs without camera or models;
`--config my.yaml` merges overrides over `backend/config/default.yaml` (all thresholds live there).

**Dev mouse simulator** (only with `--dev`): mouse position = pen pointer, left click = pinch-tap.
It never appears in the UI or the tutorial.

## Tests

```bash
cd backend  && uv run pytest
cd frontend && npm test && npm run typecheck
```

## Testing gestures

Gestures use the **non-dominant hand** (left by default). The check screen logs each one.

| Gesture | How |
|---|---|
| Pinch-tap (G1) | Touch thumb and index tip together briefly (< 0.35 s), keep the hand still |
| Pinch-hold (G2) | Hold the pinch; move the hand toward/away from the camera (zoom) or up/down (scroll) |
| Grab (G3) | Make a fist and hold it; move it to rotate |
| Palm hold (G4) | Open hand, palm to the camera, hold still for 1 s |
| Swipe right (G5) | Open hand, sweep it quickly to the right (> 1/4 of the frame) |
| Thumbs-up (G6) | Fist with the thumb pointing up, hold 0.4 s |

**Pen:** put a neon-green cap or tape on the pen tip and hold it in your dominant hand. Other
colors: set `pen.color_tip.color` in the config (`green`, `magenta`, `orange`, `blue`). The
preview shows the detected tip (teal circle) and the interaction box. No pen for 3 s → your
dominant index fingertip becomes the pointer.

To turn a real attempt into a regression test, stop the vision service (it owns the camera)
and record landmarks only, no images:

```bash
cd backend
uv run python tools/record_session.py tests/fixtures/recorded/palm_hold_1.jsonl \
    --seconds 4 --expect palm_hold:end --note "open palm held still"
uv run python tools/replay_session.py tests/fixtures/recorded/palm_hold_1.jsonl --all-phases
```

Every file in `tests/fixtures/recorded/` with `--expect` runs in `pytest`. Regenerate the
synthetic fixtures with `uv run python tests/fixtures/make_synthetic.py`.

## Training the pen model

Comes with M7 (SPEC §7.2).
