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
        f = (
            compute_features(ndh.landmarks, ndh.handedness, ndh.score, self.aspect, self.thresholds)
            if ndh is not None
            else None
        )
        out = self.engine.update(f, t)
        if ndh is None:
            hand_state: TrackState = "lost"
        else:
            hand_state = "ok" if ndh.score >= self.low_conf else "low"
        return Step(
            ndh=HandState(
                present=ndh is not None,
                pose=classify_pose(f, self.engine.pinch.cfg.pinch_on),  # type: ignore[arg-type]
                conf=round(ndh.score, 3) if ndh else 0.0,
            ),
            hand=hand_state,
            pointer=pointer,
            pen=pen_state,
            pen_tip=tip,
            events=out.events,
            continuous=out.continuous,
            dh_obs=dh,
            ndh_obs=ndh,
            ndh_features=f,
            box=self.pointer.box,
        )
