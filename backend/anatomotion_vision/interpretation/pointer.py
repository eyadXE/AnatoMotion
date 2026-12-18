"""Pointer (P1 pen / F1 finger): candidate choice, interaction box, smoothing, fallback.

SPEC §4 P1/F1, §7.3:
- The pen is the color candidate that continues the current track, or, when
  not tracking, the largest one near a hand (so a green mug on the desk can't
  hijack the pointer).
- Brief misses (`coast_s`) keep the last position, so the cursor doesn't flicker.
- No pen for `finger_fallback_s` -> the DH index fingertip (landmark 8) takes
  over (`src: "finger"`). The pen takes back over after `reacquire_frames`
  consecutive detections. "Hand only" mode always uses the finger.
- The interaction box (default central 60 % x 60 %, calibration overrides it)
  maps linearly to the viewport and is clamped, so edges and corners act as
  infinite targets. The One-Euro filter runs in screen space.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from ..perception.filters import OneEuro2D, OneEuroParams
from ..perception.hands import HandObservation
from ..perception.pen.base import PenCandidate
from .frame_source import Pointer, TrackState

Mode = Literal["pen_hand", "hand_only"]
Smoothing = Literal["low", "medium", "high"]
INDEX_TIP = 8

DEFAULT_SMOOTHING: dict[str, OneEuroParams] = {
    "low": OneEuroParams(min_cutoff=3.0, beta=20.0),
    "medium": OneEuroParams(min_cutoff=1.5, beta=10.0),
    "high": OneEuroParams(min_cutoff=0.7, beta=5.0),
}


@dataclass(frozen=True)
class PointerConfig:
    box: tuple[float, float, float, float] = (0.2, 0.2, 0.8, 0.8)  # x0, y0, x1, y1 in camera frame
    track_gate: float = 0.12  # max tip jump per frame to stay on the same track (frame fraction)
    track_memory_s: float = 0.3  # how long a lost track is remembered for re-pickup
    hand_gate: float = 2.5  # max tip distance from the nearest hand landmark, in hand scales
    min_conf: float = 0.2  # candidates below this are ignored
    low_conf: float = 0.5  # below this the PEN chip shows "low"
    coast_s: float = 0.1
    finger_fallback_s: float = 3.0
    reacquire_frames: int = 3
    #: A new pen track must start near a hand. See `PenSelector`.
    require_hand: bool = True

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> PointerConfig:
        vals = {k: v for k, v in cfg.items() if k in cls.__dataclass_fields__}
        if "box" in vals:
            vals["box"] = tuple(vals["box"])
        return cls(**vals)


def smoothing_presets(cfg: dict[str, Any]) -> dict[str, OneEuroParams]:
    presets = dict(DEFAULT_SMOOTHING)
    for level, params in cfg.items():
        presets[level] = OneEuroParams.from_config(params)
    return presets


class PenSelector:
    """Picks which color candidate is the pen tip.

    **A pen is held in a hand.** A new track therefore has to start near one.
    Without that rule, any green thing in the room became the cursor the moment
    no hand was in view - pointed at an ordinary desk the colour detector found
    a "pen" on about a quarter of frames, and the cursor jumped between them.
    An established track may coast through `track_memory_s` without a hand,
    which covers the frames where the hand tracker drops out but the pen is
    still plainly there.
    """

    def __init__(self, cfg: PointerConfig, aspect: float) -> None:
        self.cfg = cfg
        self.aspect = aspect
        self._last: tuple[float, float] | None = None
        self._last_t = -1e9

    def select(
        self, cands: list[PenCandidate], hands: list[HandObservation], t: float
    ) -> PenCandidate | None:
        c = self.cfg
        cands = [p for p in cands if p.conf >= c.min_conf]
        pick: PenCandidate | None = None
        if cands and self._last is not None and t - self._last_t <= c.track_memory_s:
            nearest = min(cands, key=lambda p: self._dist(p.tip, self._last))  # type: ignore[arg-type]
            if self._dist(nearest.tip, self._last) <= c.track_gate:
                pick = nearest
        if pick is None and cands:
            if hands:
                near = [p for p in cands if self._hand_dist(p.tip, hands) <= c.hand_gate]
                pick = max(near, key=lambda p: p.area, default=None)
            elif not c.require_hand:
                pick = max(cands, key=lambda p: p.area)
        if pick is not None:
            self._last, self._last_t = pick.tip, t
        return pick

    def _dist(self, a: tuple[float, float], b: tuple[float, float]) -> float:
        return float(np.hypot((a[0] - b[0]) * self.aspect, a[1] - b[1])) / self.aspect

    def _hand_dist(self, tip: tuple[float, float], hands: list[HandObservation]) -> float:
        """Distance to the nearest landmark of any hand, in that hand's scales."""
        best = float("inf")
        p = np.array([tip[0] * self.aspect, tip[1]])
        for h in hands:
            pts = h.landmarks[:, :2] * np.array([self.aspect, 1.0])
            scale = float(np.linalg.norm(pts[9] - pts[0])) or 1e-6
            best = min(best, float(np.min(np.linalg.norm(pts - p, axis=1))) / scale)
        return best


class PointerMapper:
    def __init__(self, cfg: PointerConfig, presets: dict[str, OneEuroParams]) -> None:
        self.cfg = cfg
        self.presets = presets
        self.box = cfg.box
        self.mode: Mode = "pen_hand"
        self.filter = OneEuro2D(presets["medium"])
        self.src: Literal["pen", "finger"] | None = None
        self._t_start: float | None = None
        self._last_pen_t = -1e9
        self._last_pen_tip: tuple[float, float] | None = None
        self._last_pen_conf = 0.0
        self._streak = 0
        self.last_raw: tuple[float, float] | None = None  # camera coords of the current source, for calibration

    def set_smoothing(self, level: str) -> None:
        if level in self.presets:
            self.filter.params = self.presets[level]

    def set_box(self, x0: float, y0: float, x1: float, y1: float) -> None:
        if x1 - x0 > 0.05 and y1 - y0 > 0.05:
            self.box = (x0, y0, x1, y1)

    def update(
        self, t: float, pen: PenCandidate | None, dh: HandObservation | None
    ) -> tuple[Pointer | None, TrackState]:
        c = self.cfg
        if self._t_start is None:
            self._t_start = t
            self._last_pen_t = t  # "no pen for 3 s" counts from startup, not from -inf

        if self.mode == "hand_only":
            return self._emit(t, "finger", dh), "lost"

        if pen is not None:
            self._streak += 1
            self._last_pen_t = t
            self._last_pen_tip = pen.tip
            self._last_pen_conf = pen.conf
        else:
            self._streak = 0

        pen_state: TrackState
        if pen is not None and (self.src != "finger" or self._streak >= c.reacquire_frames):
            pen_state = "ok" if pen.conf >= c.low_conf else "low"
            return self._emit(t, "pen", pen.tip, pen.conf), pen_state
        if pen is not None:  # seen again, but not yet stable enough to take over from the finger
            return self._emit(t, "finger", dh), "low"

        since = t - self._last_pen_t
        if since <= c.coast_s and self._last_pen_tip is not None and self.src == "pen":
            return self._emit(t, "pen", self._last_pen_tip, self._last_pen_conf), "low"
        if since >= c.finger_fallback_s:
            return self._emit(t, "finger", dh), "lost"
        return self._emit(t, None, None), "lost"

    def _emit(
        self,
        t: float,
        src: Literal["pen", "finger"] | None,
        what: HandObservation | tuple[float, float] | None,
        conf: float = 1.0,
    ) -> Pointer | None:
        if src == "finger":
            if not isinstance(what, HandObservation):
                src, what = None, None
            else:
                conf = what.score
                what = (float(what.landmarks[INDEX_TIP, 0]), float(what.landmarks[INDEX_TIP, 1]))
        if src != self.src:
            self.filter.reset()  # never smooth across a jump between pen and finger
            self.src = src
        if src is None or what is None:
            self.last_raw = None
            return None
        self.last_raw = what  # type: ignore[assignment]
        sx, sy = self.to_screen(*what)  # type: ignore[misc]
        fx, fy = self.filter(sx, sy, t)
        return Pointer(x=round(fx, 4), y=round(fy, 4), src=src, conf=round(conf, 3))

    def to_screen(self, x: float, y: float) -> tuple[float, float]:
        x0, y0, x1, y1 = self.box
        return (
            min(1.0, max(0.0, (x - x0) / (x1 - x0))),
            min(1.0, max(0.0, (y - y0) / (y1 - y0))),
        )
