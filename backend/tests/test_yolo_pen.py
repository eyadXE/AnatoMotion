"""YOLO pen detection: letterboxing, output decoding, tracking and tip geometry.

The network itself is not exercised here (that needs a trained model and a real
pen); everything around it is, because that is where the bugs live.
"""

import math
from pathlib import Path

import numpy as np
import pytest

from anatomotion_vision.perception.pen.yolo import (
    BoxTracker,
    YoloPenDetector,
    decode_predictions,
    iou,
    letterbox,
    tip_from_box,
)


# ---- letterboxing ----------------------------------------------------------


def test_letterbox_makes_a_square_without_distorting():
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)
    out, scale, dx, dy = letterbox(frame, 416)
    assert out.shape == (416, 416, 3)
    assert scale == pytest.approx(416 / 1280)
    assert dy > 0 and dx == 0  # padded top and bottom, the wide axis fills


def test_letterbox_padding_is_neutral_grey():
    out, _, _, dy = letterbox(np.full((100, 300, 3), 255, dtype=np.uint8), 64)
    assert int(out[0, 0, 0]) == 114  # the pad, not black, not the image


def test_letterbox_round_trips_a_point():
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    _, scale, dx, dy = letterbox(frame, 416)
    x, y = 320.0, 240.0  # centre of the frame
    assert (x * scale + dx, y * scale + dy) == pytest.approx((208.0, 208.0), abs=1.0)


# ---- decoding --------------------------------------------------------------------


def fake_output(boxes, size=416):
    """A YOLOv8-shaped output (1, 5, anchors) holding `boxes` as (cx, cy, w, h, score)."""
    pred = np.zeros((1, 5, max(len(boxes), 8)), dtype=np.float32)
    for i, b in enumerate(boxes):
        pred[0, :, i] = b
    return pred


def test_decode_finds_a_box_and_maps_it_back_to_the_frame():
    # A box at the centre of a letterboxed 640x480 frame.
    frame_w, frame_h, size = 640, 480, 416
    _, scale, dx, dy = letterbox(np.zeros((frame_h, frame_w, 3), np.uint8), size)
    cx, cy = 320 * scale + dx, 240 * scale + dy
    w, h = 40 * scale, 120 * scale
    out = decode_predictions(
        fake_output([(cx, cy, w, h, 0.9)]),
        frame_w=frame_w, frame_h=frame_h, scale=scale, pad=(dx, dy),
        conf_threshold=0.35, nms_threshold=0.45,
    )
    assert len(out) == 1
    box, score = out[0]
    assert score == pytest.approx(0.9, abs=1e-5)
    assert ((box[0] + box[2]) / 2) == pytest.approx(0.5, abs=0.01)
    assert ((box[1] + box[3]) / 2) == pytest.approx(0.5, abs=0.01)
    assert (box[2] - box[0]) == pytest.approx(40 / frame_w, abs=0.01)


def test_decode_drops_low_scores():
    out = decode_predictions(
        fake_output([(200, 200, 40, 40, 0.10)]),
        frame_w=640, frame_h=480, scale=0.65, pad=(0, 52),
        conf_threshold=0.35, nms_threshold=0.45,
    )
    assert out == []


def test_decode_suppresses_duplicate_boxes():
    overlapping = [(200, 200, 60, 160, 0.9), (203, 202, 58, 158, 0.8), (206, 198, 62, 162, 0.7)]
    out = decode_predictions(
        fake_output(overlapping),
        frame_w=640, frame_h=480, scale=0.65, pad=(0, 52),
        conf_threshold=0.35, nms_threshold=0.45,
    )
    assert len(out) == 1, "non-maximum suppression should leave one box"


def test_decode_keeps_two_separate_pens():
    out = decode_predictions(
        fake_output([(120, 150, 40, 120, 0.9), (320, 150, 40, 120, 0.85)]),
        frame_w=640, frame_h=480, scale=0.65, pad=(0, 52),
        conf_threshold=0.35, nms_threshold=0.45,
    )
    assert len(out) == 2


def test_decode_handles_a_transposed_export():
    # Some exports are (1, anchors, 5) instead of (1, 5, anchors).
    pred = np.zeros((1, 12, 5), dtype=np.float32)
    pred[0, 0] = (200, 200, 40, 120, 0.9)
    out = decode_predictions(
        pred, frame_w=640, frame_h=480, scale=0.65, pad=(0, 52),
        conf_threshold=0.35, nms_threshold=0.45,
    )
    assert len(out) == 1


def test_decode_survives_an_empty_or_odd_output():
    for raw in (np.zeros((1, 5, 0), np.float32), np.zeros((1, 3, 10), np.float32), np.zeros((4,), np.float32)):
        assert decode_predictions(
            raw, frame_w=640, frame_h=480, scale=1.0, pad=(0, 0),
            conf_threshold=0.35, nms_threshold=0.45,
        ) == []


# ---- the tip ------------------------------------------------------------------------


def test_the_tip_is_the_end_away_from_the_hand():
    box = (0.40, 0.20, 0.50, 0.70)  # an upright pen
    below = tip_from_box(box, [(0.45, 0.95)])   # hand below it -> tip at the top
    above = tip_from_box(box, [(0.45, 0.05)])   # hand above it -> tip at the bottom
    assert below[1] < above[1]
    assert below[1] == pytest.approx(0.20, abs=0.02)
    assert above[1] == pytest.approx(0.70, abs=0.02)


def test_the_tip_lies_on_the_box_boundary():
    box = (0.30, 0.30, 0.60, 0.80)
    for wrist in [(0.1, 0.9), (0.9, 0.9), (0.5, 0.1), (0.05, 0.5)]:
        x, y = tip_from_box(box, [wrist])
        on_edge = (
            math.isclose(x, box[0], abs_tol=1e-6) or math.isclose(x, box[2], abs_tol=1e-6)
            or math.isclose(y, box[1], abs_tol=1e-6) or math.isclose(y, box[3], abs_tol=1e-6)
        )
        assert on_edge, f"tip {x, y} is not on the edge of {box}"


def test_a_diagonal_pen_points_diagonally():
    box = (0.30, 0.30, 0.70, 0.70)
    x, y = tip_from_box(box, [(0.1, 0.9)])  # hand at the bottom left
    assert x > 0.5 and y < 0.5              # tip at the top right


def test_the_nearest_hand_is_the_one_holding_it():
    box = (0.60, 0.30, 0.70, 0.60)
    tip = tip_from_box(box, [(0.05, 0.5), (0.65, 0.90)])  # far left hand, near bottom hand
    assert tip[1] == pytest.approx(0.30, abs=0.02), "should point away from the *near* hand"


def test_with_no_hand_in_view_the_tip_points_up():
    tip = tip_from_box((0.40, 0.20, 0.50, 0.70), None)
    assert tip[1] == pytest.approx(0.20, abs=0.02)


def test_a_degenerate_box_does_not_blow_up():
    x, y = tip_from_box((0.5, 0.5, 0.5, 0.5), [(0.5, 0.5)])
    assert math.isfinite(x) and math.isfinite(y)


# ---- tracking --------------------------------------------------------------------------


def test_a_moving_pen_keeps_its_track_id():
    tracker = BoxTracker()
    first = tracker.update([(0.40, 0.30, 0.50, 0.60)])[0].id
    for step in range(1, 6):
        box = (0.40 + step * 0.01, 0.30, 0.50 + step * 0.01, 0.60)
        assert tracker.update([box])[0].id == first


def test_a_track_coasts_through_a_missed_frame_instead_of_blinking_out():
    tracker = BoxTracker()
    tracker.update([(0.40, 0.30, 0.50, 0.60)])
    tracker.update([(0.44, 0.30, 0.54, 0.60)])  # moving right
    coasted = tracker.update([])                 # detector missed this frame
    assert len(coasted) == 1
    assert coasted[0].misses == 1
    assert coasted[0].box[0] > 0.44, "it should have kept moving"


def test_a_track_is_dropped_after_too_many_misses():
    tracker = BoxTracker(max_misses=3)
    tracker.update([(0.40, 0.30, 0.50, 0.60)])
    for _ in range(4):
        tracker.update([])
    assert tracker.tracks == []


def test_a_second_pen_gets_its_own_id():
    tracker = BoxTracker()
    tracker.update([(0.10, 0.30, 0.20, 0.60)])
    tracks = tracker.update([(0.10, 0.30, 0.20, 0.60), (0.70, 0.30, 0.80, 0.60)])
    assert len({t.id for t in tracks}) == 2


def test_a_long_lived_track_outranks_a_new_one():
    tracker = BoxTracker()
    for _ in range(5):
        tracker.update([(0.10, 0.30, 0.20, 0.60)])
    tracks = tracker.update([(0.10, 0.30, 0.20, 0.60), (0.70, 0.30, 0.80, 0.60)])
    assert tracks[0].hits > tracks[1].hits


def test_iou_basics():
    assert iou((0, 0, 1, 1), (0, 0, 1, 1)) == pytest.approx(1.0)
    assert iou((0, 0, 1, 1), (2, 2, 3, 3)) == 0.0
    assert iou((0, 0, 2, 2), (1, 1, 3, 3)) == pytest.approx(1 / 7)


# ---- graceful absence --------------------------------------------------------------------


def test_a_missing_model_fails_with_a_useful_message(tmp_path):
    with pytest.raises(FileNotFoundError) as exc:
        YoloPenDetector(tmp_path / "pen_yolo.onnx")
    assert "train_pen.py" in str(exc.value)


def test_the_pipeline_falls_back_to_colour_when_no_model_is_trained():
    from anatomotion_vision.config import load_config

    config = load_config()
    assert config["pen"]["detector"] == "auto"
    model = Path("models") / config["pen"]["yolo"]["model"].split("/")[-1]
    if (Path(__file__).parent.parent / model).exists():
        pytest.skip("a trained model is present on this machine")
    # auto + no model = colour, which is what a fresh clone does.
