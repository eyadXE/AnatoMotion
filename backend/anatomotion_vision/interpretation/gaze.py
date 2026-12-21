"""Gaze estimation and its per-user calibration (Phase IV item 8).

Where someone is looking, from the same face landmarks items 6 and 7 use - so
it costs nothing extra per frame.

## The features

MediaPipe's refined face mesh includes the **irises** (landmarks 468-477). For
each eye, how far the iris sits between the two eye corners says where that eye
is pointing, as a number that does not depend on how big the face is in the
image:

    u = (iris.x - inner.x) / (outer.x - inner.x)

Eyes alone are not enough: you can look at the same point with your eyes
centred and your head turned. So the feature vector also carries a cheap head
pose - how far the nose sits from the midpoint of the eyes, horizontally and
vertically - plus a bias term:

    [u_left, v_left, u_right, v_right, head_x, head_y, 1]

## The mapping

Those seven numbers are mapped to a point on screen by **ridge regression**,
fitted per user from the calibration dots:

    W = (XᵀX + λI)⁻¹ XᵀY

Ridge rather than plain least squares because five calibration points is barely
more than the seven unknowns, so the plain solution is unstable - λ keeps the
weights small and the fit sane. It is a dozen lines of numpy, with no training
and no dependency.

## The honest limit

Webcam gaze is good to roughly a hand's width on screen: enough to know you are
looking at *the model* versus *the info panel* versus *the legend*, nowhere near
enough to know which pixel. Everything built on this works in **regions**, never
points, and gaze never selects anything - that would be the textbook Midas-touch
failure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

import numpy as np

# Refined face-mesh landmark indices.
LEFT_IRIS = 468
RIGHT_IRIS = 473
LEFT_EYE_OUTER, LEFT_EYE_INNER = 33, 133
RIGHT_EYE_INNER, RIGHT_EYE_OUTER = 362, 263
LEFT_EYE_TOP, LEFT_EYE_BOTTOM = 159, 145
RIGHT_EYE_TOP, RIGHT_EYE_BOTTOM = 386, 374
NOSE_TIP = 1

N_FEATURES = 7


def gaze_features(landmarks: np.ndarray) -> np.ndarray | None:
    """The seven numbers the mapping is fitted on, or None if the mesh is unusable."""
    if landmarks is None or len(landmarks) <= RIGHT_IRIS + 4:
        return None

    def ratio(iris: int, inner: int, outer: int, top: int, bottom: int) -> tuple[float, float] | None:
        span_x = landmarks[outer][0] - landmarks[inner][0]
        span_y = landmarks[bottom][1] - landmarks[top][1]
        if abs(span_x) < 1e-6 or abs(span_y) < 1e-6:
            return None
        u = (landmarks[iris][0] - landmarks[inner][0]) / span_x
        v = (landmarks[iris][1] - landmarks[top][1]) / span_y
        return float(u), float(v)

    left = ratio(LEFT_IRIS, LEFT_EYE_INNER, LEFT_EYE_OUTER, LEFT_EYE_TOP, LEFT_EYE_BOTTOM)
    right = ratio(RIGHT_IRIS, RIGHT_EYE_INNER, RIGHT_EYE_OUTER, RIGHT_EYE_TOP, RIGHT_EYE_BOTTOM)
    if left is None or right is None:
        return None

    # Cheap head pose: where the nose sits relative to the eye midpoint,
    # scaled by the distance between the eyes so it is size-invariant.
    eye_mid_x = (landmarks[LEFT_EYE_OUTER][0] + landmarks[RIGHT_EYE_OUTER][0]) / 2
    eye_mid_y = (landmarks[LEFT_EYE_OUTER][1] + landmarks[RIGHT_EYE_OUTER][1]) / 2
    eye_span = abs(landmarks[RIGHT_EYE_OUTER][0] - landmarks[LEFT_EYE_OUTER][0])
    if eye_span < 1e-6:
        return None
    head_x = (landmarks[NOSE_TIP][0] - eye_mid_x) / eye_span
    head_y = (landmarks[NOSE_TIP][1] - eye_mid_y) / eye_span

    return np.array([left[0], left[1], right[0], right[1], head_x, head_y, 1.0], dtype=np.float64)


def fit_mapping(features: Sequence[np.ndarray], targets: Sequence[tuple[float, float]], ridge: float = 1e-3) -> np.ndarray:
    """Ridge regression from features to screen points. Returns a 7x2 matrix."""
    x = np.asarray(features, dtype=np.float64)
    y = np.asarray(targets, dtype=np.float64)
    if x.ndim != 2 or x.shape[0] != y.shape[0] or x.shape[0] == 0:
        raise ValueError("need one feature vector per calibration target")
    penalty = ridge * np.eye(x.shape[1])
    penalty[-1, -1] = 0.0  # never penalise the bias term
    return np.linalg.solve(x.T @ x + penalty, x.T @ y)


@dataclass
class GazeCalibration:
    """A fitted per-user mapping, small enough to store in their profile."""

    weights: list[list[float]] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return len(self.weights) == N_FEATURES and all(len(row) == 2 for row in self.weights)

    #: The prediction is allowed this far outside the screen before it is
    #: capped. Looking away is the signal the quiz monitor needs (R5), so the
    #: estimate must be able to leave 0..1 - it used to be clamped to the
    #: screen, which made "they looked away" indistinguishable from "they
    #: looked at the edge". It is still capped, because a linear fit
    #: extrapolating to x = 40 is noise, not a measurement.
    OUTSIDE = 1.0

    def predict(self, features: np.ndarray) -> tuple[float, float] | None:
        if not self.ready or features is None:
            return None
        point = features @ np.asarray(self.weights, dtype=np.float64)
        lo, hi = -self.OUTSIDE, 1.0 + self.OUTSIDE
        return float(np.clip(point[0], lo, hi)), float(np.clip(point[1], lo, hi))

    @classmethod
    def from_samples(
        cls, samples: Sequence[tuple[np.ndarray, tuple[float, float]]], ridge: float = 1e-3
    ) -> "GazeCalibration":
        features = [f for f, _ in samples]
        targets = [t for _, t in samples]
        return cls(weights=fit_mapping(features, targets, ridge).tolist())


class GazeEstimator:
    """Features in, a smoothed screen point out."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = dict(config or {})
        #: Exponential smoothing. Gaze is saccadic, so a raw estimate hops about;
        #: what the adaptations and the heatmap want is where attention rests.
        self.smoothing: float = cfg.get("smoothing", 0.35)
        self.calibration = GazeCalibration()
        self._point: tuple[float, float] | None = None

    def set_calibration(self, weights: list[list[float]] | None) -> None:
        self.calibration = GazeCalibration(weights or [])
        self._point = None

    @property
    def calibrated(self) -> bool:
        return self.calibration.ready

    def update(self, landmarks: np.ndarray | None) -> tuple[float, float] | None:
        if landmarks is None:
            self._point = None
            return None
        raw = self.calibration.predict(gaze_features(landmarks))
        if raw is None:
            self._point = None
            return None
        if self._point is None:
            self._point = raw
        else:
            k = self.smoothing
            self._point = (self._point[0] + (raw[0] - self._point[0]) * k, self._point[1] + (raw[1] - self._point[1]) * k)
        return self._point


#: Screen regions, as (x0, y0, x1, y1) in fractions of the viewport. Gaze is
#: only ever reported as one of these: it is nowhere near pixel-accurate, and a
#: design that pretended otherwise would fall apart in the demo.
REGIONS: dict[str, tuple[float, float, float, float]] = {
    "topbar": (0.0, 0.0, 1.0, 0.12),
    "legend": (0.0, 0.88, 1.0, 1.0),
    "panel": (0.62, 0.12, 1.0, 0.88),
    "model": (0.0, 0.12, 0.62, 0.88),
}


def fit_error(calibration: "GazeCalibration", samples) -> float:
    """Mean distance between where the fit lands and where the dot really was.

    In fractions of the screen, so 0.1 means "a tenth of the screen out on
    average". This is measured on the calibration samples themselves, so it is
    optimistic - it is a floor on the error, not an estimate of it. That is
    enough for its job, which is to catch a fit that is hopeless rather than to
    grade a good one.
    """
    import math

    total, n = 0.0, 0
    for features, target in samples:
        predicted = calibration.predict(features)
        if predicted is None:
            continue
        total += math.dist(predicted, target)
        n += 1
    return total / n if n else float("inf")


def on_screen(point: tuple[float, float] | None) -> bool:
    """Is the gaze estimate inside the screen at all.

    `region_at` already returns None outside, but None also means "between two
    regions", so the quiz monitor needs this said plainly.
    """
    if point is None:
        return False
    x, y = point
    return 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0


def region_at(point: tuple[float, float] | None) -> str | None:
    """Which part of the interface a gaze point falls in."""
    if point is None:
        return None
    x, y = point
    for name, (x0, y0, x1, y1) in REGIONS.items():
        if x0 <= x <= x1 and y0 <= y <= y1:
            return name
    return None
