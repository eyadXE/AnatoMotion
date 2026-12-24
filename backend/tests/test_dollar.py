"""$1 recognizer: the four normalisation steps, matching, and stroke segmentation."""

import math

import pytest

from anatomotion_vision.interpretation.actions.dollar import (
    DollarRecognizer,
    HALF_DIAGONAL,
    N_POINTS,
    Template,
    centroid,
    normalize,
    path_length,
    resample,
    scale_to_square,
    translate_to_origin,
)
from anatomotion_vision.interpretation.actions.strokes import StrokeWatcher
from anatomotion_vision.interpretation.actions.templates import (
    CHECK,
    CIRCLE,
    CROSS,
    QUESTION,
    SWEEP_LEFT,
    SWEEP_RIGHT,
    hand_templates,
    pen_templates,
)


def jitter(points, amount=0.012, seed=7):
    """A hand-drawn version of a template: noisy, and not evenly sampled."""
    import random

    rng = random.Random(seed)
    out = []
    for i, (x, y) in enumerate(points):
        if i % 3 == 0 and 0 < i < len(points) - 1:
            continue  # uneven sampling, like a real 30 Hz capture
        out.append((x + rng.uniform(-amount, amount), y + rng.uniform(-amount, amount)))
    return out


def scaled(points, factor, dx=0.0, dy=0.0):
    return [(x * factor + dx, y * factor + dy) for x, y in points]


def rotated(points, degrees):
    c = centroid(points)
    r = math.radians(degrees)
    return [
        (
            (x - c[0]) * math.cos(r) - (y - c[1]) * math.sin(r) + c[0],
            (x - c[0]) * math.sin(r) + (y - c[1]) * math.cos(r) + c[1],
        )
        for x, y in points
    ]


# ---- step 1: resample -------------------------------------------------------


def test_resample_gives_a_fixed_number_of_points():
    assert len(resample(CIRCLE)) == N_POINTS
    assert len(resample(CHECK)) == N_POINTS
    assert len(resample([(0, 0), (1, 1)])) == N_POINTS


def test_resample_keeps_the_ends_and_spaces_the_rest_evenly():
    pts = resample(CHECK)
    assert pts[0] == pytest.approx(CHECK[0], abs=1e-6)
    # Points are spaced evenly *along the path*. On a straight stroke that is
    # also the straight-line distance, so it can be measured directly.
    line = resample([(0.0, 0.0), (1.0, 0.0)])
    gaps = [math.dist(line[i - 1], line[i]) for i in range(1, len(line) - 1)]
    mean = sum(gaps) / len(gaps)
    assert max(abs(g - mean) for g in gaps) < 0.02 * mean
    # And the total path length is preserved on a shape with corners.
    assert path_length(pts) == pytest.approx(path_length(CHECK), rel=0.02)


def test_resample_removes_differences_in_drawing_speed():
    fast = [CIRCLE[i] for i in range(0, len(CIRCLE), 3)]
    slow = CIRCLE
    a, b = resample(fast), resample(slow)
    assert max(math.dist(p, q) for p, q in zip(a, b)) < 0.05


# ---- steps 3 and 4: scale and translate ---------------------------------------


def test_scale_fits_the_reference_square():
    pts = scale_to_square(resample(CHECK))
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    assert max(xs) - min(xs) == pytest.approx(250.0, rel=1e-6)
    assert max(ys) - min(ys) == pytest.approx(250.0, rel=1e-6)


def test_scale_does_not_divide_by_zero_on_a_straight_line():
    pts = scale_to_square(resample([(0.0, 0.5), (1.0, 0.5)]))
    assert all(math.isfinite(x) and math.isfinite(y) for x, y in pts)


def test_a_thin_stroke_is_scaled_uniformly_so_tremor_is_not_magnified():
    # A long sweep with a 2 % wobble must stay a sweep, not become a zigzag.
    wobbly = [(i / 23, 0.5 + (0.02 if i % 2 else -0.02)) for i in range(24)]
    pts = scale_to_square(resample(wobbly))
    height = max(p[1] for p in pts) - min(p[1] for p in pts)
    width = max(p[0] for p in pts) - min(p[0] for p in pts)
    assert width == pytest.approx(250.0, rel=1e-6)
    assert height < 30.0, "the thin axis was stretched to the full square"


def test_translate_puts_the_centroid_at_the_origin():
    cx, cy = centroid(translate_to_origin(resample(CIRCLE)))
    assert cx == pytest.approx(0.0, abs=1e-6)
    assert cy == pytest.approx(0.0, abs=1e-6)


# ---- recognition ------------------------------------------------------------------


@pytest.fixture
def pen():
    return DollarRecognizer(pen_templates())


@pytest.fixture
def hand():
    return DollarRecognizer(hand_templates())


@pytest.mark.parametrize(
    "name,shape", [("circle", CIRCLE), ("check", CHECK), ("cross", CROSS), ("question", QUESTION)]
)
def test_each_pen_stroke_recognises_itself(pen, name, shape):
    result = pen.recognize(shape)
    assert result.name == name
    assert result.score > 0.97


@pytest.mark.parametrize(
    "name,shape", [("circle", CIRCLE), ("check", CHECK), ("cross", CROSS), ("question", QUESTION)]
)
def test_a_wobbly_hand_drawn_version_still_matches(pen, name, shape):
    result = pen.recognize(jitter(shape))
    assert result.name == name, f"{name} drawn roughly was read as {result.name}"
    assert result.score > 0.80


@pytest.mark.parametrize("factor,dx,dy", [(0.4, 0.0, 0.0), (3.0, 5.0, -2.0), (1.0, 10.0, 10.0)])
def test_size_and_position_do_not_matter(pen, factor, dx, dy):
    assert pen.recognize(scaled(CHECK, factor, dx, dy)).name == "check"


@pytest.mark.parametrize("degrees", [0, 30, 90, 180, 270])
def test_a_circle_is_recognised_whatever_angle_it_starts_at(pen, degrees):
    assert pen.recognize(rotated(CIRCLE, degrees)).name == "circle"


def test_direction_separates_the_two_sweeps(hand):
    right = hand.recognize(SWEEP_RIGHT)
    left = hand.recognize(SWEEP_LEFT)
    assert right.name == "sweep_right" and right.score > 0.95
    assert left.name == "sweep_left" and left.score > 0.95


def test_a_wobbly_sweep_keeps_its_direction(hand):
    assert hand.recognize(jitter(SWEEP_RIGHT, 0.03)).name == "sweep_right"
    assert hand.recognize(jitter(SWEEP_LEFT, 0.03)).name == "sweep_left"


def test_scribble_scores_low_enough_to_reject(pen):
    scribble = [(0.1, 0.1), (0.9, 0.2), (0.2, 0.8), (0.8, 0.9), (0.15, 0.5), (0.85, 0.45)]
    assert pen.recognize(scribble).score < 0.80


def test_too_few_points_is_not_a_stroke(pen):
    assert pen.recognize([]) is None
    assert pen.recognize([(0.0, 0.0)]) is None


def test_an_empty_recognizer_returns_nothing():
    assert DollarRecognizer([]).recognize(CIRCLE) is None


def test_score_is_bounded(pen):
    for shape in (CIRCLE, CHECK, CROSS, QUESTION):
        s = pen.recognize(shape).score
        assert 0.0 <= s <= 1.0


# ---- segmentation ------------------------------------------------------------------


def draw(watcher, shape, *, start=0.0, step=0.03, settle=0.5):
    """Feed a shape at ~30 Hz, then hold still, as a person would."""
    t = start
    event = None
    for p in shape:
        event = watcher.push(p, t) or event
        t += step
    last = shape[-1]
    end = t + settle
    while t <= end:
        event = watcher.push(last, t) or event
        t += step
    return event


@pytest.fixture
def watcher():
    w = StrokeWatcher("pen", pen_templates(), {"min_travel": 0.5, "refractory_s": 0.0})
    w.set_enabled(["circle", "check", "cross", "question"])
    return w


def test_a_drawn_stroke_is_reported_after_the_hand_settles(watcher):
    event = draw(watcher, jitter(CIRCLE))
    assert event is not None
    assert event.name == "circle" and event.source == "pen"


def test_nothing_fires_while_the_stroke_is_still_being_drawn(watcher):
    t = 0.0
    for p in CIRCLE:
        assert watcher.push(p, t) is None
        t += 0.03


def test_a_screen_that_binds_no_strokes_buffers_nothing(watcher):
    watcher.set_enabled([])
    assert not watcher.active
    assert draw(watcher, CIRCLE) is None


def test_only_the_strokes_this_screen_asked_for_can_fire(watcher):
    watcher.set_enabled(["check"])
    assert draw(watcher, jitter(CIRCLE)) is None, "circle is not bound here"
    assert draw(watcher, jitter(CHECK), start=10.0).name == "check"


def test_a_half_drawn_stroke_does_not_spoil_the_next(watcher):
    t = 0.0
    for p in CIRCLE[: len(CIRCLE) // 2]:
        watcher.push(p, t)
        t += 0.03
    watcher.push(None, t)
    assert draw(watcher, jitter(CHECK), start=t + 0.1).name == "check"


def test_a_short_twitch_is_not_a_stroke(watcher):
    assert draw(watcher, [(0.5, 0.5), (0.52, 0.5), (0.53, 0.51)]) is None


def test_the_refractory_window_stops_a_double_fire():
    w = StrokeWatcher("pen", pen_templates(), {"min_travel": 0.5, "refractory_s": 5.0})
    w.set_enabled(["circle"])
    assert draw(w, jitter(CIRCLE)) is not None
    assert draw(w, jitter(CIRCLE), start=2.0) is None, "fired again inside the refractory window"


def test_the_hand_watcher_reports_its_own_source():
    w = StrokeWatcher("hand", hand_templates(), {"min_travel": 0.5, "refractory_s": 0.0})
    w.set_enabled(["sweep_right", "sweep_left"])
    event = draw(w, jitter(SWEEP_RIGHT, 0.02))
    assert event.name == "sweep_right" and event.source == "hand"


def test_half_diagonal_matches_the_reference_square():
    assert HALF_DIAGONAL == pytest.approx(0.5 * math.sqrt(2) * 250.0)


# ---- the way people actually draw in the air -------------------------------------
#
# Found in use: not one stroke was recognised in any real session. Nobody pauses
# before drawing, and the tracked pen drops out for a frame now and then.


def approach_then(shape, frm=(0.05, 0.95)):
    """Move the pen in from elsewhere and draw straight on, with no pause."""
    start = shape[0]
    lead = [(frm[0] + (start[0] - frm[0]) * i / 15, frm[1] + (start[1] - frm[1]) * i / 15) for i in range(15)]
    return lead + list(shape)


@pytest.mark.parametrize("name,shape", [("circle", CIRCLE), ("check", CHECK), ("cross", CROSS), ("question", QUESTION)])
def test_moving_to_the_start_is_not_part_of_the_shape(watcher, name, shape):
    event = draw(watcher, approach_then(jitter(shape)))
    assert event is not None and event.accepted and event.name == name


def test_a_dropped_frame_is_ridden_through(watcher):
    shape = jitter(CIRCLE)
    with_gaps = [None if i % 9 == 4 else p for i, p in enumerate(shape)]
    t, event = 0.0, None
    for p in with_gaps:
        event = watcher.push(p, t) or event
        t += 0.03
    for _ in range(20):
        event = watcher.push(shape[-1], t) or event
        t += 0.03
    assert event is not None and event.name == "circle"


def test_losing_the_pen_for_longer_abandons_the_stroke(watcher):
    t = 0.0
    for p in CIRCLE[: len(CIRCLE) * 3 // 4]:
        watcher.push(p, t)
        t += 0.03
    watcher.push(None, t + 1.0)  # what was drawn is judged, then forgotten
    assert not watcher._points, "a second without the pen is not a pause"


def test_a_near_miss_is_reported_but_not_accepted():
    w = StrokeWatcher("pen", pen_templates(), {"min_travel": 0.5, "refractory_s": 0.0, "min_score": 0.99,
                                               "near_miss": 0.6})
    w.set_enabled(["circle"])
    event = draw(w, jitter(CIRCLE, amount=0.05))
    assert event is not None and event.name == "circle"
    assert event.accepted is False


def test_moving_the_pen_across_the_screen_is_not_a_near_miss(watcher):
    line = [(0.1 + 0.8 * i / 30, 0.2 + 0.6 * i / 30) for i in range(31)]
    assert draw(watcher, jitter(line, amount=0.004)) is None


# ---- swipes with the open hand --------------------------------------------------


def swipe(direction, ending, span=0.25, dur=0.3):
    x0, y, n = 0.5 - direction * span / 2, 0.55, int(dur * 30)
    pts = [(x0, y)] * 8
    for i in range(n + 1):
        s = (1 - math.cos(math.pi * i / n)) / 2
        pts.append((x0 + direction * span * s, y - 0.04 * math.sin(math.pi * s)))
    if ending == "drops":
        pts += [(pts[-1][0], y + 0.03 * i) for i in range(12)]
    elif ending == "stops":
        pts += [pts[-1]] * 12
    return pts + [None] * 15


@pytest.fixture
def hand_watcher():
    from anatomotion_vision.config import load_config

    w = StrokeWatcher("hand", hand_templates(), load_config()["actions"]["hand"])
    w.set_enabled(["sweep_left", "sweep_right"])
    return w


@pytest.mark.parametrize("ending", ["stops", "drops", "leaves the camera"])
@pytest.mark.parametrize("direction,name", [(1, "sweep_right"), (-1, "sweep_left")])
def test_a_quick_swipe_is_recognised_however_it_ends(hand_watcher, direction, name, ending):
    t, fired = 0.0, []
    for p in swipe(direction, ending):
        e = hand_watcher.push(p, t)
        if e and e.accepted:
            fired.append(e.name)
        t += 1 / 30
    assert fired == [name]


def test_a_slow_drift_of_the_open_hand_is_not_a_swipe(hand_watcher):
    t, fired = 0.0, 0
    for p in swipe(1, "stops", span=0.3, dur=2.0):
        e = hand_watcher.push(p, t)
        fired += bool(e and e.accepted)
        t += 1 / 30
    assert fired == 0


def test_a_steep_movement_is_not_a_swipe(hand_watcher):
    t, fired = 0.0, 0
    pts = [(0.3 + 0.012 * i, 0.3 + 0.012 * i) for i in range(20)] + [None] * 15  # 45 degrees, quick
    for p in pts:
        e = hand_watcher.push(p, t)
        fired += bool(e and e.accepted)
        t += 1 / 30
    assert fired == 0
