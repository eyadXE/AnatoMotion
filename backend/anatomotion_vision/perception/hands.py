"""L1 hands: MediaPipe Tasks `HandLandmarker` wrapper (SPEC §7.1).

Uses the Tasks API only (the legacy `mp.solutions` API is gone). Frames are
already mirrored (selfie view), which is what MediaPipe assumes when it
labels handedness, so labels need no correction here.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

Handedness = Literal["left", "right"]


@dataclass(frozen=True)
class HandObservation:
    landmarks: np.ndarray  # (21, 3): x, y normalized to the image [0..1], z relative depth
    handedness: Handedness
    score: float


class HandTracker:
    def __init__(self, model_path: Path, config: dict[str, Any]) -> None:
        if not model_path.exists():
            raise FileNotFoundError(
                f"hand model not found: {model_path} (see README: download hand_landmarker.task)"
            )
        self.input_size: tuple[int, int] = tuple(config.get("input_size", (640, 360)))  # type: ignore[assignment]
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=config.get("num_hands", 2),
            min_hand_detection_confidence=config.get("min_detection_conf", 0.5),
            min_hand_presence_confidence=config.get("min_presence_conf", 0.5),
            min_tracking_confidence=config.get("min_tracking_conf", 0.5),
        )
        self._landmarker = vision.HandLandmarker.create_from_options(options)
        self._last_ts_ms = -1

    def detect(self, bgr: np.ndarray, t: float) -> list[HandObservation]:
        small = cv2.resize(bgr, self.input_size, interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        # VIDEO mode needs strictly increasing timestamps.
        ts_ms = max(int(t * 1000), self._last_ts_ms + 1)
        self._last_ts_ms = ts_ms
        result = self._landmarker.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ts_ms
        )
        hands = []
        for lms, cats in zip(result.hand_landmarks, result.handedness):
            arr = np.array([(p.x, p.y, p.z) for p in lms], dtype=np.float32)
            cat = cats[0]
            hands.append(
                HandObservation(
                    landmarks=arr,
                    handedness="left" if cat.category_name.lower() == "left" else "right",
                    score=float(cat.score),
                )
            )
        return hands

    def close(self) -> None:
        self._landmarker.close()
