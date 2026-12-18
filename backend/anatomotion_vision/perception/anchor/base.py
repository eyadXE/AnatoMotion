"""What an AR anchor is, and the camera maths both providers share.

An **anchor** is a thing in the real world the virtual organ is attached to.
Two providers implement it, the same way the pen has a colour detector and a
YOLO detector behind one interface:

* :class:`~.marker.MarkerAnchor` - a printed (or on-screen) ArUco marker. Gives
  a true 6-degree-of-freedom pose, so turning the card turns the heart, and
  because the marker's real size is known the organ can be drawn at life size.
* the **organ card** - the same card that opens a module. Its four corners come
  from :mod:`~..cards.quad`, and its real size is known, so it gives a true
  6-DoF pose like the ArUco marker does. It is the better marker of the two for
  a lecture, because it is the object the student is already holding and it
  carries its own meaning: show the heart card, hold the heart.
* :class:`~.palm.PalmAnchor` - the open palm, from the hand landmarks we already
  compute. Rougher, but needs no marker at all.

Poses are in **OpenCV camera coordinates**: the origin at the camera, +X right,
+Y **down**, +Z into the scene, in metres. three.js uses +Y up and +Z towards
the viewer, so the browser flips two axes; that conversion has its own test,
because getting it wrong is the classic way an AR overlay ends up mirrored.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np


@dataclass(frozen=True)
class Intrinsics:
    """A pinhole camera, from the frame size and the horizontal field of view.

    A proper chessboard calibration would be more accurate, but for an object
    floating on a marker the error is far below what anyone can see, and asking
    a student to calibrate their webcam before a lecture is not a design.
    """

    width: int
    height: int
    fov_deg: float = 60.0

    @property
    def focal(self) -> float:
        return (self.width / 2) / math.tan(math.radians(self.fov_deg) / 2)

    @property
    def matrix(self) -> np.ndarray:
        f = self.focal
        return np.array(
            [[f, 0.0, self.width / 2], [0.0, f, self.height / 2], [0.0, 0.0, 1.0]],
            dtype=np.float64,
        )

    @property
    def distortion(self) -> np.ndarray:
        # Webcams are close enough to pinhole at this scale; no distortion model.
        return np.zeros((4, 1), dtype=np.float64)


def mirror_pose_x(
    position: tuple[float, float, float], quaternion: tuple[float, float, float, float]
) -> tuple[tuple[float, float, float], tuple[float, float, float, float]]:
    """Reflect a pose across the YZ plane.

    **Why any of this is needed.** The service mirrors the camera image, because
    an interface where moving your hand right moves the cursor left is unusable.
    But `solvePnP` assumes a right-handed camera, and a mirrored image is a
    left-handed view of the world - so feeding it mirrored pixels returns a pose
    whose *chirality* is wrong. On screen that is an organ turned inside out:
    it looks almost right, and it is backwards.

    The fix has two halves and both are required. The corners are un-mirrored
    before solving, which gives the true pose in real camera coordinates; then
    that pose is reflected here, because the picture it will be drawn over is
    still the mirrored one.

    Reflecting across x negates the x of the position, and negates the y and z
    of the quaternion - which is the standard result for conjugating a rotation
    by `diag(-1, 1, 1)`.
    """
    x, y, z = position
    qx, qy, qz, qw = quaternion
    return (-x, y, z), (qx, -qy, -qz, qw)


@dataclass(frozen=True)
class AnchorPose:
    """Where the organ should sit, in camera space."""

    source: Literal["marker", "card", "palm"]
    position: tuple[float, float, float]  # metres
    quaternion: tuple[float, float, float, float]  # x, y, z, w
    #: The real-world size this pose is based on, in metres: the marker's edge
    #: or the palm's width. The browser scales the organ against it.
    size_m: float
    conf: float
    id: int | None = None

    def as_dict(self) -> dict:
        return {
            "source": self.source,
            "id": self.id,
            "position": [round(v, 5) for v in self.position],
            "quaternion": [round(v, 5) for v in self.quaternion],
            "sizeM": round(self.size_m, 4),
            "conf": round(self.conf, 3),
        }


def rotation_to_quaternion(r: np.ndarray) -> tuple[float, float, float, float]:
    """3x3 rotation matrix to a unit quaternion (x, y, z, w).

    Shepperd's method: pick whichever of the four components is largest to
    divide by, which avoids the numerical blow-up the naive formula hits when a
    rotation approaches 180°.
    """
    m = np.asarray(r, dtype=np.float64)
    trace = float(m[0, 0] + m[1, 1] + m[2, 2])
    if trace > 0.0:
        s = math.sqrt(trace + 1.0) * 2.0
        w = 0.25 * s
        x = (m[2, 1] - m[1, 2]) / s
        y = (m[0, 2] - m[2, 0]) / s
        z = (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2.0
        w = (m[2, 1] - m[1, 2]) / s
        x = 0.25 * s
        y = (m[0, 1] + m[1, 0]) / s
        z = (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2.0
        w = (m[0, 2] - m[2, 0]) / s
        x = (m[0, 1] + m[1, 0]) / s
        y = 0.25 * s
        z = (m[1, 2] + m[2, 1]) / s
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2.0
        w = (m[1, 0] - m[0, 1]) / s
        x = (m[0, 2] + m[2, 0]) / s
        y = (m[1, 2] + m[2, 1]) / s
        z = 0.25 * s
    n = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    return (x / n, y / n, z / n, w / n)
