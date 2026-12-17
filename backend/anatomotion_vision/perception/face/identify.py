"""Face identification for sign-in (Phase IV item 6).

Two small models that **ship inside OpenCV** - no new dependency, nothing goes
online:

* **YuNet** finds the face and its five keypoints (eyes, nose, mouth corners);
* **SFace** turns an aligned face crop into a **128-number embedding**.

Two faces are the same person when the cosine similarity of their embeddings is
above a threshold. OpenCV's published figure for SFace is **0.363**, which is
what the default here is.

**What is stored.** Only the numbers. An embedding cannot be turned back into a
photograph - it is a point in a 128-dimensional space, not a compressed image.
A small avatar photo is saved as well, but only because the team chose to show
one in the class list, it is kept in `backend/data/avatars/`, it never leaves
the machine, and deleting the account deletes it.

**What this does not do.** Without a liveness check a photograph on a phone can
sign in. The blink check (`blink_is_live`) raises that bar using the eye
blendshapes item 7 already computes. It is not biometric-grade and the report
says so.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Iterable

import cv2
import numpy as np

log = logging.getLogger(__name__)

#: OpenCV's published same-person threshold for SFace embeddings.
SFACE_COSINE_THRESHOLD = 0.363


def cosine_similarity(a: Iterable[float], b: Iterable[float]) -> float:
    """1.0 means identical direction, 0.0 unrelated."""
    va = np.asarray(list(a), dtype=np.float32)
    vb = np.asarray(list(b), dtype=np.float32)
    if va.size == 0 or va.size != vb.size:
        return 0.0
    na, nb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return float(np.dot(va, vb) / (na * nb))


def blink_is_live(eye_closure_history: list[float], closed: float = 0.5, open_: float = 0.2) -> bool:
    """True when the eyes have clearly closed and reopened.

    A photograph held up to the camera never blinks. This is a cheap liveness
    check, not a biometric one: a short video of someone blinking would pass it.
    """
    saw_closed = False
    for value in eye_closure_history:
        if value >= closed:
            saw_closed = True
        elif saw_closed and value <= open_:
            return True
    return False


class FaceIdentifier:
    def __init__(
        self,
        detector_path: Path,
        recognizer_path: Path,
        config: dict[str, Any] | None = None,
    ) -> None:
        cfg = dict(config or {})
        for path in (detector_path, recognizer_path):
            if not Path(path).exists():
                raise FileNotFoundError(
                    f"face model not found: {path} (run scripts/assets/fetch_models.sh)"
                )
        self.threshold: float = cfg.get("threshold", SFACE_COSINE_THRESHOLD)
        self.min_face_frac: float = cfg.get("min_face_frac", 0.08)
        self._detector = cv2.FaceDetectorYN.create(
            str(detector_path), "", (320, 320), cfg.get("score", 0.7), cfg.get("nms", 0.3), 5000
        )
        self._recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")

    # ---- detection and embedding ------------------------------------------

    def detect(self, bgr: np.ndarray) -> np.ndarray | None:
        """The largest face in the frame, as YuNet's 15-number row, or None.

        The largest, not the first: in a lecture room the person at the laptop
        is the one filling the frame.
        """
        h, w = bgr.shape[:2]
        self._detector.setInputSize((w, h))
        _, faces = self._detector.detect(bgr)
        if faces is None or len(faces) == 0:
            return None
        best = max(faces, key=lambda f: float(f[2]) * float(f[3]))
        if float(best[2]) < self.min_face_frac * w:
            return None  # too small to identify reliably
        return best

    def embed(self, bgr: np.ndarray) -> list[float] | None:
        """A 128-number embedding of the largest face, or None if there isn't one."""
        face = self.detect(bgr)
        if face is None:
            return None
        aligned = self._recognizer.alignCrop(bgr, face)
        feature = self._recognizer.feature(aligned)
        return [float(v) for v in np.asarray(feature).flatten()]

    @staticmethod
    def average(embeddings: list[list[float]]) -> list[float]:
        """Combine several enrolment frames into one template.

        Averaging a few frames is noticeably steadier than trusting a single
        one, which may catch a blink or an odd angle.
        """
        if not embeddings:
            return []
        stack = np.asarray(embeddings, dtype=np.float32)
        mean = stack.mean(axis=0)
        norm = float(np.linalg.norm(mean))
        return [float(v) for v in (mean / norm if norm > 1e-9 else mean)]

    # ---- matching -----------------------------------------------------------

    def match(self, embedding: list[float], enrolled: dict[str, list[float]]) -> tuple[str, float] | None:
        """Best enrolled user for `embedding`, if it clears the threshold.

        Returns `(user_id, similarity)`, or None when nobody is close enough -
        which is the right answer for a stranger, and the reason the password
        never goes away.
        """
        best_id, best_score = None, -1.0
        for user_id, template in enrolled.items():
            score = cosine_similarity(embedding, template)
            if score > best_score:
                best_id, best_score = user_id, score
        if best_id is None or best_score < self.threshold:
            return None
        return best_id, best_score
