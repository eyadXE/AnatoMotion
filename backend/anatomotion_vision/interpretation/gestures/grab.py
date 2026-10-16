"""G3 grab (fist) + move -> rotate.

A fist must be steady for `form_s` before rotation starts, so a passing fist
doesn't trigger it. Rotation stops as soon as the hand opens (after
`release_frames` non-fist frames, which absorbs single-frame flicker).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from ..features import HandFeatures
from .base import Continuous, GestureEvent, Output


@dataclass(frozen=True)
class GrabConfig:
    form_s: float = 0.15
    release_frames: int = 2
    rotate_gain: float = 1.0  # rotateDelta per frame-width of wrist travel
    deadband: float = 0.0015

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> GrabConfig:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


class GrabMachine:
    def __init__(self, cfg: GrabConfig) -> None:
        self.cfg = cfg
        self.state: Literal["idle", "forming", "active"] = "idle"
        self._t0 = 0.0
        self._last = (0.0, 0.0)
        self._misses = 0

    @property
    def active(self) -> bool:
        return self.state == "active"

    def reset(self) -> None:
        self.state = "idle"

    def update(self, f: HandFeatures | None, t: float, allow_start: bool = True) -> Output:
        out = Output()
        c = self.cfg
        if f is None:
            if self.state == "active":
                out.events.append(GestureEvent("grab", "end", t))
            self.state = "idle"
            return out

        if self.state == "idle":
            if allow_start and f.fist:
                self.state = "forming"
                self._t0 = t
            return out

        if self.state == "forming":
            if not f.fist or not allow_start:
                self.state = "idle"
            elif t - self._t0 >= c.form_s:
                self.state = "active"
                self._last = f.wrist
                self._misses = 0
                out.events.append(GestureEvent("grab", "start", t))
            return out

        # active
        if not f.fist:
            self._misses += 1
            if self._misses >= c.release_frames:
                out.events.append(GestureEvent("grab", "end", t))
                self.state = "idle"
            return out
        self._misses = 0
        dx = f.wrist[0] - self._last[0]
        dy = f.wrist[1] - self._last[1]
        self._last = f.wrist
        out.continuous = Continuous(
            rotate_dx=dx * c.rotate_gain if abs(dx) > c.deadband else 0.0,
            rotate_dy=dy * c.rotate_gain if abs(dy) > c.deadband else 0.0,
        )
        return out
