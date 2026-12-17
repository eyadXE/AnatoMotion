"""ArUco marker anchor: a true 6-degree-of-freedom pose (Phase IV item 3).

A square marker of **known real size** gives everything AR needs. Its four
corners in the image, matched against the four corners of a square of that size
in the world, are enough for `solvePnP` to recover where the card is and which
way it faces. Because the size is known, the pose is in **metres**, so the
organ can be drawn at life size - a real heart is about 12 cm, and seeing that
in someone's hand is worth more to an anatomy class than a tidy fit.

`IPPE_SQUARE` is the solver for exactly this case (four coplanar points on a
square); it is both faster and better conditioned than the general iterative
solver.

**Tuned for a marker shown on a phone screen**, which is how it will be used:
screens are glossy and backlit, so the detector uses a wider range of
thresholding windows than the default and sub-pixel corner refinement.
"""

from __future__ import annotations

import logging
from typing import Any

import cv2
import numpy as np

from .base import AnchorPose, Intrinsics, rotation_to_quaternion

log = logging.getLogger(__name__)

DICTIONARIES = {
    "4x4_50": cv2.aruco.DICT_4X4_50,
    "5x5_50": cv2.aruco.DICT_5X5_50,
    "6x6_250": cv2.aruco.DICT_6X6_250,
}


def make_marker_image(dictionary: str = "4x4_50", marker_id: int = 7, pixels: int = 800, border: int = 80) -> np.ndarray:
    """A printable marker image, with a white quiet zone around it.

    The quiet zone is not decoration: without a clear border the detector cannot
    find the marker's outline.
    """
    d = cv2.aruco.getPredefinedDictionary(DICTIONARIES.get(dictionary, cv2.aruco.DICT_4X4_50))
    marker = cv2.aruco.generateImageMarker(d, marker_id, pixels)
    out = np.full((pixels + 2 * border, pixels + 2 * border), 255, dtype=np.uint8)
    out[border : border + pixels, border : border + pixels] = marker
    return out


class MarkerAnchor:
    source = "marker"

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = dict(config or {})
        self.dictionary_name: str = cfg.get("dictionary", "4x4_50")
        self.marker_id: int | None = cfg.get("marker_id", 7)
        self.size_m: float = float(cfg.get("marker_mm", 80)) / 1000.0
        self.fov_deg: float = cfg.get("fov_deg", 60.0)

        dictionary = cv2.aruco.getPredefinedDictionary(
            DICTIONARIES.get(self.dictionary_name, cv2.aruco.DICT_4X4_50)
        )
        params = cv2.aruco.DetectorParameters()
        # A marker held up on a phone screen is backlit and glossy: widen the
        # adaptive thresholding sweep and refine the corners to sub-pixel.
        params.adaptiveThreshWinSizeMin = 3
        params.adaptiveThreshWinSizeMax = 43
        params.adaptiveThreshWinSizeStep = 8
        params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        params.minMarkerPerimeterRate = 0.02
        self.detector = cv2.aruco.ArucoDetector(dictionary, params)

        half = self.size_m / 2
        # Marker corners in its own frame, in the order ArUco returns them:
        # top-left, top-right, bottom-right, bottom-left, lying in z = 0.
        self.object_points = np.array(
            [[-half, half, 0.0], [half, half, 0.0], [half, -half, 0.0], [-half, -half, 0.0]],
            dtype=np.float64,
        )

    def detect(self, bgr: np.ndarray) -> AnchorPose | None:
        """Find the marker and solve for its pose, or None if it is not in view."""
        h, w = bgr.shape[:2]
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        corners, ids, _ = self.detector.detectMarkers(gray)
        if ids is None or len(ids) == 0:
            return None

        flat = ids.flatten().tolist()
        index = 0
        if self.marker_id is not None and self.marker_id in flat:
            index = flat.index(self.marker_id)
        elif self.marker_id is not None:
            return None  # a different marker is in view; not ours

        image_points = np.asarray(corners[index], dtype=np.float64).reshape(4, 2)
        intrinsics = Intrinsics(w, h, self.fov_deg)
        ok, rvec, tvec = cv2.solvePnP(
            self.object_points,
            image_points,
            intrinsics.matrix,
            intrinsics.distortion,
            flags=cv2.SOLVEPNP_IPPE_SQUARE,
        )
        if not ok:
            return None

        rotation, _ = cv2.Rodrigues(rvec)
        position = tuple(float(v) for v in tvec.flatten())
        # How square the marker looks is a decent proxy for how much to trust it:
        # a very oblique or tiny marker gives a shakier pose.
        side = float(np.linalg.norm(image_points[0] - image_points[1]))
        conf = float(np.clip(side / (0.12 * w) if w else 0.0, 0.2, 1.0))
        return AnchorPose(
            source="marker",
            position=position,  # type: ignore[arg-type]
            quaternion=rotation_to_quaternion(rotation),
            size_m=self.size_m,
            conf=conf,
            id=int(flat[index]),
        )
