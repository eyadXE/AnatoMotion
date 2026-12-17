"""Turning a moving point into finished strokes.

Air drawing has no pen-down event, so something has to decide where a stroke
starts and stops. Two things do that here:

1. **Scope.** A stroke is only looked for when the current screen has bound one
   (the frontend sends `activeStrokes` with its `context` message, the same way
   it already sends its gesture bindings). On a screen with no stroke bindings
   nothing is buffered at all, so there is nothing to misfire - and the legend
   still cannot lie about what works.

2. **Settling.** Within a scoped screen, a candidate stroke ends when the point
   has travelled far enough, lasted long enough, and then **stopped moving** for
   a short settle time. That matches how people draw in the air: a shape, then a
   pause.

A finished candidate is handed to the $1 recognizer, and an action is emitted
only if the best match clears a confidence threshold *and* that stroke is one of
the ones this screen asked for. Anything else is dropped silently.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Literal

from .dollar import DollarRecognizer, Point, Template, path_length


@dataclass(frozen=True)
class ActionEvent:
    name: str
    source: Literal["pen", "hand"]
    score: float
    ts: float


class StrokeWatcher:
    """Buffers one trajectory and reports strokes drawn with it."""

    def __init__(
        self,
        source: Literal["pen", "hand"],
        templates: list[Template],
        config: dict[str, Any] | None = None,
    ) -> None:
        cfg = dict(config or {})
        self.source = source
        self.recognizer = DollarRecognizer(templates)
        self.min_travel: float = cfg.get("min_travel", 0.25)
        self.min_duration_s: float = cfg.get("min_duration_s", 0.25)
        self.max_duration_s: float = cfg.get("max_duration_s", 3.0)
        self.settle_s: float = cfg.get("settle_s", 0.25)
        self.still_speed: float = cfg.get("still_speed", 0.25)  # units per second
        self.min_score: float = cfg.get("min_score", 0.80)
        self.refractory_s: float = cfg.get("refractory_s", 0.8)

        self._points: list[Point] = []
        self._times: list[float] = []
        self._enabled: set[str] = set()
        self._last_fire = -math.inf

    # ---- scope ---------------------------------------------------------

    def set_enabled(self, names: list[str] | None) -> None:
        """Which strokes the current screen listens for. Empty disables buffering."""
        allowed = {t.name for t in self.recognizer.templates}
        new = {n for n in (names or []) if n in allowed}
        if new != self._enabled:
            self._enabled = new
            self.clear()

    @property
    def active(self) -> bool:
        return bool(self._enabled)

    def clear(self) -> None:
        self._points.clear()
        self._times.clear()

    # ---- feeding --------------------------------------------------------

    def push(self, point: Point | None, now: float | None = None) -> ActionEvent | None:
        """Add one sample (or None when the trajectory is lost).

        Returns an action when a stroke has just been recognised.
        """
        if not self._enabled:
            return None
        now = time.monotonic() if now is None else now
        if point is None:
            # Losing the point mid-stroke is not a pause, it is an abandonment.
            self.clear()
            return None

        self._points.append(point)
        self._times.append(now)
        self._trim(now)

        if now - self._last_fire < self.refractory_s:
            return None
        settle_start = self._settle_start(now)
        if settle_start is None:
            return None

        event = self._classify(settle_start, now)
        self.clear()
        if event is not None:
            self._last_fire = now
        return event

    # ---- internals ---------------------------------------------------------

    def _trim(self, now: float) -> None:
        """Forget samples older than the longest stroke we will consider."""
        cutoff = now - self.max_duration_s
        while self._times and self._times[0] < cutoff:
            self._times.pop(0)
            self._points.pop(0)

    def _settle_start(self, now: float) -> int | None:
        """Index where the closing pause begins, or None if still drawing.

        Returning the index matters: the pause must not be classified as part of
        the shape. Left in, a settle tail piles a third of the resampled points
        on top of each other and a straight sweep stops looking like a line.
        """
        if len(self._points) < 8:
            return None
        if now - self._times[0] < self.min_duration_s:
            return None
        # Walk back to the start of the settle window.
        i = len(self._times) - 1
        while i > 0 and now - self._times[i] < self.settle_s:
            i -= 1
        if i <= 0 or now - self._times[i] < self.settle_s * 0.9:
            return None
        tail = self._points[i:]
        elapsed = now - self._times[i]
        speed = path_length(tail) / elapsed if elapsed > 0 else math.inf
        return i if speed < self.still_speed else None

    def _classify(self, settle_start: int, now: float) -> ActionEvent | None:
        # Everything up to where the hand stopped is the drawing itself.
        drawn = self._points[: settle_start + 1]
        if len(drawn) < 4 or path_length(drawn) < self.min_travel:
            return None
        result = self.recognizer.recognize(drawn)
        if result is None or result.score < self.min_score or result.name not in self._enabled:
            return None
        return ActionEvent(result.name, self.source, round(result.score, 3), now)
