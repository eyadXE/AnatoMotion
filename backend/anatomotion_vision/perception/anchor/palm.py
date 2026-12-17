"""Palm anchor: the organ floats above an open hand (Phase IV item 3).

The fallback for when no marker is in view. It reuses the hand landmarks the
pipeline already computes, so it costs nothing and needs no printout - you hold
your hand up and the heart sits in it.

How the pose is built:

* **Where.** The palm's width in the image, against a typical real palm width
  (~8.5 cm), gives the distance by the pinhole relation ``z = f · W / w``.
  With z known, the palm centre's pixel position back-projects to a 3D point.
* **Which way.** Three landmarks - the wrist, the index knuckle and the little-
  finger knuckle - are not collinear, so they define a plane. Their cross
  product is the palm's normal, and Gram-Schmidt turns that into an orthonormal
  basis, which is a rotation matrix.

It is rougher than a marker: the depth depends on an assumed hand size, and the
normal is noisy because the three landmarks are close together. Good enough to
hold an organ; not good enough to claim it is registered to the millimetre.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .base import AnchorPose, Intrinsics, rotation_to_quaternion

WRIST, INDEX_MCP, PINKY_MCP = 0, 5, 17


class PalmAnchor:
    source = "palm"

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = dict(config or {})
        self.palm_width_m: float = float(cfg.get("palm_width_mm", 85)) / 1000.0
        self.fov_deg: float = cfg.get("fov_deg", 60.0)
        #: How far above the palm the organ floats, as a fraction of palm width.
        self.lift: float = cfg.get("lift", 0.6)

    def from_landmarks(self, landmarks: np.ndarray, width: int, height: int) -> AnchorPose | None:
        """Pose from one hand's 21 landmarks (normalized image coordinates)."""
        if landmarks is None or len(landmarks) < 21:
            return None
        intrinsics = Intrinsics(width, height, self.fov_deg)
        f = intrinsics.focal

        wrist = np.array([landmarks[WRIST][0] * width, landmarks[WRIST][1] * height])
        index = np.array([landmarks[INDEX_MCP][0] * width, landmarks[INDEX_MCP][1] * height])
        pinky = np.array([landmarks[PINKY_MCP][0] * width, landmarks[PINKY_MCP][1] * height])

        knuckle_span_px = float(np.linalg.norm(index - pinky))
        if knuckle_span_px < 1e-3:
            return None
        # Pinhole: an object of known width W at distance z spans f*W/z pixels.
        z = f * self.palm_width_m / knuckle_span_px

        centre_px = (wrist + index + pinky) / 3.0
        x = (centre_px[0] - width / 2) * z / f
        y = (centre_px[1] - height / 2) * z / f

        # Orthonormal basis from the three landmarks, back-projected to 3D.
        def to_3d(p: np.ndarray) -> np.ndarray:
            return np.array([(p[0] - width / 2) * z / f, (p[1] - height / 2) * z / f, z])

        across = to_3d(index) - to_3d(pinky)  # little finger -> index: the palm's x
        along = to_3d(wrist) - to_3d(index)  # knuckles -> wrist: roughly the palm's y
        normal = np.cross(across, along)
        if np.linalg.norm(normal) < 1e-9 or np.linalg.norm(across) < 1e-9:
            return None
        ex = across / np.linalg.norm(across)
        ez = normal / np.linalg.norm(normal)
        ey = np.cross(ez, ex)  # already unit: ez and ex are orthonormal
        rotation = np.column_stack((ex, ey, ez))

        # Float the organ off the palm, along its normal, so it is not buried in the hand.
        offset = ez * (self.palm_width_m * self.lift)
        position = (float(x + offset[0]), float(y + offset[1]), float(z + offset[2]))
        return AnchorPose(
            source="palm",
            position=position,
            quaternion=rotation_to_quaternion(rotation),
            size_m=self.palm_width_m,
            conf=0.5,  # always less trusted than a marker
        )
