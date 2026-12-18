"""Pose features from 21 hand landmarks (SPEC §7.1).

Distances are aspect-corrected (x is scaled by width/height so a unit means
the same length on both axes) and divided by the hand scale (wrist ->
middle-finger MCP), so every threshold is independent of hand size and
distance to the camera.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ..perception.hands import Handedness

# MediaPipe hand landmark indices
WRIST = 0
THUMB_MCP, THUMB_IP, THUMB_TIP = 2, 3, 4
INDEX_MCP, INDEX_TIP = 5, 8
MIDDLE_MCP = 9
PINKY_MCP = 17
FINGERS = (  # (MCP, PIP, TIP) for index, middle, ring, pinky
    (5, 6, 8),
    (9, 10, 12),
    (13, 14, 16),
    (17, 18, 20),
)


@dataclass(frozen=True)
class FeatureThresholds:
    curl: float = 0.55  # finger tip-to-MCP / scale below this = curled
    extend_ratio: float = 1.15  # tip-wrist > pip-wrist * this = extended
    thumb_extend: float = 0.5  # thumb tip-to-MCP / scale above this = extended
    #: A thumbs-up needs a *longer* thumb than merely "extended" does, because
    #: the shape it has to be told apart from is a loose fist - where the thumb
    #: is folded short against the fingers. Measured on the hand model: a fist
    #: gives 0.42, an open palm 0.59, a thumbs-up 0.75.
    thumb_up_extend: float = 0.66
    thumb_up_cos: float = 0.9  # thumb direction within ~25 deg of straight up

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> FeatureThresholds:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


@dataclass(frozen=True)
class HandFeatures:
    wrist: tuple[float, float]  # normalized image coords (0..1), for motion
    pinch_point: tuple[float, float]  # midpoint of thumb and index tips, normalized
    scale: float  # wrist -> middle MCP, aspect-corrected units of image height
    pinch_dist: float  # thumb tip <-> index tip, in hand scales
    extended: tuple[bool, bool, bool, bool]  # index, middle, ring, pinky
    curled: tuple[bool, bool, bool, bool]
    thumb_extended: bool
    thumb_up: bool
    palm_facing: bool
    conf: float

    @property
    def open_palm(self) -> bool:
        return all(self.extended) and self.thumb_extended

    @property
    def fist_shape(self) -> bool:
        """All four fingers curled. In a fist the thumb tip rests next to the
        folded index tip, so this shape must never count as a pinch."""
        return all(self.curled)

    def pinching(self, pinch_on: float) -> bool:
        return self.pinch_dist < pinch_on and not self.fist_shape

    @property
    def fist(self) -> bool:
        return all(self.curled) and not self.thumb_up

    @property
    def thumbs_up(self) -> bool:
        """A deliberate thumbs-up, not a fist with a lazy thumb.

        The thumb has to be clearly extended *and* clearly pointing up, because
        the alternative reading of "four fingers curled" is a fist - which is
        the middle of a hand pump and half of a grab. The thresholds that
        separate them are `thumb_extend` and `thumb_up_cos`, and both were
        raised after the menu kept opening during a pump.
        """
        return all(self.curled) and self.thumb_up


def compute_features(
    landmarks: np.ndarray,
    handedness: Handedness,
    conf: float,
    aspect: float,
    th: FeatureThresholds,
) -> HandFeatures:
    pts = landmarks[:, :2].astype(np.float64) * np.array([aspect, 1.0])
    wrist = pts[WRIST]
    scale = float(np.linalg.norm(pts[MIDDLE_MCP] - wrist)) or 1e-6

    def dist(a: int, b: int) -> float:
        return float(np.linalg.norm(pts[a] - pts[b])) / scale

    extended = tuple(dist(tip, WRIST) > dist(pip, WRIST) * th.extend_ratio for _, pip, tip in FINGERS)
    curled = tuple(dist(tip, mcp) < th.curl for mcp, _, tip in FINGERS)

    thumb_vec = pts[THUMB_TIP] - pts[THUMB_MCP]
    thumb_len = float(np.linalg.norm(thumb_vec)) / scale
    # image y grows downward, so "up" is -y
    thumb_up_cos = float(-thumb_vec[1] / (np.linalg.norm(thumb_vec) or 1e-6))
    thumb_extended = thumb_len > th.thumb_extend

    # Palm facing the camera, from the winding of wrist -> index MCP -> pinky MCP.
    # In the mirrored (selfie) image a right palm facing the camera winds
    # positive and a left palm negative. More stable than MediaPipe's noisy z.
    a, b = pts[INDEX_MCP] - wrist, pts[PINKY_MCP] - wrist
    cross = float(a[0] * b[1] - a[1] * b[0])
    palm_facing = cross > 0 if handedness == "right" else cross < 0

    pinch_mid = (landmarks[THUMB_TIP, :2] + landmarks[INDEX_TIP, :2]) / 2
    return HandFeatures(
        wrist=(float(landmarks[WRIST, 0]), float(landmarks[WRIST, 1])),
        pinch_point=(float(pinch_mid[0]), float(pinch_mid[1])),
        scale=scale,
        pinch_dist=dist(THUMB_TIP, INDEX_TIP),
        extended=extended,  # type: ignore[arg-type]
        curled=curled,  # type: ignore[arg-type]
        thumb_extended=thumb_extended,
        # Deliberately *not* `thumb_extended`: see `thumb_up_extend`.
        thumb_up=thumb_len > th.thumb_up_extend and thumb_up_cos > th.thumb_up_cos,
        palm_facing=palm_facing,
        conf=conf,
    )
