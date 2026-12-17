"""AR anchors: camera maths, marker pose recovery, and the palm fallback.

The marker tests are a round trip: put a marker at a pose we chose, render what
the camera would see with `projectPoints`, then detect and solve - and check we
get our pose back. That exercises the real detector and the real solver with no
webcam.
"""

import math

import cv2
import numpy as np
import pytest

from anatomotion_vision.perception.anchor import Intrinsics, MarkerAnchor, PalmAnchor, rotation_to_quaternion
from anatomotion_vision.perception.anchor.marker import make_marker_image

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


def test_the_printable_marker_has_a_white_quiet_zone():
    img = make_marker_image("4x4_50", 7, 400, border=40)
    assert img.shape == (480, 480)
    assert int(img[0, 0]) == 255 and int(img[-1, -1]) == 255


# ---- marker pose: render, detect, solve ------------------------------------------


def render_marker(size_m: float, rvec: np.ndarray, tvec: np.ndarray, marker_id: int = 7) -> np.ndarray:
    """What the camera would see with the marker at (rvec, tvec)."""
    intr = Intrinsics(W, H, FOV)
    half = size_m / 2
    corners_3d = np.array(
        [[-half, half, 0.0], [half, half, 0.0], [half, -half, 0.0], [-half, -half, 0.0]],
        dtype=np.float64,
    )
    projected, _ = cv2.projectPoints(corners_3d, rvec, tvec, intr.matrix, intr.distortion)
    projected = projected.reshape(4, 2).astype(np.float32)
    # The marker's own frame has +Y up; the camera's has +Y down. So the object
    # point OpenCV calls "top-left" lands at the bottom of the image. Pair the
    # marker picture with the corners the right way up, or we would render a
    # vertically mirrored marker - which is not a valid marker at all.
    projected = projected[[3, 2, 1, 0]]

    marker = cv2.cvtColor(make_marker_image("4x4_50", marker_id, 400, border=60), cv2.COLOR_GRAY2BGR)
    mh, mw = marker.shape[:2]
    pad = 60 / (400 + 120)  # the quiet zone as a fraction of the image
    src_inner = np.array(
        [[pad * mw, pad * mh], [(1 - pad) * mw, pad * mh], [(1 - pad) * mw, (1 - pad) * mh], [pad * mw, (1 - pad) * mh]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(src_inner, projected)
    frame = np.full((H, W, 3), 255, dtype=np.uint8)
    warped = cv2.warpPerspective(marker, matrix, (W, H), borderValue=(255, 255, 255))
    mask = cv2.warpPerspective(
        np.full((mh, mw), 255, np.uint8), matrix, (W, H), flags=cv2.INTER_NEAREST, borderValue=0
    )
    frame[mask > 0] = warped[mask > 0]
    return frame


@pytest.fixture
def anchor():
    return MarkerAnchor({"dictionary": "4x4_50", "marker_id": 7, "marker_mm": 80, "fov_deg": FOV})


@pytest.mark.parametrize("distance", [0.35, 0.6, 1.0])
def test_the_recovered_distance_matches_where_we_put_it(anchor, distance):
    frame = render_marker(0.08, np.zeros(3), np.array([0.0, 0.0, distance]))
    pose = anchor.detect(frame)
    assert pose is not None, f"marker not found at {distance} m"
    assert pose.position[2] == pytest.approx(distance, rel=0.05)
    assert pose.source == "marker" and pose.id == 7


def test_a_marker_to_the_side_is_recovered_to_the_side(anchor):
    pose = anchor.detect(render_marker(0.08, np.zeros(3), np.array([0.10, 0.0, 0.6])))
    assert pose is not None
    assert pose.position[0] == pytest.approx(0.10, abs=0.02)


def quaternion_to_matrix(q):
    x, y, z, w = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])


def angle_between(a, b) -> float:
    """Degrees between two rotations."""
    rel = quaternion_to_matrix(a) @ quaternion_to_matrix(b).T
    return math.degrees(math.acos(float(np.clip((np.trace(rel) - 1) / 2, -1.0, 1.0))))


@pytest.mark.parametrize("degrees", [15, 30, 45])
def test_a_tilted_marker_is_recovered_tilted(anchor, degrees):
    straight = anchor.detect(render_marker(0.08, np.zeros(3), np.array([0.0, 0.0, 0.6])))
    tilted = anchor.detect(
        render_marker(0.08, np.array([0.0, math.radians(degrees), 0.0]), np.array([0.0, 0.0, 0.6]))
    )
    assert straight is not None and tilted is not None
    # Turning the card by N degrees must come back as N degrees, whatever base
    # orientation the marker frame carries.
    assert angle_between(tilted.quaternion, straight.quaternion) == pytest.approx(degrees, abs=4.0)


def test_the_pose_includes_the_markers_half_turn(anchor):
    """The marker frame has +Y up, the camera +Y down, so a marker facing the
    camera carries a 180 degree flip about X. The browser's conversion to
    three.js coordinates has to expect it."""
    pose = anchor.detect(render_marker(0.08, np.zeros(3), np.array([0.0, 0.0, 0.6])))
    assert abs(pose.quaternion[0]) > 0.95  # almost a pure half turn about X


def test_the_pose_carries_the_markers_real_size(anchor):
    pose = anchor.detect(render_marker(0.08, np.zeros(3), np.array([0.0, 0.0, 0.6])))
    assert pose.size_m == pytest.approx(0.08)


def test_no_marker_in_view_is_not_an_error(anchor):
    assert anchor.detect(np.full((H, W, 3), 255, np.uint8)) is None
    assert anchor.detect(np.random.randint(0, 255, (H, W, 3), dtype=np.uint8)) is None


def test_someone_elses_marker_is_ignored(anchor):
    assert anchor.detect(render_marker(0.08, np.zeros(3), np.array([0.0, 0.0, 0.6]), marker_id=11)) is None


def test_a_closer_marker_is_trusted_more(anchor):
    near = anchor.detect(render_marker(0.08, np.zeros(3), np.array([0.0, 0.0, 0.35])))
    far = anchor.detect(render_marker(0.08, np.zeros(3), np.array([0.0, 0.0, 1.0])))
    assert near.conf > far.conf


# ---- the palm fallback ---------------------------------------------------------------


def flat_palm(cx=0.5, cy=0.5, span=0.12):
    """21 landmarks for a hand facing the camera, knuckles `span` apart."""
    lm = np.zeros((21, 3), dtype=np.float32)
    lm[0] = (cx, cy + 0.10, 0.0)            # wrist, below the knuckles
    lm[5] = (cx + span / 2, cy, 0.0)        # index knuckle
    lm[17] = (cx - span / 2, cy, 0.0)       # little-finger knuckle
    return lm


@pytest.fixture
def palm():
    return PalmAnchor({"palm_width_mm": 85, "fov_deg": FOV, "lift": 0.0})


def test_a_wider_palm_in_the_image_means_a_closer_hand(palm):
    near = palm.from_landmarks(flat_palm(span=0.20), W, H)
    far = palm.from_landmarks(flat_palm(span=0.06), W, H)
    assert near.position[2] < far.position[2]


def test_the_palm_distance_is_physically_sensible(palm):
    pose = palm.from_landmarks(flat_palm(span=0.12), W, H)
    assert 0.2 < pose.position[2] < 1.5, "a hand should be within arm's reach"


def test_a_hand_to_the_left_is_placed_to_the_left(palm):
    left = palm.from_landmarks(flat_palm(cx=0.25), W, H)
    right = palm.from_landmarks(flat_palm(cx=0.75), W, H)
    assert left.position[0] < 0 < right.position[0]


def test_the_palm_pose_is_a_valid_rotation(palm):
    q = palm.from_landmarks(flat_palm(), W, H).quaternion
    assert sum(v * v for v in q) == pytest.approx(1.0, abs=1e-6)


def test_the_organ_floats_above_the_palm_not_inside_it():
    lifted = PalmAnchor({"lift": 0.6, "fov_deg": FOV}).from_landmarks(flat_palm(), W, H)
    flat = PalmAnchor({"lift": 0.0, "fov_deg": FOV}).from_landmarks(flat_palm(), W, H)
    assert lifted.position != flat.position


def test_a_palm_pose_is_trusted_less_than_a_marker(palm, anchor):
    marker = anchor.detect(render_marker(0.08, np.zeros(3), np.array([0.0, 0.0, 0.5])))
    assert palm.from_landmarks(flat_palm(), W, H).conf < marker.conf


def test_nonsense_landmarks_return_nothing(palm):
    assert palm.from_landmarks(None, W, H) is None
    assert palm.from_landmarks(np.zeros((5, 3)), W, H) is None
    assert palm.from_landmarks(np.zeros((21, 3)), W, H) is None  # every point identical
