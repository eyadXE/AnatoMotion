"""The organ-card detector (Phase IV item 2: the object route to a module).

Two layers:

* the **state machine** - how many agreeing frames it takes, what a miss does,
  what the refractory window does - tested with a stubbed network, because none
  of that behaviour depends on the weights;
* the **trained model** - tested against freshly synthesised images if
  `models/organ_cards.onnx` is present, and skipped if it is not, so a clone
  without the model still has a green suite.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from anatomotion_vision.perception.cards import CardDetection, CardDetector, CardDetectorConfig

FRAME = np.zeros((360, 640, 3), np.uint8)
MODEL = Path(__file__).resolve().parents[1] / "models" / "organ_cards.onnx"


class Stub(CardDetector):
    """A detector whose network is replaced by a script of answers."""

    def __init__(self, answers, cfg: CardDetectorConfig | None = None) -> None:
        super().__init__(cfg or CardDetectorConfig(model="nope.onnx", every_s=0.0))
        self.net = object()  # just has to be non-None
        self.answers = list(answers)
        self.calls = 0

    def predict(self, bgr, verify=None):  # type: ignore[override]
        answer = self.answers[min(self.calls, len(self.answers) - 1)]
        self.calls += 1
        return answer

    @property
    def answers(self):
        return self._answers

    @answers.setter
    def answers(self, value):
        self._answers = list(value)
        self.calls = 0


def card(organ="heart", conf=0.97, width=0.4) -> CardDetection:
    return CardDetection(organ, conf, (0.5, 0.5, width, width * 1.33))


def feed(detector: CardDetector, frames: int, start: float = 100.0, step: float = 1 / 30):
    """Run `frames` camera frames; return everything it chose to report."""
    fired = []
    t = start
    for _ in range(frames):
        out = detector.update(FRAME, t)
        if out is not None:
            fired.append(out)
        t += step
    return fired


# ---- how sure it has to be --------------------------------------------------------


def test_one_confident_frame_is_not_enough():
    """Opening a lesson nobody asked for, mid-sentence, is a bad failure."""
    detector = Stub([card()])
    assert feed(detector, 1) == []


def test_it_fires_once_the_card_has_been_held_up_long_enough():
    detector = Stub([card()])
    fired = feed(detector, 10)
    assert len(fired) == 1
    assert fired[0].organ == "heart"


def test_the_number_of_frames_it_waits_is_the_configured_one():
    detector = Stub([card()], CardDetectorConfig(model="nope.onnx", every_s=0.0, hits=6))
    assert feed(detector, 5) == []
    assert len(feed(detector, 1, start=200.0)) == 1


def test_an_unsure_prediction_never_counts():
    detector = Stub([card(conf=0.5)])
    assert feed(detector, 30) == []


def test_a_card_too_far_away_is_ignored():
    # A card across the room is not a deliberate "look at this", and is too
    # small for the network to be read reliably anyway.
    detector = Stub([card(width=0.04)])
    assert feed(detector, 30) == []


def test_background_frames_fire_nothing():
    detector = Stub([None])
    assert feed(detector, 30) == []


# ---- flicker and switching ---------------------------------------------------------


def test_one_blurred_frame_does_not_restart_the_count():
    detector = Stub([card(), card(), None, card(), card(), card()])
    assert len(feed(detector, 6)) == 1


def test_a_long_gap_does_restart_it():
    detector = Stub([card(), card(), None, None, None, card(), card()])
    assert feed(detector, 7) == []


def test_swapping_cards_starts_the_new_one_from_scratch():
    detector = Stub([card("heart"), card("heart"), card("brain"), card("brain"), card("brain"), card("brain")])
    fired = feed(detector, 6)
    assert [f.organ for f in fired] == ["brain"]


def test_holding_one_card_up_does_not_open_the_module_twice():
    detector = Stub([card()])
    fired = feed(detector, 60)  # two seconds of holding it there
    assert len(fired) == 1


def test_holding_it_up_without_putting_it_down_never_fires_twice():
    """The loop a student cannot escape: the card is still in shot when the
    module opens, so after the refractory window it opens again, and again."""
    detector = Stub([card()])
    first = feed(detector, 10, start=100.0)
    second = feed(detector, 200, start=110.0)  # six seconds of still holding it
    assert len(first) == 1
    assert second == []


def test_putting_it_down_and_holding_it_up_again_fires_again():
    detector = Stub([card()])
    first = feed(detector, 10, start=100.0)
    detector.answers = [None]  # put it down
    feed(detector, 10, start=105.0)
    detector.answers = [card()]  # and show it again
    second = feed(detector, 10, start=110.0)
    assert len(first) == len(second) == 1


# ---- rate limiting and absence ------------------------------------------------------


def test_it_does_not_run_on_every_frame():
    detector = Stub([card()], CardDetectorConfig(model="nope.onnx", every_s=0.5, hits=2))
    feed(detector, 30)  # one second of 30 fps
    assert detector.calls <= 3


def test_losing_the_camera_clears_the_count():
    detector = Stub([card()])
    detector.update(FRAME, 100.0)
    detector.update(FRAME, 100.1)
    detector.update(None, 100.2)
    assert detector.pending == (None, 0.0)


def test_without_a_model_it_is_simply_off():
    """The object route is optional: the gesture route is the other half of the
    comparison and must work on a machine that never trained anything."""
    detector = CardDetector(CardDetectorConfig(model="definitely/not/here.onnx"))
    assert detector.ready is False
    assert detector.update(FRAME, 1.0) is None


def test_progress_is_reported_while_it_makes_up_its_mind():
    detector = Stub([card()])
    feed(detector, 2)
    organ, progress = detector.pending
    assert organ == "heart"
    assert 0.0 < progress < 1.0


# ---- the trained model --------------------------------------------------------------


@pytest.mark.skipif(not MODEL.exists(), reason="organ_cards.onnx not built yet")
@pytest.mark.parametrize("organ", ["heart", "brain", "lungs", "liver", "kidney", "arm"])
def test_the_trained_model_recognises_each_card(organ):
    """Freshly synthesised frames, not the validation set: the generator is
    seeded differently here, so these are images the model has never seen."""
    import sys

    sys.path.insert(0, str(MODEL.parents[2] / "training"))
    from build_dataset import ORGANS, load_cards, sample  # type: ignore[import-not-found]

    rng = np.random.default_rng(hash(organ) % 10_000)
    cards = load_cards(112)
    detector = CardDetector(CardDetectorConfig(model=str(MODEL), every_s=0.0))
    assert detector.ready

    right = 0
    tries = 25
    for _ in range(tries):
        while True:
            image, label, _ = sample(cards, rng, 112, p_background=0.0)
            if label == ORGANS.index(organ):
                break
        # The classifier alone: at 112 px a card can be 13 px across, far too
        # small for the geometric gate, which is a full-frame check.
        found = detector.predict(image, verify=False)
        if found is not None and found.organ == organ:
            right += 1
    assert right >= int(tries * 0.8), f"{organ}: {right}/{tries}"


@pytest.mark.skipif(not MODEL.exists(), reason="organ_cards.onnx not built yet")
def test_the_trained_model_leaves_an_empty_room_alone():
    import sys

    sys.path.insert(0, str(MODEL.parents[2] / "training"))
    from build_dataset import load_cards, sample  # type: ignore[import-not-found]

    rng = np.random.default_rng(99)
    cards = load_cards(112)
    detector = CardDetector(CardDetectorConfig(model=str(MODEL), every_s=0.0, conf=0.8))
    false_alarms = 0
    for _ in range(40):
        image, _, _ = sample(cards, rng, 112, p_background=1.0)
        found = detector.predict(image, verify=False)
        if found is not None and found.conf >= 0.8:
            false_alarms += 1
    assert false_alarms <= 4


# ---- the wiring from the camera loop to the websocket --------------------------------


def test_the_pipeline_reports_a_card_as_an_event():
    """`_watch_cards` -> `drain_cards` -> `protocol.card_message`, without a camera."""
    from anatomotion_vision.pipeline import CardEvent, LivePipeline
    from anatomotion_vision.transport import protocol

    pipeline = LivePipeline.__new__(LivePipeline)  # no camera, no threads
    import threading

    pipeline._lock = threading.Lock()
    pipeline._card_events = []
    pipeline.cards = Stub([card("lungs")])
    pipeline.cards_enabled = True

    t = 100.0
    for _ in range(10):
        pipeline._watch_cards(FRAME, t)
        t += 1 / 30

    events = pipeline.drain_cards()
    assert len(events) == 1
    assert isinstance(events[0], CardEvent)
    assert pipeline.drain_cards() == []  # drained once, not twice

    msg = protocol.card_message(events[0])
    assert msg["type"] == "card"
    assert msg["organ"] == "lungs"
    assert len(msg["box"]) == 4


def test_switching_the_detector_off_clears_what_it_had_seen():
    """A screen change must not leave half a card counted for the next screen."""
    from anatomotion_vision.pipeline import LivePipeline

    pipeline = LivePipeline.__new__(LivePipeline)
    import threading

    pipeline._lock = threading.Lock()
    pipeline._card_events = []
    pipeline.cards = Stub([card()])
    pipeline.cards_enabled = False

    pipeline.set_cards(True)
    pipeline._watch_cards(FRAME, 100.0)
    pipeline._watch_cards(FRAME, 100.1)
    assert pipeline.cards.pending[0] == "heart"

    pipeline.set_cards(False)
    assert pipeline.cards.pending == (None, 0.0)


# ---- the geometric gate (R2a: a classification is never acted on alone) -------------


def render_card_in_frame(organ: str, angle: float = 0.0, scale: float = 0.45, rng=None):
    """Put a real card image into a 1280 x 720 frame, the size a webcam sees."""
    import sys

    sys.path.insert(0, str(MODEL.parents[2] / "training"))
    from make_cards import OUT as CARDS  # type: ignore[import-not-found]

    card_img = cv2.imread(str(CARDS / f"{organ}.png"), cv2.IMREAD_COLOR)
    frame = np.full((720, 1280, 3), 60, np.uint8)
    frame[:, :, 1] = 75  # a dull room, not black
    ch, cw = card_img.shape[:2]
    target_h = scale * 720
    target_w = target_h * cw / ch
    cx, cy = 640.0, 360.0
    hw, hh = target_w / 2, target_h / 2
    dst = np.array(
        [[cx - hw, cy - hh], [cx + hw, cy - hh], [cx + hw, cy + hh], [cx - hw, cy + hh]], np.float32
    )
    if angle:
        rad = np.deg2rad(angle)
        rot = np.array([[np.cos(rad), -np.sin(rad)], [np.sin(rad), np.cos(rad)]], np.float32)
        centre = dst.mean(axis=0)
        dst = ((dst - centre) @ rot.T + centre).astype(np.float32)
    src = np.array([[0, 0], [cw, 0], [cw, ch], [0, ch]], np.float32)
    matrix = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(card_img, matrix, (1280, 720))
    mask = cv2.warpPerspective(np.full((ch, cw), 255, np.uint8), matrix, (1280, 720))
    frame[mask > 0] = warped[mask > 0]
    return frame, dst


@pytest.mark.parametrize("organ", ["heart", "brain", "lungs", "liver", "kidney", "arm"])
def test_the_gate_finds_the_four_corners_of_a_real_card(organ):
    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad

    frame, truth = render_card_in_frame(organ)
    # Give it the box the classifier would produce, loosely.
    x0, y0 = truth[:, 0].min(), truth[:, 1].min()
    x1, y1 = truth[:, 0].max(), truth[:, 1].max()
    box = ((x0 + x1) / 2 / 1280, (y0 + y1) / 2 / 720, (x1 - x0) / 1280, (y1 - y0) / 720)

    quad = find_card_quad(frame, box, organ, QuadConfig())
    assert quad is not None, f"{organ}: no quad found"
    # Each corner within a few per cent of the frame of where it really is.
    for corner in quad:
        nearest = min(float(np.linalg.norm(corner - t)) for t in truth)
        assert nearest < 40, f"{organ}: corner off by {nearest:.0f}px"


def test_the_gate_rejects_an_empty_room():
    """This is the check that stops the classifier opening a module at a wall."""
    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad

    rng = np.random.default_rng(5)
    for organ in ["heart", "brain", "lungs", "liver", "kidney", "arm"]:
        room = (rng.random((720, 1280, 3)) * 90 + 40).astype(np.uint8)
        room = cv2.GaussianBlur(room, (0, 0), 9)
        assert find_card_quad(room, (0.5, 0.5, 0.4, 0.5), organ, QuadConfig()) is None


def test_the_gate_rejects_a_plain_coloured_rectangle_with_no_card_in_it():
    # A red notebook is not the heart card: the band has to surround something.
    from anatomotion_vision.perception.cards.quad import CARD_BGR, QuadConfig, find_card_quad

    frame = np.full((720, 1280, 3), 50, np.uint8)
    cv2.rectangle(frame, (500, 200), (560, 520), CARD_BGR["heart"], -1)  # a thin strip
    quad = find_card_quad(frame, (0.41, 0.5, 0.1, 0.5), "heart", QuadConfig())
    assert quad is None


def test_a_card_at_an_angle_still_gives_a_pose():
    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad, pose_from_quad

    cfg = QuadConfig()
    frame, truth = render_card_in_frame("brain", angle=18.0)
    x0, y0 = truth[:, 0].min(), truth[:, 1].min()
    x1, y1 = truth[:, 0].max(), truth[:, 1].max()
    box = ((x0 + x1) / 2 / 1280, (y0 + y1) / 2 / 720, (x1 - x0) / 1280, (y1 - y0) / 720)
    quad = find_card_quad(frame, box, "brain", cfg)
    assert quad is not None

    pose = pose_from_quad(quad, frame.shape, cfg)
    assert pose is not None
    assert pose.source == "card"
    # Centred in frame and facing the camera: it should be roughly straight ahead.
    x, y, z = pose.position
    assert abs(x) < 0.05 and abs(y) < 0.05
    assert 0.1 < z < 1.5
    assert pose.size_m == cfg.card_height_m


def test_a_bigger_card_is_solved_as_a_nearer_one():
    """Sanity on the pose: the only cue for distance is how big it looks."""
    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad, pose_from_quad

    cfg = QuadConfig()
    distances = []
    for scale in (0.30, 0.60):
        frame, truth = render_card_in_frame("lungs", scale=scale)
        x0, y0 = truth[:, 0].min(), truth[:, 1].min()
        x1, y1 = truth[:, 0].max(), truth[:, 1].max()
        box = ((x0 + x1) / 2 / 1280, (y0 + y1) / 2 / 720, (x1 - x0) / 1280, (y1 - y0) / 720)
        quad = find_card_quad(frame, box, "lungs", cfg)
        assert quad is not None
        pose = pose_from_quad(quad, frame.shape, cfg)
        assert pose is not None
        distances.append(pose.position[2])
    assert distances[1] < distances[0] * 0.75


@pytest.mark.skipif(not MODEL.exists(), reason="organ_cards.onnx not built yet")
@pytest.mark.parametrize("organ", ["heart", "brain", "lungs", "kidney"])
def test_the_whole_path_fires_on_a_card_and_not_on_a_room(organ):
    """Classifier + geometric gate + the frame counter, at the size a webcam sees."""
    detector = CardDetector(CardDetectorConfig(model=str(MODEL), every_s=0.0))
    assert detector.ready

    frame, _ = render_card_in_frame(organ)
    fired = [detector.update(frame, 100.0 + i / 30) for i in range(12)]
    hits = [f for f in fired if f is not None]
    assert len(hits) == 1, f"{organ}: fired {len(hits)} times"
    assert hits[0].organ == organ
    assert hits[0].quad is not None  # the gate ran and found the corners

    # And a dull room, same detector, must fire nothing at all.
    detector.rearm()
    rng = np.random.default_rng(7)
    room = cv2.GaussianBlur((rng.random((720, 1280, 3)) * 90 + 40).astype(np.uint8), (0, 0), 7)
    assert [detector.update(room, 200.0 + i / 30) for i in range(30)] == [None] * 30


# ---- the AR pose, and holding it steady (item 3) ------------------------------


def _angle_of(quaternion) -> float:
    """How far a quaternion rotates, in degrees."""
    import math

    w = min(1.0, abs(quaternion[3]))
    return math.degrees(2 * math.acos(w))


def test_un_mirroring_and_reflecting_is_a_round_trip():
    """Measured, not assumed.

    The camera image is a selfie view - a left-handed view of the world - and
    `solvePnP` assumes a right-handed one, so the principled thing is to
    un-mirror the corners, solve, and reflect the answer back. It turns out
    that for a *planar* target with consistently ordered corners the two
    operations cancel exactly, and the pose is the same either way.

    This test exists to record that, because the reflection looks like it
    should matter and it does not. If the AR organ ever comes out mirrored, the
    cause is downstream of here - which is why the viewer has a Flip button
    rather than a cleverer solver.
    """
    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad, pose_from_quad

    cfg = QuadConfig()
    for angle in (0.0, 22.0, -22.0):
        frame, truth = render_card_in_frame("heart", angle=angle, scale=0.45)
        x0, y0 = truth[:, 0].min(), truth[:, 1].min()
        x1, y1 = truth[:, 0].max(), truth[:, 1].max()
        box = ((x0 + x1) / 2 / 1280, (y0 + y1) / 2 / 720, (x1 - x0) / 1280, (y1 - y0) / 720)
        quad = find_card_quad(frame, box, "heart", cfg)
        assert quad is not None

        fixed = pose_from_quad(quad, frame.shape, cfg, mirrored=True)
        naive = pose_from_quad(quad, frame.shape, cfg, mirrored=False)
        assert fixed is not None and naive is not None
        assert fixed.position == pytest.approx(naive.position, abs=0.002)
        for a, b in zip(fixed.quaternion, naive.quaternion):
            assert a == pytest.approx(b, abs=0.02)


def test_a_card_held_flat_on_is_solved_flat_on():
    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad, pose_from_quad

    cfg = QuadConfig()
    frame, truth = render_card_in_frame("heart", scale=0.45)
    x0, y0 = truth[:, 0].min(), truth[:, 1].min()
    x1, y1 = truth[:, 0].max(), truth[:, 1].max()
    box = ((x0 + x1) / 2 / 1280, (y0 + y1) / 2 / 720, (x1 - x0) / 1280, (y1 - y0) / 720)
    quad = find_card_quad(frame, box, "heart", cfg)
    assert quad is not None
    pose = pose_from_quad(quad, frame.shape, cfg)
    assert pose is not None
    assert _angle_of(pose.quaternion) < 25


def test_a_card_rolled_in_the_picture_is_solved_rolled_the_same_way():
    """Turn the card clockwise and the organ has to turn clockwise with it."""
    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad, pose_from_quad

    cfg = QuadConfig()
    rolls = {}
    for angle in (22.0, -22.0):
        frame, truth = render_card_in_frame("brain", angle=angle, scale=0.45)
        x0, y0 = truth[:, 0].min(), truth[:, 1].min()
        x1, y1 = truth[:, 0].max(), truth[:, 1].max()
        box = ((x0 + x1) / 2 / 1280, (y0 + y1) / 2 / 720, (x1 - x0) / 1280, (y1 - y0) / 720)
        quad = find_card_quad(frame, box, "brain", cfg)
        assert quad is not None
        pose = pose_from_quad(quad, frame.shape, cfg)
        assert pose is not None
        rolls[angle] = pose.quaternion[2]  # z: roll about the view axis
    assert rolls[22.0] * rolls[-22.0] < 0, "opposite rolls must come out opposite"
    assert abs(rolls[22.0]) > 0.1


def test_both_solutions_put_the_organ_on_the_card():
    """Whichever way it is solved, the organ has to land where the card looks -
    the reflection changes the *orientation*, not the placement."""
    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad, pose_from_quad

    cfg = QuadConfig()
    frame, truth = render_card_in_frame("lungs", scale=0.4)
    shift = 240
    moved = np.roll(frame, -shift, axis=1)
    truth = truth - np.array([shift, 0], np.float32)
    x0, y0 = truth[:, 0].min(), truth[:, 1].min()
    x1, y1 = truth[:, 0].max(), truth[:, 1].max()
    box = ((x0 + x1) / 2 / 1280, (y0 + y1) / 2 / 720, (x1 - x0) / 1280, (y1 - y0) / 720)
    quad = find_card_quad(moved, box, "lungs", cfg)
    assert quad is not None

    fixed = pose_from_quad(quad, moved.shape, cfg, mirrored=True)
    naive = pose_from_quad(quad, moved.shape, cfg, mirrored=False)
    assert fixed is not None and naive is not None
    assert fixed.position[0] == pytest.approx(naive.position[0], abs=0.01)
    assert fixed.position[2] == pytest.approx(naive.position[2], rel=0.05)


def test_the_filter_holds_the_organ_through_a_missed_frame():
    """A card missed to motion blur must not make the organ blink out."""
    from anatomotion_vision.perception.anchor import AnchorPose
    from anatomotion_vision.perception.cards import AnchorFilter

    pose = AnchorPose("card", (0.0, 0.0, 0.4), (0.0, 0.0, 0.0, 1.0), 0.12, 1.0, None)
    f = AnchorFilter()
    assert f.update(pose, 0.0) is not None
    assert f.update(None, 0.03) is not None  # coasting
    assert f.update(None, 0.5) is None  # gone long enough to be gone


def test_the_filter_smooths_jitter_but_not_movement():
    from anatomotion_vision.perception.anchor import AnchorPose
    from anatomotion_vision.perception.cards import AnchorFilter

    def at(x):
        return AnchorPose("card", (x, 0.0, 0.4), (0.0, 0.0, 0.0, 1.0), 0.12, 1.0, None)

    f = AnchorFilter()
    f.update(at(0.0), 0.0)
    jittered = f.update(at(0.01), 0.03)  # 1 cm of noise
    assert jittered is not None and 0.0 < jittered.position[0] < 0.01

    f2 = AnchorFilter()
    f2.update(at(0.0), 0.0)
    moved = f2.update(at(0.3), 0.03)  # 30 cm: the card was moved
    assert moved is not None and moved.position[0] == pytest.approx(0.3)


def test_the_filter_never_spins_the_long_way_round():
    """q and -q are the same rotation; interpolating between them is a tumble."""
    from anatomotion_vision.perception.anchor import AnchorPose
    from anatomotion_vision.perception.cards import AnchorFilter

    half = np.deg2rad(45) / 2
    q = (0.0, float(np.sin(half)), 0.0, float(np.cos(half)))  # 45 degrees about y
    negated = tuple(-v for v in q)
    f = AnchorFilter()
    f.update(AnchorPose("card", (0.0, 0.0, 0.4), q, 0.12, 1.0, None), 0.0)
    out = f.update(AnchorPose("card", (0.0, 0.0, 0.4), negated, 0.12, 1.0, None), 0.03)
    assert out is not None
    # Same rotation, so nothing should have moved.
    assert abs(abs(out.quaternion[1]) - abs(q[1])) < 1e-6
    assert abs(abs(out.quaternion[3]) - abs(q[3])) < 1e-6
    # Had the hemisphere not been fixed, interpolating q towards -q would have
    # passed through the identity: a full tumble between two identical poses.


def test_the_anchor_names_the_card_it_sits_on():
    """R2: holding up the brain card puts a brain in your hand, whatever module
    happens to be open behind the AR view."""
    from anatomotion_vision.interpretation.frame_source import ARAnchor
    from anatomotion_vision.transport import protocol
    from anatomotion_vision.interpretation.frame_source import FrameState

    anchor = ARAnchor(
        source="card",
        position=(0.0, 0.0, 0.4),
        quaternion=(0.0, 0.0, 0.0, 1.0),
        size_m=0.12,
        conf=0.9,
        id=None,
        organ="brain",
    )
    msg = protocol.frame_message(FrameState(anchor=anchor))
    assert msg["anchor"]["organ"] == "brain"
    assert msg["anchor"]["source"] == "card"


def test_an_anchor_without_a_card_names_no_organ():
    from anatomotion_vision.interpretation.frame_source import ARAnchor, FrameState
    from anatomotion_vision.transport import protocol

    anchor = ARAnchor("card", (0.0, 0.0, 0.4), (0.0, 0.0, 0.0, 1.0), 0.12, 0.9)
    msg = protocol.frame_message(FrameState(anchor=anchor))
    assert msg["anchor"]["organ"] is None


def test_the_corners_fit_the_card_on_simulated_photographs():
    """Accuracy of the geometric gate against the generator's exact boxes, at
    the size of a real frame. The first version scored 0.81 here."""
    import sys

    sys.path.insert(0, str(MODEL.parents[2] / "training"))
    from build_dataset import ORGANS, load_cards, sample  # type: ignore[import-not-found]

    from anatomotion_vision.perception.cards.quad import QuadConfig, find_card_quad

    rng, size, scores = np.random.default_rng(5), 720, []
    cards = load_cards(size)
    while len(scores) < 80:
        image, label, box = sample(cards, rng, size, p_background=0.0)
        if label >= len(ORGANS):
            continue
        quad = find_card_quad(image, box, ORGANS[label], QuadConfig())
        if quad is None:
            scores.append(0.0)
            continue
        cx, cy, w, h = (v * size for v in box)
        (left, top), (right, bottom) = quad.min(axis=0), quad.max(axis=0)
        overlap = max(0.0, min(right, cx + w / 2) - max(left, cx - w / 2)) * max(
            0.0, min(bottom, cy + h / 2) - max(top, cy - h / 2)
        )
        scores.append(overlap / ((right - left) * (bottom - top) + w * h - overlap))
    assert np.mean(scores) > 0.78
