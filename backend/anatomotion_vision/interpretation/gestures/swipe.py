"""G5 swipe right -> Back.

Fires when an open hand travels right by more than `min_travel` of the frame
width within `window_s`, and is still moving faster than `min_velocity`.
Frames are mirrored, so +x in the image is the user's right.

**A swipe is the hardest gesture to see.** It is the one movement fast enough
to blur the hand, and a blurred hand is where MediaPipe drops a frame or
reports fingers curled that are not. The first version cleared the whole
trajectory the moment one frame failed either test, so the fastest swipes - the
ones a person actually makes - were the ones most likely to be thrown away
halfway through. `miss_frames` now tolerates a short gap: the position is simply
not sampled for those frames, and the ones either side still measure the travel
between them.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Any

from ..features import HandFeatures
from .base import GestureEvent, Output


@dataclass(frozen=True)
class SwipeConfig:
    window_s: float = 0.4
    min_travel: float = 0.25  # fraction of frame width
    min_velocity: float = 0.8  # frame widths per second, over the last `velocity_s`
    velocity_s: float = 0.1
    min_extended: int = 3  # fingers extended to count as an open hand (motion blur tolerant)
    miss_frames: int = 4  # blurred frames tolerated before the trajectory is dropped
    refractory_s: float = 0.6

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> SwipeConfig:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


class SwipeMachine:
    def __init__(self, cfg: SwipeConfig) -> None:
        self.cfg = cfg
        self._track: deque[tuple[float, float]] = deque()
        self._quiet_until = 0.0
        self._misses = 0

    @property
    def active(self) -> bool:
        return False  # instantaneous; never blocks other gestures

    def reset(self) -> None:
        self._track.clear()
        self._misses = 0

    def update(self, f: HandFeatures | None, t: float, allow_start: bool = True) -> Output:
        out = Output()
        c = self.cfg
        if f is None or not allow_start or sum(f.extended) < c.min_extended:
            # A gap, not necessarily the end: a hand moving fast enough to be a
            # swipe is a hand that blurs.
            self._misses += 1
            if self._misses > c.miss_frames:
                self.reset()
            else:
                # Drop stale samples anyway, or a gap would let the window grow.
                while self._track and t - self._track[0][0] > c.window_s:
                    self._track.popleft()
            return out
        self._misses = 0
        self._track.append((t, f.wrist[0]))
        while self._track and t - self._track[0][0] > c.window_s:
            self._track.popleft()
        if t < self._quiet_until or len(self._track) < 3:
            return out

        x_now = self._track[-1][1]
        travel = x_now - min(x for _, x in self._track)
        recent = [(ts, x) for ts, x in self._track if t - ts <= c.velocity_s]
        dt = recent[-1][0] - recent[0][0] if len(recent) >= 2 else 0.0
        velocity = (recent[-1][1] - recent[0][1]) / dt if dt > 0 else 0.0
        if travel > c.min_travel and velocity > c.min_velocity:
            out.events.append(GestureEvent("swipe_right", "start", t))
            out.events.append(GestureEvent("swipe_right", "end", t))
            self._quiet_until = t + c.refractory_s
            self._track.clear()
        return out
