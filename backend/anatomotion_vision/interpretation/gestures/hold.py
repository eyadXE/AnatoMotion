"""Timed pose holds with live progress: G4 open-palm hold and G6 thumbs-up.

    pose appears            -> start (progress 0)
    pose held, still        -> progress (0..1), throttled
    held for hold_s         -> end (fires once)
    pose breaks / moves     -> cancel
After firing, the pose must be released before it can fire again.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from ..features import HandFeatures
from .base import GestureEvent, GestureName, Output


@dataclass(frozen=True)
class HoldConfig:
    hold_s: float = 1.0
    still_tol: float = 0.04  # max wrist drift from the start position, fraction of frame
    progress_hz: float = 15.0  # how often progress events are sent
    release_frames: int = 2  # pose-missing frames tolerated before cancelling

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> HoldConfig:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


class HoldMachine:
    def __init__(
        self, name: GestureName, pose: Callable[[HandFeatures], bool], cfg: HoldConfig
    ) -> None:
        self.name = name
        self.pose = pose
        self.cfg = cfg
        self.state: Literal["idle", "holding", "fired"] = "idle"
        self._t0 = 0.0
        self._origin = (0.0, 0.0)
        self._last_progress_t = 0.0
        self._misses = 0

    @property
    def active(self) -> bool:
        return self.state == "holding"

    def reset(self) -> None:
        self.state = "idle"

    def update(self, f: HandFeatures | None, t: float, allow_start: bool = True) -> Output:
        out = Output()
        c = self.cfg
        in_pose = f is not None and self.pose(f)

        if self.state == "fired":
            if not in_pose:
                self._misses += 1
                if self._misses >= c.release_frames:
                    self.state = "idle"
            else:
                self._misses = 0
            return out

        if self.state == "idle":
            if in_pose and allow_start:
                assert f is not None
                self.state = "holding"
                self._t0 = self._last_progress_t = t
                self._origin = f.wrist
                self._misses = 0
                out.events.append(GestureEvent(self.name, "start", t, 0.0))
            return out

        # holding
        if f is None or not allow_start:
            return self._cancel(out, t)
        if not in_pose:
            self._misses += 1
            if self._misses >= c.release_frames:
                return self._cancel(out, t)
            return out
        self._misses = 0
        drift = max(abs(f.wrist[0] - self._origin[0]), abs(f.wrist[1] - self._origin[1]))
        if drift > c.still_tol:
            return self._cancel(out, t)
        progress = min(1.0, (t - self._t0) / c.hold_s)
        if progress >= 1.0:
            out.events.append(GestureEvent(self.name, "end", t, 1.0))
            self.state = "fired"
            self._misses = 0
        elif t - self._last_progress_t >= 1.0 / c.progress_hz:
            self._last_progress_t = t
            out.events.append(GestureEvent(self.name, "progress", t, round(progress, 3)))
        return out

    def _cancel(self, out: Output, t: float) -> Output:
        out.events.append(GestureEvent(self.name, "cancel", t))
        self.state = "idle"
        return out


def palm_hold_pose(f: HandFeatures) -> bool:
    return f.open_palm and f.palm_facing


def thumbs_up_pose(f: HandFeatures) -> bool:
    return f.thumbs_up
