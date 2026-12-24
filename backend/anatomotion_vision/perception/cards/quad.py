"""Find the card's four corners, and from them its pose in the room.

Two jobs, one piece of geometry.

**Verification.** The classifier alone is not safe to act on. Trained on
synthesised photographs, it called an empty room "heart" on 81 % of frames -
and acting on that walks a student into a lesson nobody asked for. So a
classification is only believed when the picture actually contains a card:
a convex quadrilateral, of roughly the right shape, in the colour the card is
supposed to be. A room has no such thing in it; a card always does.

**Pose.** Those same four corners, with the card's real size, are exactly what
``solvePnP`` needs. So the card is an AR marker - a better one than the ArUco
pattern, because it is the object the student is already holding and it carries
its own meaning. Showing the heart card puts the heart in your hand.

## How the corners are found

The card is a wide band of one saturated colour around a white panel. That band
is the most reliable thing in the picture at webcam resolution, and we know
which colour to look for because the classifier just said which card it is - so
the search is for *that* hue, not for "a rectangle".

1. crop the classifier's box, with a margin, since its box is loose;
2. mask pixels whose hue is near the expected one and which are saturated
   enough to be the band rather than a shadow;
3. close a small copy of the mask, so the white panel does not split the ring in
   two, and take the largest blob;
4. take the convex hull of the full-resolution mask inside that blob;
5. fit a quadrilateral to the hull, loosening the tolerance until exactly four
   corners come out;
6. check it: convex, big enough, and not an absurd shape.

Step 5 is the only subtle one. A fixed ``approxPolyDP`` epsilon gives three
corners on one frame and six on the next, so instead the epsilon is swept and
the first value that yields four is taken.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from ..anchor.base import AnchorPose, Intrinsics, mirror_pose_x, rotation_to_quaternion

#: The band colour of each card, in BGR, straight from `training/make_cards.py`.
#: If the cards are redrawn these must move with them.
CARD_BGR: dict[str, tuple[int, int, int]] = {
    "heart": (50, 40, 198),
    "brain": (196, 61, 102),
    "lungs": (194, 103, 24),
    "liver": (10, 126, 189),
    "kidney": (94, 131, 14),
    "arm": (18, 83, 191),
}

#: Width / height of a card as drawn (600 x 800).
CARD_ASPECT = 0.75

#: Longest side of the mask while the ring is being closed, in pixels.
CLOSE_SIDE = 240


@dataclass(frozen=True)
class QuadConfig:
    #: How much to grow the classifier's box before looking. Its box is loose.
    margin: float = 0.35
    #: Maximum hue distance from the card's colour, in OpenCV degrees (0..179).
    hue_tol: float = 18.0
    min_sat: int = 70
    min_val: int = 45
    #: The band must cover at least this share of the search window.
    min_fill: float = 0.04
    #: The quad must cover at least this share of its own convex hull, or it is
    #: not really a quadrilateral.
    min_solidity: float = 0.80
    #: Accepted width/height of the fitted box. Generous, because perspective
    #: and rotation change it a lot, but not unbounded - a long thin smear of
    #: the right colour is not a card.
    min_aspect: float = 0.35
    max_aspect: float = 1.9
    #: The card's real height, in metres. A phone held up is about this.
    card_height_m: float = 0.12
    fov_deg: float = 60.0

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> QuadConfig:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


def _hue_of(bgr: tuple[int, int, int]) -> float:
    patch = np.array([[list(bgr)]], dtype=np.uint8)
    return float(cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)[0, 0, 0])


def _order_corners(points: np.ndarray) -> np.ndarray:
    """Clockwise from the top-left, so `solvePnP` gets a consistent ordering."""
    centre = points.mean(axis=0)
    angles = np.arctan2(points[:, 1] - centre[1], points[:, 0] - centre[0])
    ordered = points[np.argsort(angles)]
    # Start at the corner closest to the top-left of the bounding box.
    start = int(np.argmin(ordered[:, 0] + ordered[:, 1]))
    return np.roll(ordered, -start, axis=0)


def _fit_quad(hull: np.ndarray) -> np.ndarray | None:
    """Sweep the epsilon until approxPolyDP gives exactly four corners."""
    perimeter = cv2.arcLength(hull, True)
    if perimeter <= 0:
        return None
    for fraction in (0.01, 0.02, 0.03, 0.04, 0.05, 0.07, 0.09, 0.12):
        approx = cv2.approxPolyDP(hull, fraction * perimeter, True)
        if len(approx) == 4:
            return approx.reshape(4, 2).astype(np.float64)
    return None


def find_card_quad(
    bgr: np.ndarray, box: tuple[float, float, float, float], organ: str, cfg: QuadConfig
) -> np.ndarray | None:
    """The card's four corners in frame pixels, or None if there is no card there.

    `box` is the classifier's (cx, cy, w, h) in fractions of the frame.
    """
    colour = CARD_BGR.get(organ)
    if colour is None:
        return None
    h, w = bgr.shape[:2]
    cx, cy, bw, bh = box
    grow = 1.0 + cfg.margin
    x0 = int(max(0, (cx - bw * grow / 2) * w))
    x1 = int(min(w, (cx + bw * grow / 2) * w))
    y0 = int(max(0, (cy - bh * grow / 2) * h))
    y1 = int(min(h, (cy + bh * grow / 2) * h))
    if x1 - x0 < 12 or y1 - y0 < 12:
        return None

    roi = bgr[y0:y1, x0:x1]
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
    # Hue is circular: 179 and 0 are neighbours, which matters for the red card.
    # A lookup table per channel does the same test as arithmetic, much faster.
    levels = np.arange(256)
    delta = np.abs(levels - _hue_of(colour))
    near = np.minimum(delta, 180 - delta) <= cfg.hue_tol
    table = np.stack([near, levels >= cfg.min_sat, levels >= cfg.min_val], axis=1).astype(np.uint8) * 255
    mask = cv2.inRange(cv2.LUT(hsv, table.reshape(256, 1, 3)), (255, 255, 255), (255, 255, 255))
    if mask.mean() < cfg.min_fill * 255:
        return None

    # Close the ring: without this the white panel splits the band into pieces.
    # The kernel grows with the card, so at full resolution this one step took
    # tens of milliseconds on a card held close. Closing only decides which
    # pixels belong together, so it runs on a small copy of the mask ...
    shrink = min(1.0, CLOSE_SIDE / max(mask.shape))
    small = cv2.resize(mask, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA) if shrink < 1 else mask
    small = np.where(small >= 128, 255, 0).astype(np.uint8)
    side = max(3, int(0.06 * max(small.shape)) | 1)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (side, side))
    small = cv2.morphologyEx(small, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(small, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    largest = max(contours, key=cv2.contourArea)
    if cv2.contourArea(largest) < cfg.min_fill * small.size:
        return None

    # ... and the corners still come from the full-resolution pixels inside it.
    region = np.zeros_like(small)
    cv2.drawContours(region, [largest], -1, 255, cv2.FILLED)
    if shrink < 1:
        region = cv2.dilate(region, np.ones((3, 3), np.uint8))  # keep the edge pixels that shrinking lost
        region = cv2.resize(region, (mask.shape[1], mask.shape[0]), interpolation=cv2.INTER_NEAREST)
    outlines, _ = cv2.findContours(cv2.bitwise_and(mask, region), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not outlines:
        return None
    contour = np.concatenate(outlines)

    hull = cv2.convexHull(contour)
    quad = _fit_quad(hull)
    if quad is None:
        return None
    if not cv2.isContourConvex(quad.astype(np.float32).reshape(4, 1, 2)):
        return None

    quad_area = cv2.contourArea(quad.astype(np.float32))
    hull_area = cv2.contourArea(hull)
    if hull_area <= 0 or quad_area / hull_area < cfg.min_solidity:
        return None

    (_, _), (rw, rh), _ = cv2.minAreaRect(quad.astype(np.float32))
    if rw <= 1 or rh <= 1:
        return None
    aspect = min(rw, rh) / max(rw, rh)
    if not (cfg.min_aspect <= aspect <= cfg.max_aspect):
        return None

    quad[:, 0] += x0
    quad[:, 1] += y0
    return _order_corners(quad)


def pose_from_quad(
    quad: np.ndarray, frame_shape: tuple[int, ...], cfg: QuadConfig, mirrored: bool = True
) -> AnchorPose | None:
    """Turn four image corners into a 6-DoF pose.

    `SOLVEPNP_IPPE` is the planar solver: the card is flat, and telling the
    solver so is both faster and far more stable than the general case with
    only four points.

    `mirrored` says the frame is the selfie view the service produces, which it
    is everywhere in this app. A mirrored image is a **left-handed** view of
    the world and `solvePnP` assumes a right-handed one, so solving on mirrored
    pixels returns a pose of the wrong chirality - an organ turned inside out,
    which looks almost right and is backwards. The corners are un-mirrored
    before solving and the answer is reflected after, because the picture it
    will be drawn over is still the mirrored one.
    """
    h, w = frame_shape[:2]
    if mirrored:
        quad = quad.copy()
        quad[:, 0] = (w - 1) - quad[:, 0]
        # Reflecting reverses the winding, so the corners have to be put back
        # in order or object point i stops corresponding to image point i.
        quad = _order_corners(quad)
    half_h = cfg.card_height_m / 2
    half_w = half_h * CARD_ASPECT
    # Clockwise from the top-left, in the card's own plane (z = 0).
    object_points = np.array(
        [
            [-half_w, -half_h, 0.0],
            [half_w, -half_h, 0.0],
            [half_w, half_h, 0.0],
            [-half_w, half_h, 0.0],
        ],
        dtype=np.float64,
    )
    intrinsics = Intrinsics(w, h, cfg.fov_deg)
    try:
        ok, rvec, tvec = cv2.solvePnP(
            object_points,
            quad.astype(np.float64).reshape(4, 2),
            intrinsics.matrix,
            intrinsics.distortion,
            flags=cv2.SOLVEPNP_IPPE,
        )
    except cv2.error:
        return None
    if not ok:
        return None

    rotation, _ = cv2.Rodrigues(rvec)
    edge = float(np.linalg.norm(quad[0] - quad[1]))
    conf = float(np.clip(edge / (0.10 * w) if w else 0.0, 0.2, 1.0))
    distance = float(np.linalg.norm(tvec))
    if not math.isfinite(distance) or not 0.05 < distance < 5.0:
        return None  # a solution that puts the card inside the lens is not one

    position = tuple(float(v) for v in tvec.flatten())
    quaternion = rotation_to_quaternion(rotation)
    if mirrored:
        position, quaternion = mirror_pose_x(position, quaternion)  # type: ignore[arg-type]
    return AnchorPose(
        source="card",
        position=position,  # type: ignore[arg-type]
        quaternion=quaternion,
        size_m=cfg.card_height_m,
        conf=conf,
        id=None,
    )
