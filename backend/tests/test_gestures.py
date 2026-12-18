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
    assert len(list((FIXTURES / "synthetic").glob("*.jsonl"))) >= 17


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


def test_the_menu_hold_reports_progress_before_firing(config):
    """SPEC 4: a timed gesture has to show it is forming, or a half-second hold
    is indistinguishable from nothing happening."""
    engine = pump_engine(config, bindings=("thumbs_up",))
    events = feed(engine, config, [("thumbs_up", 30)])
    phases = [p for n, p in names(events) if n == "thumbs_up"]
    assert phases[0] == "start"
    assert "progress" in phases
    assert phases[-1] == "end"
    progress = [e.progress for e in events if e.phase == "progress"]
    assert progress == sorted(progress)


def test_an_open_palm_is_no_longer_a_gesture(config):
    """It was the menu, and it opened on its own: an open palm is also the
    resting shape of a hand that happens to be in frame."""
    engine = pump_engine(config, bindings=("thumbs_up", "pinch_tap", "grab"))
    assert names(feed(engine, config, [("open", 60)]), "end") == []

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


def one_hand_interpreter(config, bindings=("thumbs_up", "hand_pump")):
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
    events, last = drive(interp, [("thumbs_up", 40)], handedness=handedness)
    assert last.ndh.present
    assert last.ndh.pose == "thumbs_up"
    assert ("thumbs_up", "end") in names(events)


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


# ---- the menu must not open by accident ---------------------------------------


def test_the_fist_inside_a_pump_does_not_open_the_menu(config):
    """The accident that kept happening: a quick fist is "all four fingers
    curled", which is most of a thumbs-up, and nobody tucks their thumb in."""
    engine = pump_engine(config, bindings=("thumbs_up", "hand_pump"))
    events = feed(engine, config, [("open", 5), ("fist", 10), ("open", 5)])
    assert ("hand_pump", "end") in names(events)
    assert all(name != "thumbs_up" for name, _ in names(events))


def test_a_thumbs_up_still_opens_the_menu_when_no_pump_is_under_way(config):
    engine = pump_engine(config, bindings=("thumbs_up", "hand_pump"))
    # Start from a hand that is not open, so the pump never arms.
    events = feed(engine, config, [("thumbs_up", 30)])
    assert ("thumbs_up", "end") in names(events)


def test_a_brief_thumbs_up_is_not_the_menu(config):
    # 0.4 s used to be enough and the menu kept opening; it is 0.7 s now.
    engine = pump_engine(config, bindings=("thumbs_up",))
    assert names(feed(engine, config, [("thumbs_up", 15)]), "end") == []


def test_a_thumbs_up_that_is_waved_about_is_not_the_menu(config):
    import numpy as np

    from anatomotion_vision.interpretation.gestures.engine import GestureEngine

    engine = GestureEngine(config["gestures"])
    engine.set_bindings(["thumbs_up"])
    thresholds = FeatureThresholds.from_config(config["gestures"]["features"])
    events, t = [], 0.0
    for i in range(40):
        landmarks = np.asarray(
            Hand("thumbs_up", wrist=(0.35 + i * 0.01, 0.6)).landmarks(), dtype=np.float32
        )
        f = compute_features(landmarks, "left", 0.95, ASPECT, thresholds)
        events.extend(engine.update(f, t).events)
        t += 1 / 30
    assert names(events, "end") == []


# ---- G8: counting on one hand to answer a question ----------------------------


FINGER_BINDINGS = ("fingers_1", "fingers_2", "fingers_3", "fingers_4")


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_holding_up_n_fingers_answers_option_n(config, count):
    engine = pump_engine(config, bindings=FINGER_BINDINGS)
    events = feed(engine, config, [(f"count_{count}", 30)])
    assert names(events, "end") == [(f"fingers_{count}", "end")]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_a_count_never_answers_a_different_option(config, count):
    """Four fingers must not also read as one, two and three at once."""
    engine = pump_engine(config, bindings=FINGER_BINDINGS)
    fired = {n for n, phase in names(feed(engine, config, [(f"count_{count}", 30)]))}
    assert fired == {f"fingers_{count}"}


def test_a_hand_resting_open_answers_nothing(config):
    """The commonest accidental pose there is, and the reason the thumb has to
    be folded for every count."""
    engine = pump_engine(config, bindings=FINGER_BINDINGS)
    assert names(feed(engine, config, [("open", 60)]), "end") == []


def test_a_fist_and_a_thumbs_up_answer_nothing(config):
    engine = pump_engine(config, bindings=FINGER_BINDINGS)
    assert names(feed(engine, config, [("fist", 40), ("thumbs_up", 40)]), "end") == []


def test_a_hand_passing_through_two_fingers_does_not_answer(config):
    # Going from one finger to four crosses two and three on the way.
    engine = pump_engine(config, bindings=FINGER_BINDINGS)
    events = feed(engine, config, [("count_1", 4), ("count_2", 4), ("count_3", 4), ("count_4", 30)])
    assert names(events, "end") == [("fingers_4", "end")]


def test_a_count_reports_progress_while_it_is_held(config):
    engine = pump_engine(config, bindings=FINGER_BINDINGS)
    events = feed(engine, config, [("count_2", 30)])
    phases = [p for n, p in names(events) if n == "fingers_2"]
    assert phases[0] == "start" and "progress" in phases and phases[-1] == "end"


def test_counting_is_ignored_where_it_is_not_bound(config):
    engine = pump_engine(config, bindings=("pinch_tap",))
    assert names(feed(engine, config, [("count_3", 40)])) == []


def test_changing_your_mind_mid_hold_cancels_the_first_answer(config):
    engine = pump_engine(config, bindings=FINGER_BINDINGS)
    events = feed(engine, config, [("count_1", 10), ("count_3", 30)])
    assert ("fingers_1", "cancel") in names(events)
    assert names(events, "end") == [("fingers_3", "end")]


def test_only_one_answer_can_be_forming_at_a_time(config):
    engine = pump_engine(config, bindings=FINGER_BINDINGS)
    feed(engine, config, [("count_2", 10)])
    forming = [n for n, m in engine.fingers.items() if m.active]
    assert forming == [2]
