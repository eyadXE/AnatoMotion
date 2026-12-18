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


# ---- G7 hand pump: open, fist, open (Phase IV item 2) ------------------------------


def pump_engine(config, bindings=("hand_pump",)):
    from anatomotion_vision.interpretation.gestures.engine import GestureEngine

    engine = GestureEngine(config["gestures"])
    engine.set_bindings(list(bindings))
    return engine


def feed(engine, config, frames, start=0.0, step=1 / 30):
    """Run a list of (pose, count) through the engine; return the events fired."""
    import numpy as np

    thresholds = FeatureThresholds.from_config(config["gestures"]["features"])
    events = []
    t = start
    for pose, count in frames:
        for _ in range(count):
            f = None
            if pose is not None:
                landmarks = np.asarray(Hand(pose).landmarks(), dtype=np.float32)
                f = compute_features(landmarks, "left", 0.95, ASPECT, thresholds)
            events.extend(engine.update(f, t).events)
            t += step
    return events


def names(events, phase=None):
    return [(e.name, e.phase) for e in events if phase is None or e.phase == phase]


def test_open_fist_open_fires_once(config):
    engine = pump_engine(config)
    events = feed(engine, config, [("open", 5), ("fist", 8), ("open", 5)])
    assert names(events, "end") == [("hand_pump", "end")]
    assert ("hand_pump", "start") in names(events)


def test_a_fist_that_never_reopens_does_not_fire(config):
    engine = pump_engine(config)
    events = feed(engine, config, [("open", 5), ("fist", 20)])
    assert names(events, "end") == []


def test_a_slow_pump_is_cancelled_rather_than_accepted(config):
    # The window is 1.6 s; resting with a closed hand must not become a pump.
    engine = pump_engine(config)
    events = feed(engine, config, [("open", 5), ("fist", 70), ("open", 5)])
    assert names(events, "end") == []
    assert ("hand_pump", "cancel") in names(events)


def test_losing_the_hand_mid_pump_cancels_it(config):
    engine = pump_engine(config)
    events = feed(engine, config, [("open", 5), ("fist", 5), (None, 5), ("open", 5)])
    assert names(events, "end") == []
    assert ("hand_pump", "cancel") in names(events)


def test_one_pump_does_not_read_as_two(config):
    engine = pump_engine(config)
    events = feed(engine, config, [("open", 5), ("fist", 6), ("open", 4), ("fist", 6), ("open", 5)])
    # The second movement starts inside the refractory window, so it is ignored.
    assert len(names(events, "end")) == 1


def test_two_pumps_with_a_pause_between_fire_twice(config):
    engine = pump_engine(config)
    events = feed(engine, config, [("open", 5), ("fist", 6), ("open", 45), ("fist", 6), ("open", 5)])
    assert len(names(events, "end")) == 2


def test_an_open_hand_alone_is_not_a_pump(config):
    engine = pump_engine(config)
    assert names(feed(engine, config, [("open", 60)]), "end") == []


def test_the_pump_stands_down_where_a_fist_means_rotate(config):
    # Bound together there is no way to tell them apart, so rotation wins.
    engine = pump_engine(config, bindings=("hand_pump", "grab"))
    events = feed(engine, config, [("open", 5), ("fist", 8), ("open", 5)])
    assert names(events, "end") == [("grab", "end")]
    assert all(name != "hand_pump" for name, _ in names(events))


def test_the_pump_is_ignored_when_it_is_not_bound(config):
    engine = pump_engine(config, bindings=("pinch_tap",))
    assert names(feed(engine, config, [("open", 5), ("fist", 8), ("open", 5)])) == []


# ---- one hand up, no pen (the gesture hand is the pointer hand) ---------------


def one_hand_interpreter(config, bindings=("palm_hold", "swipe_right", "hand_pump")):
    from anatomotion_vision.interpretation.interpreter import Interpreter

    interp = Interpreter(config, aspect=ASPECT)
    interp.set_bindings(list(bindings))
    return interp


def drive(interp, frames, handedness="right", start=100.0, step=1 / 30):
    """Feed one hand's poses through the whole interpreter; return (events, last step)."""
    import numpy as np

    from anatomotion_vision.perception.hands import HandObservation

    events = []
    t = start
    last = None
    for pose, count in frames:
        for _ in range(count):
            obs = []
            if pose is not None:
                obs = [
                    HandObservation(
                        landmarks=np.asarray(
                            Hand(pose, handedness=handedness).landmarks(), dtype=np.float32
                        ),
                        handedness=handedness,
                        score=0.95,
                    )
                ]
            last = interp.step(obs, t)
            events.extend(last.events)
            t += step
    return events, last


@pytest.mark.parametrize("handedness", ["left", "right"])
def test_a_single_hand_gestures_whichever_hand_it_is(config, handedness):
    """The regression: with dominant=right, a lone right hand used to be read as
    the pen hand, so G4/G5/G7 saw no hand at all and nothing ever fired."""
    interp = one_hand_interpreter(config)
    events, last = drive(interp, [("open", 70)], handedness=handedness)
    assert last.ndh.present
    assert last.ndh.pose == "open"
    assert ("palm_hold", "end") in names(events)


def test_a_single_hand_can_pump(config):
    interp = one_hand_interpreter(config)
    events, _ = drive(interp, [("open", 5), ("fist", 8), ("open", 5)], handedness="right")
    assert ("hand_pump", "end") in names(events)


def test_one_hand_is_flagged_so_a_sweep_is_not_counted_twice(config):
    interp = one_hand_interpreter(config)
    _, last = drive(interp, [("open", 10)], handedness="right")
    assert last.one_hand is True
    assert last.ndh_obs is last.dh_obs


def test_two_hands_still_split_into_pointer_and_gesture_hand(config):
    """The two-handed rule is untouched: the non-dominant hand gestures and the
    skeleton stroke watcher keeps its own trajectory."""
    import numpy as np

    from anatomotion_vision.perception.hands import HandObservation

    interp = one_hand_interpreter(config)
    t = 100.0
    last = None
    for _ in range(20):
        obs = [
            HandObservation(
                landmarks=np.asarray(
                    Hand("open", wrist=(0.65, 0.7), handedness=h).landmarks()
                    if h == "right"
                    else Hand("open", wrist=(0.3, 0.7), handedness=h).landmarks(),
                    dtype=np.float32,
                ),
                handedness=h,
                score=0.95,
            )
            for h in ("right", "left")
        ]
        last = interp.step(obs, t)
        t += 1 / 30
    assert last.one_hand is False
    assert last.ndh_obs is not None and last.dh_obs is not None
    assert last.ndh_obs is not last.dh_obs


# ---- the swipe has to survive a blurred hand (G5) ------------------------------


def swipe_engine(config, bindings=("swipe_right",)):
    from anatomotion_vision.interpretation.gestures.engine import GestureEngine

    engine = GestureEngine(config["gestures"])
    engine.set_bindings(list(bindings))
    return engine


def sweep(engine, config, path, start=0.0, step=1 / 30):
    """Drive an open hand along `path` (x positions, or None for a lost frame)."""
    import numpy as np

    thresholds = FeatureThresholds.from_config(config["gestures"]["features"])
    events = []
    t = start
    for x in path:
        f = None
        if x is not None:
            landmarks = np.asarray(Hand("open", wrist=(x, 0.6)).landmarks(), dtype=np.float32)
            f = compute_features(landmarks, "left", 0.95, ASPECT, thresholds)
        events.extend(engine.update(f, t).events)
        t += step
    return events


def test_a_clean_swipe_right_fires(config):
    engine = swipe_engine(config)
    path = [0.25 + i * 0.02 for i in range(12)]  # 24 % of the frame in 0.4 s
    assert ("swipe_right", "end") in names(sweep(engine, config, path))


def test_a_swipe_survives_a_few_blurred_frames(config):
    """The regression: one bad frame used to wipe the whole trajectory, and the
    fastest swipes are exactly the ones that blur."""
    engine = swipe_engine(config)
    path = []
    for i in range(14):
        path.append(None if i in (4, 9) else 0.25 + i * 0.02)
    assert ("swipe_right", "end") in names(sweep(engine, config, path))


def test_losing_the_hand_for_longer_does_end_the_swipe(config):
    engine = swipe_engine(config)
    path = [0.25 + i * 0.02 for i in range(5)] + [None] * 8 + [0.45 + i * 0.02 for i in range(4)]
    assert names(sweep(engine, config, path), "end") == []


def test_a_slow_drift_is_not_a_swipe(config):
    # Moving a hand across the frame over three seconds is not a gesture.
    engine = swipe_engine(config)
    path = [0.2 + i * 0.006 for i in range(90)]
    assert names(sweep(engine, config, path), "end") == []


def test_a_swipe_left_does_not_fire_the_right_one(config):
    engine = swipe_engine(config)
    path = [0.75 - i * 0.02 for i in range(12)]
    assert names(sweep(engine, config, path), "end") == []
