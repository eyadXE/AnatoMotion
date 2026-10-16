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

This creates `backend/.venv` with Python 3.11, installs the frontend packages and checks CUDA
(the GPU check only matters from M7, when the YOLO pen detector arrives).

## Run

```bash
scripts/dev.sh          # vision service on :8765 + frontend on :5173
scripts/dev.sh --dev    # same, plus the dev-only mouse simulator (VITE_DEV_INPUT=1)
```

Open http://127.0.0.1:5173. Ctrl+C stops both. If either side exits, the other is stopped too.

- WebSocket: `ws://127.0.0.1:8765/ws` (protocol v1, SPEC §6.2)
- Health: http://127.0.0.1:8765/health
- Camera preview: http://127.0.0.1:8765/preview (returns 503 until M1)

**Dev mouse simulator** (only with `--dev`): mouse position = pen pointer, left click = pinch-tap.
It never appears in the UI or the tutorial.

## Tests

```bash
cd backend  && uv run pytest
cd frontend && npm test && npm run typecheck
```

## Training the pen model

Comes with M7 (SPEC §7.2).
