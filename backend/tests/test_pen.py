"""M2: color-tip detector, One-Euro filter, interaction box, pen/finger fallback."""

import cv2
import numpy as np
import pytest

from anatomotion_vision.config import load_config
from anatomotion_vision.interpretation.handedness import HandAssigner
from anatomotion_vision.interpretation.interpreter import Interpreter
from anatomotion_vision.interpretation.pointer import (
    DEFAULT_SMOOTHING,
    PenSelector,
    PointerConfig,
    PointerMapper,
)
from anatomotion_vision.perception.filters import OneEuro2D, OneEuroParams
from anatomotion_vision.perception.hands import HandObservation
from anatomotion_vision.perception.pen.base import PenCandidate
from anatomotion_vision.perception.pen.color_tip import ColorTipConfig, ColorTipDetector
from synth import ASPECT, Hand

W, H = 1280, 720
NEON_GREEN = (60, 255, 120)  # BGR, a highlighter-cap green
FPS = 30.0


def scene(seed: int = 0) -> np.ndarray:
    """A noisy, cluttered grey-brown background (desk/room-like), no saturated green."""
    rng = np.random.default_rng(seed)
    img = np.full((H, W, 3), (90, 100, 115), np.uint8)
    img = cv2.add(img, rng.integers(0, 30, (H, W, 3), dtype=np.uint8))
    cv2.rectangle(img, (100, 400), (400, 700), (60, 80, 140), -1)  # skin-ish/orange-brown block
    cv2.rectangle(img, (900, 50), (1200, 300), (40, 40, 160), -1)  # red poster
    return img


def obs(hand: Hand) -> HandObservation:
    return HandObservation(np.array(hand.landmarks(), np.float32), hand.handedness, hand.score)


# ---- color detector ----------------------------------------------------------


@pytest.mark.parametrize(
    "radius, label",
    [(6, "~100 cm: 1.5 cm cap is ~13 px wide"), (15, "~40 cm"), (30, "very close")],
)
def test_color_tip_finds_cap_with_subpixel_accuracy(radius, label):
    img = scene()
    cx, cy = 777.3, 333.7
    cv2.circle(img, (round(cx * 16), round(cy * 16)), radius * 16, NEON_GREEN, -1, cv2.LINE_AA, shift=4)
    cands = ColorTipDetector(ColorTipConfig()).detect(img)
    assert len(cands) == 1, label
    tx, ty = cands[0].tip[0] * W, cands[0].tip[1] * H
    assert abs(tx - cx) < 1.0 and abs(ty - cy) < 1.0, (label, tx, ty)
    assert cands[0].conf > 0.3


def test_color_tip_ignores_background_and_huge_green_areas():
    det = ColorTipDetector(ColorTipConfig())
    assert det.detect(scene()) == []
    img = scene()
    cv2.rectangle(img, (0, 0), (500, 400), NEON_GREEN, -1)  # a green wall/shirt: too big for a tip
    assert det.detect(img) == []


def test_color_tip_works_in_a_dim_room():
    img = (scene().astype(np.float32) * 0.5).astype(np.uint8)
    cv2.circle(img, (640, 360), 10, (40, 140, 70), -1)  # same cap, half as bright
    cands = ColorTipDetector(ColorTipConfig()).detect(img)
    assert len(cands) == 1


def test_color_presets_and_overrides():
    img = scene()
    cv2.circle(img, (300, 200), 10, (200, 40, 220), -1)  # magenta
    assert ColorTipDetector(ColorTipConfig(color="green")).detect(img) == []
    assert len(ColorTipDetector(ColorTipConfig(color="magenta")).detect(img)) == 1
    custom = ColorTipConfig.from_config({"hsv_low": [140, 90, 90], "hsv_high": [172, 255, 255]})
    assert len(ColorTipDetector(custom).detect(img)) == 1


# ---- One-Euro ------------------------------------------------------------------


def test_one_euro_removes_jitter_when_still():
    rng = np.random.default_rng(1)
    f = OneEuro2D(DEFAULT_SMOOTHING["medium"])
    raw, out = [], []
    for i in range(120):
        x = 0.5 + rng.normal(0, 0.004)
        raw.append(x)
        out.append(f(x, 0.5, i / FPS)[0])
    assert np.std(out[30:]) < np.std(raw[30:]) / 3


def test_one_euro_more_smoothing_means_more_lag():
    def lag(level: str) -> float:
        f = OneEuro2D(DEFAULT_SMOOTHING[level])
        f(0.0, 0.0, 0.0)
        return 1.0 - f(1.0, 0.0, 1 / FPS)[0]  # after one frame of a step to 1.0

    assert lag("low") < lag("medium") < lag("high")


def test_one_euro_speed_reduces_lag():
    """beta: during fast motion the cutoff rises, so the filter lags less than a fixed low cutoff."""
    adaptive = OneEuro2D(OneEuroParams(min_cutoff=1.0, beta=10.0))
    fixed = OneEuro2D(OneEuroParams(min_cutoff=1.0, beta=0.0))
    for i in range(15):
        x = i * 0.03  # 0.9 screen widths per second
        a, b = adaptive(x, 0, i / FPS)[0], fixed(x, 0, i / FPS)[0]
    assert (x - a) < (x - b) / 2


# ---- pen selection ---------------------------------------------------------------


def test_selector_rejects_green_things_far_from_hands():
    sel = PenSelector(PointerConfig(), ASPECT)
    dh = Hand("open", (0.6, 0.7), handedness="right")
    tip = dh.landmarks()[8]
    near = PenCandidate(tip=(tip[0], tip[1] - 0.05), area=0.0002, conf=0.8)
    mug = PenCandidate(tip=(0.1, 0.9), area=0.001, conf=1.0)  # bigger, but nowhere near a hand
    assert sel.select([mug], [obs(dh)], 0.0) is None
    assert sel.select([mug, near], [obs(dh)], 0.1) == near


def test_selector_keeps_the_current_track_over_a_bigger_blob():
    sel = PenSelector(PointerConfig(), ASPECT)
    dh = Hand("open", (0.5, 0.56), handedness="right")
    a = PenCandidate(tip=(0.5, 0.5), area=0.0002, conf=0.8)
    assert sel.select([a], [obs(dh)], 0.0) == a
    moved = PenCandidate(tip=(0.52, 0.5), area=0.0002, conf=0.8)
    big = PenCandidate(tip=(0.3, 0.3), area=0.002, conf=1.0)
    # The hand has gone for a frame; an established track still coasts.
    assert sel.select([big, moved], [], 1 / FPS) == moved


def test_a_new_track_needs_a_hand_in_view():
    """A pen is held in a hand. Without this rule, any green thing in the room
    became the cursor the moment no hand was visible - which on an ordinary
    desk was about a quarter of all frames."""
    sel = PenSelector(PointerConfig(), ASPECT)
    blob = PenCandidate(tip=(0.3, 0.3), area=0.002, conf=1.0)
    assert sel.select([blob], [], 0.0) is None
    assert sel.select([blob], [], 0.1) is None


def test_an_established_track_does_not_survive_a_long_absence():
    sel = PenSelector(PointerConfig(), ASPECT)
    dh = Hand("open", (0.5, 0.56), handedness="right")
    tip = PenCandidate(tip=(0.5, 0.5), area=0.0002, conf=0.8)
    assert sel.select([tip], [obs(dh)], 0.0) == tip
    # Past track_memory_s with no hand: the track is not re-established.
    assert sel.select([tip], [], 5.0) is None


def test_the_rule_can_be_switched_off():
    # Keeps the door open for a setup with no hand tracking at all.
    sel = PenSelector(PointerConfig(require_hand=False), ASPECT)
    blob = PenCandidate(tip=(0.3, 0.3), area=0.002, conf=1.0)
    assert sel.select([blob], [], 0.0) == blob


# ---- interaction box + fallback ------------------------------------------------------


def mapper(**kw) -> PointerMapper:
    return PointerMapper(PointerConfig(**kw), DEFAULT_SMOOTHING)


def test_interaction_box_maps_and_clamps():
    m = mapper()
    assert m.to_screen(0.2, 0.2) == (0.0, 0.0)
    assert m.to_screen(0.5, 0.5) == pytest.approx((0.5, 0.5))
    assert m.to_screen(0.8, 0.8) == pytest.approx((1.0, 1.0))
    assert m.to_screen(0.95, 0.05) == (1.0, 0.0)  # outside the box: clamped to the edge
    m.set_box(0.1, 0.3, 0.5, 0.9)  # calibration corners
    assert m.to_screen(0.3, 0.6) == pytest.approx((0.5, 0.5))
    m.set_box(0.5, 0.5, 0.51, 0.9)  # degenerate box is refused
    assert m.box == (0.1, 0.3, 0.5, 0.9)


def test_pen_pointer_coasts_through_brief_misses():
    m = mapper()
    pen = PenCandidate(tip=(0.5, 0.5), area=0.0002, conf=0.9)
    dh = obs(Hand("open", (0.6, 0.7), handedness="right"))
    assert m.update(0.0, pen, dh) == (m.update(0.0, pen, dh)[0], "ok")
    p, state = m.update(2 / FPS, None, dh)  # one missed frame
    assert p is not None and p.src == "pen" and state == "low"
    p, state = m.update(0.5, None, dh)  # gone for 0.5 s: nothing yet (fallback is at 3 s)
    assert p is None and state == "lost"


def test_finger_fallback_after_3s_and_pen_takes_back_over():
    m = mapper()
    dh = obs(Hand("open", (0.5, 0.6), handedness="right"))
    t = 0.0
    while t < 2.9:
        p, _ = m.update(t, None, dh)
        assert p is None
        t += 1 / FPS
    t = 3.05
    p, state = m.update(t, None, dh)
    assert p is not None and p.src == "finger" and state == "lost"
    pen = PenCandidate(tip=(0.5, 0.5), area=0.0002, conf=0.9)
    srcs = []
    for _ in range(4):
        t += 1 / FPS
        srcs.append(m.update(t, pen, dh)[0].src)  # type: ignore[union-attr]
    assert srcs == ["finger", "finger", "pen", "pen"]  # needs 3 stable detections


def test_hand_only_mode_always_uses_the_finger():
    m = mapper()
    m.mode = "hand_only"
    dh = obs(Hand("open", (0.5, 0.6), handedness="right"))
    pen = PenCandidate(tip=(0.5, 0.5), area=0.0002, conf=0.9)
    p, state = m.update(0.0, pen, dh)
    assert p is not None and p.src == "finger" and state == "lost"


# ---- DH/NDH by pen ---------------------------------------------------------------


def test_pen_hand_becomes_dominant_even_if_mediapipe_mislabels_it():
    a = Hand("open", (0.3, 0.7), handedness="left")  # true NDH
    b = Hand("open", (0.7, 0.7), handedness="left")  # true DH, mislabelled "left"
    tip = b.landmarks()[8]
    assigner = HandAssigner(dominant="right")
    for _ in range(10):
        dh, ndh = assigner.assign([obs(a), obs(b)], pen_tip=(tip[0], tip[1]))
    assert dh is not None and ndh is not None
    assert dh.landmarks[0, 0] == pytest.approx(0.7) and ndh.landmarks[0, 0] == pytest.approx(0.3)


def test_interpreter_end_to_end_pen_pointer():
    interp = Interpreter(load_config(), aspect=ASPECT)
    dh = Hand("open", (0.6, 0.75), handedness="right")
    ndh = Hand("open", (0.3, 0.75), handedness="left")
    tip = dh.landmarks()[8]
    pen = [PenCandidate(tip=(tip[0], tip[1] - 0.04), area=0.0003, conf=0.9),
           PenCandidate(tip=(0.05, 0.05), area=0.001, conf=1.0)]  # distractor
    step = None
    for i in range(10):
        step = interp.step([obs(ndh), obs(dh)], i / FPS, pen)
    assert step is not None and step.pointer is not None
    assert step.pointer.src == "pen" and step.pen == "ok"
    assert step.pen_tip == pen[0]
    assert step.ndh.present and step.ndh_obs is not None
    assert step.ndh_obs.landmarks[0, 0] == pytest.approx(0.3)


def test_two_hands_in_changing_order_never_crash_the_assigner():
    """Regression: matching the second track called list.remove -> dataclass __eq__ on numpy arrays."""
    a = obs(Hand("open", (0.3, 0.7), handedness="left"))
    b = obs(Hand("open", (0.7, 0.7), handedness="right"))
    assigner = HandAssigner(dominant="right")
    for i in range(20):
        hands = [a, b] if i % 2 else [b, a]
        dh, ndh = assigner.assign(hands, pen_tip=(0.7, 0.6) if i % 3 == 0 else None)
    assert dh is b and ndh is a
