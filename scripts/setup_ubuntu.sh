#!/usr/bin/env bash
# One-time setup on Ubuntu 22.04/24.04: Python env, frontend deps, CUDA check.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

need() { command -v "$1" >/dev/null || { echo "Missing '$1'. $2" >&2; exit 1; }; }
need uv   "Install it: curl -LsSf https://astral.sh/uv/install.sh | sh"
need node "Install Node.js 20.19+ (LTS): https://nodejs.org/en/download"
need npm  "It ships with Node.js."

echo "==> Backend: Python 3.11 venv + dependencies"
(cd "$ROOT/backend" && uv sync --python 3.11)

echo "==> Hand model (MediaPipe HandLandmarker)"
MODEL="$ROOT/backend/models/hand_landmarker.task"
if [[ -f "$MODEL" ]]; then
  echo "already present: $MODEL"
else
  curl -fL --progress-bar -o "$MODEL" \
    https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
fi

# Phase IV items 6, 7 and 8 all read the same face pipeline, so these three
# files cover identification, expression monitoring and gaze together.
echo "==> Face models (identification, expression, gaze)"
fetch() {  # fetch <destination> <url>
  if [[ -f "$1" ]]; then
    echo "already present: $(basename "$1")"
  else
    curl -fL --progress-bar -o "$1" "$2"
  fi
}
ZOO="https://github.com/opencv/opencv_zoo/raw/main/models"
fetch "$ROOT/backend/models/face_landmarker.task" \
  "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
fetch "$ROOT/backend/models/face_detection_yunet_2023mar.onnx" \
  "$ZOO/face_detection_yunet/face_detection_yunet_2023mar.onnx"
fetch "$ROOT/backend/models/face_recognition_sface_2021dec.onnx" \
  "$ZOO/face_recognition_sface/face_recognition_sface_2021dec.onnx"

# Trained in this repository (training/), so it is copied rather than downloaded.
echo "==> Organ-card model"
cp "$ROOT/training/out/organ_cards.onnx" "$ROOT/backend/models/organ_cards.onnx"

echo "==> Frontend: npm dependencies"
(cd "$ROOT/frontend" && npm ci)

echo "==> GPU check (YOLO pen detector needs CUDA on sm_61, see SPEC §7.2)"
if (cd "$ROOT/backend" && uv run python -c "import torch" 2>/dev/null); then
  if (cd "$ROOT/backend" && uv run python - <<'PY'
import sys, torch
ok = torch.cuda.is_available() and torch.cuda.get_device_capability() == (6, 1)
print(f"torch {torch.__version__}, cuda={torch.cuda.is_available()}, "
      f"capability={torch.cuda.get_device_capability() if torch.cuda.is_available() else None}")
sys.exit(0 if ok else 1)
PY
  ); then
    echo "CUDA OK: YOLO pen detector can run on the GPU."
  else
    echo "CUDA check FAILED: set Settings -> Pen detector to 'Color only' (penDetector=color)."
  fi
else
  echo "torch is not installed yet (added in M7). The pen detector will use color mode."
fi

echo "Done. Run: scripts/dev.sh   (or scripts/dev.sh --dev for the mouse simulator)"
