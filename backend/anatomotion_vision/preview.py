"""Camera preview overlays (served as MJPEG at /preview, SPEC §6.2).

Draws the hand skeletons (NDH in accent teal, DH in white), the NDH pose
label and a pinch indicator, so users see what the system "saw".
"""

from __future__ import annotations

import cv2
import numpy as np

from .interpretation.interpreter import Step

ACCENT = (191, 212, 45)  # #2DD4BF in BGR
WHITE = (249, 238, 232)
WARNING = (11, 158, 245)
MUTED = (196, 168, 154)

CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)


def render_preview(bgr: np.ndarray, step: Step | None, size: tuple[int, int], quality: int) -> bytes:
    w, h = size
    img = cv2.resize(bgr, (w, h), interpolation=cv2.INTER_AREA)
    if step is not None:
        if step.dh_obs is not None:
            _skeleton(img, step.dh_obs.landmarks, WHITE)
        x0, y0, x1, y1 = (int(v * s) for v, s in zip(step.box, (w, h, w, h)))
        cv2.rectangle(img, (x0, y0), (x1, y1), MUTED, 1, cv2.LINE_AA)  # interaction box
        if step.pen_tip is not None:
            px, py = int(step.pen_tip.tip[0] * w), int(step.pen_tip.tip[1] * h)
            color = ACCENT if step.pen == "ok" else WARNING
            cv2.circle(img, (px, py), 7, color, 2, cv2.LINE_AA)
            cv2.circle(img, (px, py), 1, color, -1, cv2.LINE_AA)
        if step.pointer is not None and step.pointer.src == "finger" and step.dh_obs is not None:
            fx, fy = int(step.dh_obs.landmarks[8, 0] * w), int(step.dh_obs.landmarks[8, 1] * h)
            cv2.circle(img, (fx, fy), 7, WHITE, 2, cv2.LINE_AA)
        if step.ndh_obs is not None:
            _skeleton(img, step.ndh_obs.landmarks, ACCENT)
            f = step.ndh_features
            if f is not None:
                lm = step.ndh_obs.landmarks
                a = (int(lm[4, 0] * w), int(lm[4, 1] * h))
                b = (int(lm[8, 0] * w), int(lm[8, 1] * h))
                pinched = step.ndh.pose == "pinch"
                cv2.line(img, a, b, WARNING if pinched else MUTED, 2 if pinched else 1, cv2.LINE_AA)
            label = step.ndh.pose.upper().replace("_", " ")
            cv2.putText(img, label, (6, h - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.45, ACCENT, 1, cv2.LINE_AA)
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return jpg.tobytes() if ok else b""


def _skeleton(img: np.ndarray, lm: np.ndarray, color: tuple[int, int, int]) -> None:
    h, w = img.shape[:2]
    pts = [(int(x * w), int(y * h)) for x, y, _ in lm]
    for i, j in CONNECTIONS:
        cv2.line(img, pts[i], pts[j], color, 1, cv2.LINE_AA)
    for p in pts:
        cv2.circle(img, p, 2, color, -1, cv2.LINE_AA)
