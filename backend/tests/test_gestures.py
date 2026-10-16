"""G1–G6 state machines replayed on landmark fixtures (SPEC §11, M1).

Every .jsonl under tests/fixtures/synthetic/ and tests/fixtures/recorded/
with an `expect` header becomes a test case.
"""

from pathlib import Path

import pytest

from anatomotion_vision.config import load_config
from anatomotion_vision.interpretation.features import FeatureThresholds, compute_features
from anatomotion_vision.interpretation.replay import load_session, replay
from synth import ASPECT, Hand

FIXTURES = Path(__file__).parent / "fixtures"
CASES = sorted(p for p in FIXTURES.glob("*/*.jsonl"))


@pytest.fixture(scope="module")
def config():
    return load_config()


def run(name: str, config):
    return replay(load_session(FIXTURES / "synthetic" / f"{name}.jsonl"), config)


@pytest.mark.parametrize("path", CASES, ids=[f"{p.parent.name}/{p.stem}" for p in CASES])
def test_fixture_matches_expect(path, config):
    session = load_session(path)
    expect = session.header.get("expect")
    if expect is None:
        pytest.skip("no expect in header")
    result = replay(session, config)
    got = result.fired(session.header.get("phases", ["end"]), session.header.get("gestures"))
    assert result.matches(session.header), f"{session.header.get('note')}: got {got}"


def test_fixtures_exist():
    assert len(list((FIXTURES / "synthetic").glob("*.jsonl"))) >= 19


# ---- continuous outputs ------------------------------------------------------


def test_pinch_hold_zooms_in_when_hand_approaches(config):
    r = run("g2_pinch_hold_zoom_in", config)
    assert r.continuous.zoom > 0.5
    assert abs(r.continuous.rotate_dx) < 1e-9


def test_pinch_hold_scrolls_when_hand_moves_up(config):
    r = run("g2_pinch_hold_scroll", config)
    assert r.continuous.scroll > 0.2
    assert abs(r.continuous.zoom) < 0.05


def test_grab_rotates_with_wrist(config):
    r = run("g3_grab_rotate", config)
    assert r.continuous.rotate_dx == pytest.approx(0.2, abs=0.03)
    assert abs(r.continuous.rotate_dy) < 1e-6
    assert r.continuous.zoom == 0


def test_pinch_tap_and_hold_never_both_fire(config):
    for name in ("g1_pinch_tap", "g2_pinch_hold_zoom_in", "g2_pinch_hold_scroll"):
        fired = {n for n, _ in run(name, config).fired()}
        assert not {"pinch_tap", "pinch_hold"} <= fired, name


# ---- progress events (feedback while the gesture forms) ----------------------


def test_palm_hold_reports_progress_before_firing(config):
    events = [e for e in run("g4_palm_hold", config).events if e.name == "palm_hold"]
    assert events[0].phase == "start" and events[0].progress == 0.0
    progress = [e.progress for e in events if e.phase == "progress"]
    assert len(progress) >= 10
    assert progress == sorted(progress) and 0 < progress[0] < progress[-1] < 1
    assert events[-1].phase == "end" and events[-1].progress == 1.0


def test_pose_label_follows_hand(config):
    steps = run("g6_thumbs_up", config).steps
    assert steps[0].ndh.pose == "open"
    assert steps[10].ndh.pose == "thumbs_up"
    assert steps[10].hand == "ok"


# ---- features ----------------------------------------------------------------


@pytest.mark.parametrize("handedness", ["left", "right"])
def test_features_of_synthetic_poses(handedness):
    import numpy as np

    th = FeatureThresholds()

    def feats(pose):
        h = Hand(pose, handedness=handedness)
        return compute_features(np.array(h.landmarks()), handedness, 1.0, ASPECT, th)

    o, f, p, t = feats("open"), feats("fist"), feats("pinch"), feats("thumbs_up")
    assert o.open_palm and o.palm_facing and not o.fist
    assert f.fist and not f.thumbs_up and not f.open_palm
    assert p.pinch_dist < 0.25 and not p.fist
    assert t.thumbs_up and not t.fist
    assert o.scale == pytest.approx(0.18, rel=1e-3)
