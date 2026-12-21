"""Integration: the gaze calibration, from the browser's messages to a live gaze point.

`test_gaze.py` covers the maths. This covers the conversation around it, which is
where the feature was actually broken: who computes the features, what is
refused, and what the rest of the pipeline does in the meantime.
"""

import time
from pathlib import Path

import numpy as np
import pytest

from anatomotion_vision.config import load_config
from anatomotion_vision.interpretation.gaze import gaze_features
from anatomotion_vision.pipeline import LivePipeline
from test_gaze import face

DOTS = [(x, y) for x in (0.08, 0.5, 0.92) for y in (0.08, 0.5, 0.92)]


@pytest.fixture
def pipeline(tmp_path):
    cfg = load_config()
    cfg["calibration"] = {"path": str(tmp_path / "cal.json")}
    p = LivePipeline(cfg, Path(__file__).resolve().parent.parent)
    yield p
    p.close()


def look_at(p, x, y, *, age=0.0):
    """What the face thread publishes when the eyes are on (x, y)."""
    p._gaze_features = gaze_features(face(iris_u=x, iris_v=y))
    p._gaze_features_at = time.monotonic() - age


def send(p, action, **extra):
    return p.calibrate({"v": 1, "type": "calibrate", "action": action, **extra})


def run_dots(p, dots=DOTS, per_dot=5, eyes=None):
    send(p, "gaze_reset")
    for x, y in dots:
        look_at(p, *(eyes(x, y) if eyes else (x, y)))
        for _ in range(per_dot):
            assert send(p, "gaze", screen={"x": x, "y": y})["status"] == "ok"
    return send(p, "gaze_fit")


def test_nine_dots_give_a_mapping_that_follows_the_eyes(pipeline):
    reply = run_dots(pipeline)
    assert reply["status"] == "ok"
    assert reply["error"] < 0.05
    assert pipeline.gaze.calibrated
    for _ in range(30):
        point = pipeline.gaze.update(face(iris_u=0.8, iris_v=0.3))
    assert point == pytest.approx((0.8, 0.3), abs=0.08)


def test_the_saved_weights_restore_the_same_mapping(pipeline):
    weights = run_dots(pipeline)["weights"]
    assert send(pipeline, "gaze_set", weights=None) is None
    assert not pipeline.gaze.calibrated, "signing out forgets the last person's eyes"
    send(pipeline, "gaze_set", weights=weights)
    assert pipeline.face_state()["gazeCalibrated"]


def test_looking_past_the_edge_is_reported_as_off_screen(pipeline):
    run_dots(pipeline)
    for _ in range(30):
        pipeline._gaze_point = pipeline.gaze.update(face(iris_u=1.6, iris_v=0.5))
    assert pipeline.face_state()["gaze"]["onScreen"] is False


def test_eyes_that_never_followed_the_dots_are_refused(pipeline):
    """A fit always returns something; reporting it as a success is how this
    feature came to look broken."""
    reply = run_dots(pipeline, eyes=lambda x, y: (0.5, 0.5))
    assert reply["status"] == "fail"
    assert "too inaccurate" in reply["detail"]
    assert not pipeline.gaze.calibrated


def test_too_few_of_the_dots_are_refused(pipeline):
    # Plenty of samples, but all from one side: the rest would be a guess.
    reply = run_dots(pipeline, dots=DOTS[:3], per_dot=10)
    assert reply["status"] == "fail"
    assert "3 dots" in reply["detail"]


def test_a_stale_face_is_not_this_dots_sample(pipeline):
    send(pipeline, "gaze_reset")
    look_at(pipeline, 0.5, 0.5, age=5.0)
    reply = send(pipeline, "gaze", screen={"x": 0.5, "y": 0.5})
    assert reply["detail"] == "face not visible"


@pytest.mark.parametrize("screen", [{"x": 1.2, "y": 0.5}, {"x": 0.5, "y": -0.1}, {}, {"x": "left"}])
def test_a_dot_that_is_not_on_the_screen_is_refused(pipeline, screen):
    look_at(pipeline, 0.5, 0.5)
    assert send(pipeline, "gaze", screen=screen)["status"] == "fail"


# ---- the pen and the hands stay out of it -------------------------------------


def test_pen_and_hands_stand_down_only_while_the_dots_run(pipeline):
    assert not pipeline.calibrating_gaze
    send(pipeline, "gaze_reset")
    assert pipeline.calibrating_gaze
    look_at(pipeline, 0.5, 0.5)
    send(pipeline, "gaze", screen={"x": 0.5, "y": 0.5})
    assert pipeline.calibrating_gaze
    send(pipeline, "gaze_fit")
    assert not pipeline.calibrating_gaze, "the pen is back as soon as the eyes are done"


def test_tracking_comes_back_by_itself_if_the_browser_goes_away(pipeline):
    pipeline.gaze_quiet_s = 0.05
    send(pipeline, "gaze_reset")
    time.sleep(0.08)
    assert not pipeline.calibrating_gaze


class _Frames:
    """A camera that always has another frame."""

    connected = running = True

    def __init__(self):
        self.seq = 0

    def wait_newer(self, seq, timeout):
        from types import SimpleNamespace

        time.sleep(0.005)
        self.seq += 1
        return SimpleNamespace(
            seq=self.seq, image=np.zeros((72, 128, 3), np.uint8), t_capture=time.monotonic()
        )

    def stop(self):
        pass


class _Counter:
    def __init__(self):
        self.calls = 0

    def detect(self, *_):
        self.calls += 1
        return []

    def close(self):
        pass


def test_the_main_loop_really_skips_detection_during_calibration(pipeline):
    import threading

    pipeline.camera = _Frames()
    if pipeline.tracker:
        pipeline.tracker.close()
    hands, pen = _Counter(), _Counter()
    pipeline.tracker, pipeline.pen_detector = hands, pen

    send(pipeline, "gaze_reset")
    thread = threading.Thread(target=pipeline._run, daemon=True)
    thread.start()
    try:
        time.sleep(0.2)
        assert (hands.calls, pen.calls) == (0, 0)
        send(pipeline, "gaze_fit")
        time.sleep(0.2)
        assert hands.calls > 0 and pen.calls > 0
    finally:
        pipeline._stop.set()
        thread.join(timeout=2)


# ---- the AR view: still by default ---------------------------------------------


def test_the_ar_view_only_looks_for_a_card_when_asked_to_follow_one(pipeline):
    looked = []
    pipeline._card_pose = lambda bgr: looked.append(1)
    frame = np.zeros((72, 128, 3), np.uint8)

    pipeline.apply_settings({"ar": True, "arCard": False})
    pipeline._update_ar(frame, [], now_hint=1.0)
    assert not looked and pipeline.take_frame().anchor is None
    assert pipeline.ar_jpeg(), "the picture behind the organ is still sent"

    pipeline.apply_settings({"ar": True, "arCard": True})
    pipeline._update_ar(frame, [], now_hint=2.0)
    assert looked
