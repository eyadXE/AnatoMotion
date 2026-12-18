"""L2 core: hand + pen observations -> pointer, semantic state, gesture events.

Pure and synchronous (no camera, no threads), so the live pipeline and the
replay tool/tests run exactly the same code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..perception.hands import Handedness, HandObservation
from ..perception.pen.base import PenCandidate
from .features import FeatureThresholds, HandFeatures, compute_features
from .frame_source import HandState, Pointer, TrackState
from .gestures.base import Continuous, GestureEvent
from .gestures.engine import GestureEngine, classify_pose
from .handedness import HandAssigner
from .pointer import PenSelector, PointerConfig, PointerMapper, smoothing_presets


@dataclass
class Step:
    """What one camera frame produced."""

    ndh: HandState
    hand: TrackState
    pointer: Pointer | None = None
    pen: TrackState = "lost"
    pen_tip: PenCandidate | None = None
    events: list[GestureEvent] = field(default_factory=list)
    continuous: Continuous = field(default_factory=Continuous)
    dh_obs: HandObservation | None = None
    ndh_obs: HandObservation | None = None
    ndh_features: HandFeatures | None = None
    box: tuple[float, float, float, float] = (0.2, 0.2, 0.8, 0.8)
    one_hand: bool = False  # the gesture hand is also the pointer hand (see Interpreter.step)


class Interpreter:
    def __init__(self, config: dict[str, Any], aspect: float = 16 / 9) -> None:
        gcfg = config.get("gestures", {})
        self.aspect = aspect
        self.thresholds = FeatureThresholds.from_config(gcfg.get("features", {}))
        self.low_conf: float = config.get("hands", {}).get("low_conf", 0.7)
        self.assigner = HandAssigner(
            dominant=config.get("hands", {}).get("dominant", "right"),
            window=config.get("hands", {}).get("handedness_window", 10),
        )
        self.engine = GestureEngine(gcfg)
        pcfg = PointerConfig.from_config(config.get("pointer", {}))
        self.pen_selector = PenSelector(pcfg, aspect)
        self.pointer = PointerMapper(pcfg, smoothing_presets(config.get("smoothing", {})))
        self.pointer.set_smoothing(config.get("pointer", {}).get("smoothing", "medium"))
        # Hysteresis on "is this single hand the pen hand" - see `step`.
        self._pen_owns = 0
        self._pen_free = 0
        self._one_hand = False
        self.pen_claim_frames: int = config.get("hands", {}).get("pen_claim_frames", 6)
        self.pen_release_frames: int = config.get("hands", {}).get("pen_release_frames", 3)

    def set_dominant(self, hand: Handedness) -> None:
        self.assigner.dominant = hand

    def set_bindings(self, bindings: list[str] | None) -> None:
        self.engine.set_bindings(bindings)

    def set_mode(self, mode: str) -> None:
        if mode in ("pen_hand", "hand_only"):
            self.pointer.mode = mode  # type: ignore[assignment]

    def set_smoothing(self, level: str) -> None:
        self.pointer.set_smoothing(level)

    def step(
        self, hands: list[HandObservation], t: float, pen: list[PenCandidate] | None = None
    ) -> Step:
        tip = self.pen_selector.select(pen or [], hands, t) if self.pointer.mode == "pen_hand" else None
        dh, ndh = self.assigner.assign(hands, tip.tip if tip else None)
        pointer, pen_state = self.pointer.update(t, tip, dh)

        # The gesture hand is the hand that is not holding the pen. With both
        # hands up that is the non-dominant one, as SPEC 7.1 describes. With a
        # single hand up and no pen in it there is nothing else it could be, so
        # it gestures as well as points: otherwise someone who picks up no pen
        # and raises one hand gets a cursor and no gestures at all, which is
        # how G4/G5/G7 came to look broken.
        #
        # The test is "is the pen actually driving the cursor", not "was a tip
        # seen this frame" - and it is **debounced in both directions**.
        #
        # Pointed at an ordinary room, the colour pen detector fires on about
        # 4 % of frames. Undebounced, each of those flipped the single hand
        # from "gesture hand" to "pen hand" for a frame: the HAND chip
        # flickered, every gesture machine was handed `None`, and a swipe in
        # progress had its trajectory wiped. That is what "the hand is so
        # flickery and the swipe never works" was.
        #
        # So the pen has to own the pointer for `pen_claim_frames` in a row
        # before the hand stops gesturing, and give it up for
        # `pen_release_frames` before it starts again.
        if self.pointer.src == "pen":
            self._pen_owns += 1
            self._pen_free = 0
        else:
            self._pen_free += 1
            self._pen_owns = 0
        if self._one_hand and self._pen_owns >= self.pen_claim_frames:
            self._one_hand = False
        elif not self._one_hand and self._pen_free >= self.pen_release_frames:
            self._one_hand = True
        one_hand = self._one_hand and ndh is None and dh is not None
        gesture = dh if one_hand else ndh

        f = (
            compute_features(
                gesture.landmarks, gesture.handedness, gesture.score, self.aspect, self.thresholds
            )
            if gesture is not None
            else None
        )
        out = self.engine.update(f, t)
        if gesture is None:
            hand_state: TrackState = "lost"
        else:
            hand_state = "ok" if gesture.score >= self.low_conf else "low"
        return Step(
            ndh=HandState(
                present=gesture is not None,
                pose=classify_pose(f, self.engine.pinch.cfg.pinch_on),  # type: ignore[arg-type]
                conf=round(gesture.score, 3) if gesture else 0.0,
            ),
            hand=hand_state,
            pointer=pointer,
            pen=pen_state,
            pen_tip=tip,
            events=out.events,
            continuous=out.continuous,
            dh_obs=dh,
            ndh_obs=gesture,
            ndh_features=f,
            box=self.pointer.box,
            one_hand=one_hand,
        )
