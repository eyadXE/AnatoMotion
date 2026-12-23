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

Where it *starts* is harder, because nobody pauses before drawing: the pen is
moved to the starting point and the shape follows straight on. Taking the whole
recent path as the shape glued that approach onto every circle, and in a
simulation not one circle in forty was recognised. So the start is searched for:
every point in the last few seconds is tried as a start, and the one whose path
matches a template best wins.

The tracked pen also drops out for a frame now and then. A gap shorter than
`gap_s` is ridden through; only a longer one abandons the stroke. Treating every
dropped frame as the end let through 6 circles in 40 with 3 % of frames lost.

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
    #: False for a near miss: it looked like this stroke, but not enough to act
    #: on. Reported so the person can be told what to change.
    accepted: bool = True


def _straight(points: list[Point]) -> bool:
    """Is the path essentially a line, in any direction.

    True when going straight from its first point to its last is nearly as long
    as the path itself.
    """
    length = path_length(points)
    return length > 0 and math.dist(points[0], points[-1]) > 0.85 * length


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
        #: A loss of tracking shorter than this does not end the stroke.
        self.gap_s: float = cfg.get("gap_s", 0.3)
        #: Scores from here up to `min_score` are reported as near misses.
        self.near_miss: float = cfg.get("near_miss", 0.65)
        #: How far apart the candidate starting points are tried.
        self.start_step_s: float = cfg.get("start_step_s", 0.1)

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
            # A dropped frame is ridden through; losing the pen for longer is
            # an abandonment, not a pause.
            if self._times and now - self._times[-1] > self.gap_s:
                self.clear()
            return None
        if self._times and now - self._times[-1] > self.gap_s:
            self.clear()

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
        if event is not None and event.accepted:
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
        """The best stroke ending where the hand stopped, from any starting point."""
        end = settle_start + 1
        drawn_until = self._times[settle_start]
        best = None
        last_start = -math.inf
        for i in range(end):
            # Starting points a little apart in time, each long enough to be a stroke.
            if self._times[i] - last_start < self.start_step_s:
                continue
            last_start = self._times[i]
            if drawn_until - self._times[i] < self.min_duration_s or end - i < 4:
                break
            candidate = self._points[i:end]
            if path_length(candidate) < self.min_travel:
                break  # later starts only get shorter
            result = self.recognizer.recognize(candidate)
            if result is None or result.name not in self._enabled:
                continue
            # A longer stroke wins a near tie: it is the whole of what was drawn.
            if best is None or result.score > best.score + 0.02:
                best = result
        if best is None or best.score < self.near_miss:
            return None
        if best.score < self.min_score and _straight(self._points[:end]) and not _straight(
            next(tp.points for tp in self.recognizer.templates if tp.name == best.name)
        ):
            # Moving the pen across the screen is a straight line, and no pen
            # stroke is one. It is not worth a hint every time somebody points.
            return None
        return ActionEvent(best.name, self.source, round(best.score, 3), now, best.score >= self.min_score)
