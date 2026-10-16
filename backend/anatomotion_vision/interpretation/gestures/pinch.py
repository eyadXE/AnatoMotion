"""G1 pinch-tap and G2 pinch-hold + push/pull, in one machine.

They share the pinch pose, so one machine decides by duration and the two
can never both fire (SPEC §4 disambiguation):

    pinch closes            -> pinch_tap start
    opens within tap window,
      hand still            -> pinch_tap end        (instant select)
    held > tap_max_s        -> pinch_tap cancel, pinch_hold start
    while holding           -> zoom (Δ hand scale) and scroll (Δ vertical)
    opens                   -> pinch_hold end
    hand lost               -> cancel whatever is active
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from ..features import HandFeatures
from .base import Continuous, GestureEvent, Output


@dataclass(frozen=True)
class PinchConfig:
    pinch_on: float = 0.25  # thumb-index distance (hand scales) that closes the pinch
    pinch_off: float = 0.40  # distance that opens it again (hysteresis)
    tap_min_s: float = 0.06
    tap_max_s: float = 0.35
    tap_max_move: float = 0.03  # max wrist travel during a tap, fraction of frame width
    zoom_gain: float = 4.0  # zoomDelta per relative change in hand scale
    zoom_deadband: float = 0.004  # ignore relative scale changes smaller than this per frame
    scroll_gain: float = 3.0  # scrollDelta per frame-height of vertical travel
    scroll_deadband: float = 0.002

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> PinchConfig:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


class PinchMachine:
    def __init__(self, cfg: PinchConfig) -> None:
        self.cfg = cfg
        self.state: Literal["idle", "closed", "hold"] = "idle"
        self._t0 = 0.0
        self._start_wrist = (0.0, 0.0)
        self._max_move = 0.0
        self._last_scale = 0.0
        self._last_y = 0.0

    @property
    def active(self) -> bool:
        return self.state != "idle"

    def reset(self) -> None:
        self.state = "idle"

    def update(self, f: HandFeatures | None, t: float, allow_start: bool = True) -> Output:
        out = Output()
        c = self.cfg
        if f is None:
            if self.state == "closed":
                out.events.append(GestureEvent("pinch_tap", "cancel", t))
            elif self.state == "hold":
                out.events.append(GestureEvent("pinch_hold", "cancel", t))
            self.state = "idle"
            return out

        if self.state == "idle":
            if allow_start and f.pinching(c.pinch_on):
                self.state = "closed"
                self._t0 = t
                self._start_wrist = f.wrist
                self._max_move = 0.0
                out.events.append(GestureEvent("pinch_tap", "start", t))
            return out

        # opening the fingers or curling into a fist both end the pinch
        released = f.pinch_dist > c.pinch_off or f.fist_shape
        if self.state == "closed":
            self._max_move = max(
                self._max_move,
                abs(f.wrist[0] - self._start_wrist[0]),
                abs(f.wrist[1] - self._start_wrist[1]),
            )
            held = t - self._t0
            if released:
                is_tap = c.tap_min_s <= held <= c.tap_max_s and self._max_move < c.tap_max_move
                out.events.append(GestureEvent("pinch_tap", "end" if is_tap else "cancel", t))
                self.state = "idle"
            elif held > c.tap_max_s:
                out.events.append(GestureEvent("pinch_tap", "cancel", t))
                out.events.append(GestureEvent("pinch_hold", "start", t))
                self.state = "hold"
                self._last_scale = f.scale
                self._last_y = f.pinch_point[1]
            return out

        # hold
        if released:
            out.events.append(GestureEvent("pinch_hold", "end", t))
            self.state = "idle"
            return out
        out.continuous = self._continuous(f)
        return out

    def _continuous(self, f: HandFeatures) -> Continuous:
        c = self.cfg
        rel = (f.scale - self._last_scale) / (self._last_scale or 1e-6)
        dy = f.pinch_point[1] - self._last_y
        self._last_scale = f.scale
        self._last_y = f.pinch_point[1]
        return Continuous(
            zoom=rel * c.zoom_gain if abs(rel) > c.zoom_deadband else 0.0,
            scroll=-dy * c.scroll_gain if abs(dy) > c.scroll_deadband else 0.0,
        )
