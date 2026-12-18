"""The camera maths behind the AR anchor (Phase IV item 3).

The anchor itself is the organ card; its detection, pose and smoothing are
tested in `test_cards.py`. What is here is the part that is not specific to any
target and is easy to get subtly wrong: the pinhole camera, the rotation-to-
quaternion conversion, and the reflection that accounts for the camera image
being mirrored.
"""

import math

import cv2
import numpy as np
import pytest

from anatomotion_vision.perception.anchor import Intrinsics, rotation_to_quaternion

W, H = 1280, 720
FOV = 60.0


# ---- camera maths ----------------------------------------------------------


def test_focal_length_follows_the_field_of_view():
    narrow = Intrinsics(W, H, 40.0).focal
    wide = Intrinsics(W, H, 90.0).focal
    assert narrow > wide, "a narrower field of view means a longer focal length"
    assert Intrinsics(W, H, 90.0).focal == pytest.approx(W / 2, rel=1e-6)


def test_the_principal_point_is_the_centre_of_the_frame():
    m = Intrinsics(W, H, FOV).matrix
    assert (m[0, 2], m[1, 2]) == (W / 2, H / 2)


def test_quaternion_of_no_rotation_is_identity():
    x, y, z, w = rotation_to_quaternion(np.eye(3))
    assert (x, y, z) == pytest.approx((0.0, 0.0, 0.0), abs=1e-9)
    assert w == pytest.approx(1.0)


@pytest.mark.parametrize("degrees", [1, 45, 90, 179, 180])
def test_quaternion_round_trips_through_a_rotation_matrix(degrees):
    # 180 degrees is the case the naive formula divides by zero on.
    rvec = np.array([0.0, 0.0, math.radians(degrees)])
    r, _ = cv2.Rodrigues(rvec)
    q = rotation_to_quaternion(r)
    assert sum(v * v for v in q) == pytest.approx(1.0, abs=1e-9)
    # Rebuild the matrix from the quaternion and compare.
    x, y, z, w = q
    rebuilt = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    assert np.allclose(rebuilt, r, atol=1e-6)


# ---- the marker image ---------------------------------------------------------


def test_mirroring_a_pose_flips_x_and_leaves_depth_alone():
    """The camera image is mirrored, so a pose solved from it has to be
    reflected before it is drawn over that same mirrored picture."""
    from anatomotion_vision.perception.anchor import mirror_pose_x

    position, quaternion = mirror_pose_x((0.2, -0.1, 0.5), (0.0, 0.0, 0.0, 1.0))
    assert position == (-0.2, -0.1, 0.5)
    assert quaternion == (0.0, -0.0, -0.0, 1.0)


def test_mirroring_twice_is_the_identity():
    from anatomotion_vision.perception.anchor import mirror_pose_x

    p0, q0 = (0.3, 0.2, 0.9), (0.1, 0.2, 0.3, 0.927)
    p1, q1 = mirror_pose_x(p0, q0)
    p2, q2 = mirror_pose_x(p1, q1)
    assert p2 == pytest.approx(p0)
    assert q2 == pytest.approx(q0)


def test_mirroring_reverses_the_handedness_of_a_rotation():
    """The whole point: a mirrored pose is the *other* chirality, which is what
    made the AR organ look turned inside out."""
    import numpy as np

    from anatomotion_vision.perception.anchor import mirror_pose_x, rotation_to_quaternion

    # A rotation of 40 degrees about the y axis.
    a = np.deg2rad(40)
    rot = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    q = rotation_to_quaternion(rot)
    _, mirrored = mirror_pose_x((0.0, 0.0, 1.0), q)
    # Reflection across x turns a +40 degree yaw into a -40 degree one.
    assert mirrored[1] == pytest.approx(-q[1])
    assert mirrored[3] == pytest.approx(q[3])
