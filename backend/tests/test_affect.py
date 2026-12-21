"""Expression monitoring (item 7): the four states, their thresholds and debouncing."""

import pytest

from anatomotion_vision.interpretation.affect import AffectReader

CFG = {
    "brow_down": 0.35, "squint": 0.30, "mouth_press": 0.35, "jaw_open": 0.55,
    "eye_closed": 0.60, "perclos_window_s": 20.0, "perclos_tired": 0.25, "yawn_hold_s": 1.2,
    "confused_hold_s": 5.0, "frustrated_hold_s": 5.0, "tired_hold_s": 4.0, "engaged_hold_s": 2.0,
}

NEUTRAL = {"browDownLeft": 0.05, "browDownRight": 0.05, "eyeSquintLeft": 0.05,
           "eyeSquintRight": 0.05, "eyeBlinkLeft": 0.05, "eyeBlinkRight": 0.05,
           "mouthPressLeft": 0.05, "mouthPressRight": 0.05, "jawOpen": 0.05,
           "mouthSmileLeft": 0.1, "mouthSmileRight": 0.1}

CONFUSED = {**NEUTRAL, "browDownLeft": 0.6, "browDownRight": 0.6,
            "eyeSquintLeft": 0.5, "eyeSquintRight": 0.5}
FRUSTRATED = {**NEUTRAL, "browDownLeft": 0.6, "browDownRight": 0.6,
              "mouthPressLeft": 0.6, "mouthPressRight": 0.6}
YAWNING = {**NEUTRAL, "jawOpen": 0.8}
EYES_SHUT = {**NEUTRAL, "eyeBlinkLeft": 0.9, "eyeBlinkRight": 0.9}


@pytest.fixture
def reader():
    return AffectReader(CFG)


def feed(reader, shapes, seconds, *, start=0.0, step=0.1):
    t = start
    while t <= start + seconds + 1e-9:
        reader.observe(shapes, t)
        t += step
    return t


def test_a_relaxed_face_is_engaged(reader):
    feed(reader, NEUTRAL, 3.0)
    assert reader.snapshot().state == "engaged"


def test_a_confused_face_is_reported_after_it_holds(reader):
    feed(reader, NEUTRAL, 2.5)
    feed(reader, CONFUSED, 3.0, start=2.5)
    assert reader.snapshot().state == "engaged", "a brief frown is not confusion"
    feed(reader, CONFUSED, 3.0, start=5.5)
    assert reader.snapshot().state == "confused"


def test_a_frown_with_a_pressed_mouth_is_frustration_not_confusion(reader):
    feed(reader, NEUTRAL, 2.5)
    feed(reader, FRUSTRATED, 6.0, start=2.5)
    assert reader.snapshot().state == "frustrated"


def test_a_held_yawn_is_tiredness(reader):
    feed(reader, NEUTRAL, 2.5)
    feed(reader, YAWNING, 6.0, start=2.5)
    assert reader.snapshot().state == "tired"


def test_speaking_is_not_a_yawn(reader):
    # The jaw opens and shuts: never held long enough to count.
    t = 0.0
    for i in range(80):
        reader.observe(YAWNING if i % 4 < 2 else NEUTRAL, t)
        t += 0.1
    assert reader.snapshot().state != "tired"


def test_eyes_closed_much_of_the_time_is_tiredness(reader):
    # PERCLOS: a quarter of the window spent with the eyes shut.
    t = 0.0
    for i in range(300):  # 30 s at 10 Hz
        reader.observe(EYES_SHUT if i % 3 == 0 else NEUTRAL, t)
        t += 0.1
    assert reader.perclos() > 0.25
    assert reader.snapshot().state == "tired"


def test_ordinary_blinking_is_not_tiredness(reader):
    t = 0.0
    for i in range(300):
        reader.observe(EYES_SHUT if i % 40 == 0 else NEUTRAL, t)
        t += 0.1
    assert reader.perclos() < 0.1
    assert reader.snapshot().state == "engaged"


def test_the_state_recovers_when_the_face_relaxes(reader):
    feed(reader, CONFUSED, 7.0)
    assert reader.snapshot().state == "confused"
    feed(reader, NEUTRAL, 4.0, start=7.0)
    assert reader.snapshot().state == "engaged"


def test_no_face_in_view_decays_to_engaged(reader):
    feed(reader, CONFUSED, 7.0)
    assert reader.snapshot().state == "confused"
    t = 7.0
    for _ in range(40):
        reader.observe(None, t)
        t += 0.1
    assert reader.snapshot().state == "engaged"


def test_a_single_odd_frame_changes_nothing(reader):
    feed(reader, NEUTRAL, 3.0)
    reader.observe(CONFUSED, 3.1)
    feed(reader, NEUTRAL, 2.0, start=3.2)
    assert reader.snapshot().state == "engaged"


def test_reset_clears_the_history(reader):
    feed(reader, EYES_SHUT, 5.0)
    reader.reset()
    assert reader.perclos() == 0.0
    assert reader.snapshot().state == "engaged"


def test_missing_blendshapes_do_not_crash(reader):
    assert reader.observe({}, 0.0) is False
    reader.observe({"browDownLeft": 0.9}, 1.0)  # a partial dict is fine


def test_the_snapshot_carries_a_confidence(reader):
    feed(reader, CONFUSED, 7.0)
    snap = reader.snapshot()
    assert snap.state == "confused"
    assert 0.0 < snap.confidence <= 1.0


# ---- the two states the scenario names (R4) -----------------------------------


def _hold(reader, shapes, seconds=6.0, step=0.1, start=0.0):
    """Feed one set of blendshapes for long enough to get past the debounce."""
    t = start
    while t < start + seconds:
        reader.observe(shapes, t)
        t += step
    return reader.snapshot()


def test_a_clear_smile_reads_as_happy():
    reader = AffectReader()
    state = _hold(reader, {"mouthSmileLeft": 0.7, "mouthSmileRight": 0.7})
    assert state.state == "happy"
    assert state.confidence > 0.5


def test_a_faint_smile_is_not_happy():
    reader = AffectReader()
    assert _hold(reader, {"mouthSmileLeft": 0.2, "mouthSmileRight": 0.2}).state == "engaged"


def test_a_frown_with_raised_inner_brows_reads_as_sad():
    reader = AffectReader()
    shapes = {"mouthFrownLeft": 0.5, "mouthFrownRight": 0.5, "browInnerUp": 0.5}
    assert _hold(reader, shapes).state == "sad"


def test_a_frown_on_its_own_is_only_a_mouth_shape():
    reader = AffectReader()
    shapes = {"mouthFrownLeft": 0.6, "mouthFrownRight": 0.6}
    assert _hold(reader, shapes).state == "engaged"


def test_being_stuck_still_outranks_smiling():
    # A nervous smile while plainly stuck must not be reported as happy.
    reader = AffectReader()
    shapes = {
        "browDownLeft": 0.6,
        "browDownRight": 0.6,
        "eyeSquintLeft": 0.5,
        "eyeSquintRight": 0.5,
        "mouthSmileLeft": 0.8,
        "mouthSmileRight": 0.8,
    }
    assert _hold(reader, shapes).state == "confused"


def test_the_confidence_moves_between_state_changes():
    """A badge whose number only moves on a state change looks frozen."""
    reader = AffectReader()
    _hold(reader, {"mouthSmileLeft": 0.9, "mouthSmileRight": 0.9})
    strong = reader.snapshot().confidence
    reader.observe({"mouthSmileLeft": 0.45, "mouthSmileRight": 0.45}, 7.0)
    assert reader.snapshot().state == "happy"  # still debounced into happy
    assert reader.snapshot().confidence < strong


# ---- expressions as people actually make them ----------------------------------
#
# MediaPipe's scales are not alike: a grin reaches 1.0, an obvious frown moves
# the mouth channels by a few tenths. These use the small numbers, because with
# large ones every state was reachable in the tests and only two in real life.


def _shipped():
    """A reader with the thresholds the app really ships."""
    from anatomotion_vision.config import load_config

    return AffectReader(load_config()["face"]["affect"])


def _both(name, value):
    return {f"{name}Left": value, f"{name}Right": value}


RESTING = {**_both("browDown", 0.05), **_both("eyeSquint", 0.12), **_both("mouthPress", 0.05),
           **_both("mouthFrown", 0.01), "browInnerUp": 0.05}


@pytest.mark.parametrize(
    ("expected", "shapes"),
    [
        ("happy", _both("mouthSmile", 0.6)),
        ("sad", {**_both("mouthFrown", 0.18), "browInnerUp": 0.35}),
        ("confused", {**_both("browDown", 0.35), **_both("eyeSquint", 0.50)}),
        ("frustrated", {**_both("browDown", 0.35), **_both("mouthPress", 0.32)}),
        ("tired", {"jawOpen": 0.8}),
    ],
)
def test_every_state_is_reachable_with_a_moderate_expression(expected, shapes):
    reader = _shipped()
    t = feed(reader, RESTING, 8.0)
    assert reader.snapshot().state == "engaged"
    feed(reader, {**RESTING, **shapes}, 6.0, start=t)
    assert reader.snapshot().state == expected


def test_a_person_whose_brows_sit_low_is_not_always_confused():
    low_brows = {**RESTING, **_both("browDown", 0.30), **_both("eyeSquint", 0.35)}
    reader = _shipped()
    feed(reader, low_brows, 30.0)
    assert reader.snapshot().state == "engaged"


def test_a_long_frown_does_not_become_the_new_normal():
    frowning = {**RESTING, **_both("browDown", 0.55), **_both("eyeSquint", 0.55)}
    reader = _shipped()
    t = feed(reader, RESTING, 5.0)
    feed(reader, frowning, 120.0, start=t)
    assert reader.snapshot().state == "confused"


def test_one_dropped_frame_does_not_restart_the_clock():
    reader = _shipped()
    t = feed(reader, RESTING, 5.0)
    confused = {**RESTING, **_both("browDown", 0.55), **_both("eyeSquint", 0.55)}
    for i in range(45):  # 4.5 s, with one relaxed frame every second
        reader.observe(RESTING if i % 10 == 5 else confused, t)
        t += 0.1
    assert reader.snapshot().state == "confused"
