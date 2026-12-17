"""Face landmarks and the 52 facial muscle measurements (items 7 and 8).

MediaPipe's `FaceLandmarker` with `output_face_blendshapes` gives, per frame:

* **478 landmarks**, which include the irises (468-477) - the basis of gaze;
* **52 blendshapes**, each 0..1, measuring one facial movement: how far a brow
  is lowered, how closed an eye is, how open the jaw is.

It runs on **its own thread at about 10 frames a second**, not 30. Expressions
and attention change slowly, and the hand tracker needs the CPU more: hands take
~25 ms a frame, and running a face model at the same rate on the same core would
cost the pointer its responsiveness - which is the thing the whole app is built
on.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class FaceObservation:
    #: (478, 3) x, y normalized to the image, z relative depth.
    landmarks: np.ndarray
    #: Blendshape name -> 0..1.
    blendshapes: dict[str, float]
    #: Face bounding box in normalized coordinates (x0, y0, x1, y1).
    box: tuple[float, float, float, float]


class FaceTracker:
    def __init__(self, model_path: Path, config: dict[str, Any] | None = None) -> None:
        cfg = dict(config or {})
        model_path = Path(model_path)
        if not model_path.exists():
            raise FileNotFoundError(
                f"face model not found: {model_path} (run scripts/assets/fetch_models.sh)"
            )
        # Imported here, not at module import: MediaPipe is slow to load and the
        # app must still start when face features are switched off.
        from mediapipe import Image, ImageFormat
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python import vision

        self._Image = Image
        self._ImageFormat = ImageFormat
        self.input_size: tuple[int, int] = tuple(cfg.get("input_size", (640, 360)))  # type: ignore[assignment]
        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=False,
            min_face_detection_confidence=cfg.get("min_detection_conf", 0.5),
            min_face_presence_confidence=cfg.get("min_presence_conf", 0.5),
            min_tracking_confidence=cfg.get("min_tracking_conf", 0.5),
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)
        self._closed = False

    def detect(self, bgr: np.ndarray, t_capture: float) -> FaceObservation | None:
        """One frame. `t_capture` is monotonic seconds; timestamps must increase."""
        if self._closed:
            return None
        import cv2

        small = cv2.resize(bgr, self.input_size, interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        image = self._Image(image_format=self._ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(image, int(t_capture * 1000))
        if not result.face_landmarks:
            return None

        points = np.array([[p.x, p.y, p.z] for p in result.face_landmarks[0]], dtype=np.float32)
        shapes: dict[str, float] = {}
        if result.face_blendshapes:
            shapes = {c.category_name: float(c.score) for c in result.face_blendshapes[0]}
        xs, ys = points[:, 0], points[:, 1]
        box = (float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max()))
        return FaceObservation(landmarks=points, blendshapes=shapes, box=box)

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            self._landmarker.close()
