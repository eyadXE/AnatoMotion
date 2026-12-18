"""G7 hand pump: open, close to a fist, open again.

One deliberate movement that stands for "show me my modules". It exists to be
compared against the object route (Phase IV item 2): the same destination
reached either by this gesture, or by holding an organ card up to the camera.

**Why a pump and not a single pose.** The six existing gestures already use
every simple hand shape - a fist rotates, an open palm opens the menu, a pinch
selects or zooms. A *sequence* is free: no single frame of it means anything on
its own, so it cannot be confused with a pose that is already spoken for. It is
also unambiguous to a person: "open, close, open" is easy to say and easy to do.

The three phases are reported as they happen, so the interface can show the
movement being recognised rather than only its result:

===============  ============================================
``start``        the fist was seen - the movement has begun
``progress``     held, with how far through the window it is
``end``          the hand opened again: the pump is complete
``cancel``       the window ran out, or the hand left the frame
===============  ============================================
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal

from ..features import HandFeatures
from .base import GestureEvent, Output


@dataclass(frozen=True)
class PumpConfig:
    #: The whole open-fist-open movement must finish inside this.
    window_s: float = 1.6
    #: Fingers that must be extended for the hand to count as open.
    open_min: int = 3
    #: Consecutive frames before a shape is believed, which absorbs flicker.
    fist_frames: int = 2
    open_frames: int = 2
    #: Nothing fires again inside this, so one pump cannot read as two.
    refractory_s: float = 1.2
    progress_hz: float = 15.0

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> PumpConfig:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


def _is_open(f: HandFeatures, open_min: int) -> bool:
    return sum(f.extended) >= open_min


class PumpMachine:
    def __init__(self, cfg: PumpConfig) -> None:
        self.cfg = cfg
        self.state: Literal["idle", "open", "fist"] = "idle"
        self._t0 = 0.0
        self._fist_run = 0
        self._open_run = 0
        self._last_fire = -math.inf
        self._next_progress = 0.0

    @property
    def active(self) -> bool:
        return self.state == "fist"

    @property
    def in_progress(self) -> bool:
        """Any part of the movement is under way, including the opening palm.

        The thumbs-up reads this: the fist in the middle of a pump is "all four
        fingers curled", which is most of a thumbs-up, and nobody tucks their
        thumb in to make a quick fist.
        """
        return self.state != "idle"

    def reset(self) -> None:
        self.state = "idle"
        self._fist_run = 0
        self._open_run = 0

    def update(self, f: HandFeatures | None, t: float, allow_start: bool = True) -> Output:
        out = Output()
        c = self.cfg

        if f is None:
            # The hand left the frame part-way through: that is an abandoned
            # movement, not a slow one.
            if self.state == "fist":
                out.events.append(GestureEvent("hand_pump", "cancel", t))
            self.reset()
            return out

        open_now = _is_open(f, c.open_min)
        fist_now = f.fist_shape
        self._fist_run = self._fist_run + 1 if fist_now else 0
        self._open_run = self._open_run + 1 if open_now else 0

        if self.state == "idle":
            if allow_start and self._open_run >= c.open_frames and t - self._last_fire >= c.refractory_s:
                self.state = "open"
                self._t0 = t
            return out

        if t - self._t0 > c.window_s:
            # Too slow to be one movement. Someone resting with a closed hand
            # must not have it read as the start of a pump.
            if self.state == "fist":
                out.events.append(GestureEvent("hand_pump", "cancel", t))
            self.reset()
            return out

        if self.state == "open":
            if self._fist_run >= c.fist_frames:
                self.state = "fist"
                self._next_progress = t
                out.events.append(GestureEvent("hand_pump", "start", t))
            return out

        # state == "fist": waiting for the hand to open again
        if self._open_run >= c.open_frames:
            out.events.append(GestureEvent("hand_pump", "end", t))
            self._last_fire = t
            self.reset()
            return out

        if t >= self._next_progress:
            self._next_progress = t + 1.0 / max(c.progress_hz, 1.0)
            out.events.append(
                GestureEvent("hand_pump", "progress", t, progress=min(1.0, (t - self._t0) / c.window_s))
            )
        return out
