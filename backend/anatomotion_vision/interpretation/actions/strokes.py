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
        #: Also search for where it ended. A swipe is rarely followed by a still
        #: hand: it drops, or leaves the camera, and that tail is not the swipe.
        self.search_end: bool = cfg.get("search_end", False)
        #: How fast, on average, the stroke must move: a swipe is quick, and an
        #: open hand drifting about is not swiping. 0 means any speed.
        self.min_speed: float = cfg.get("min_speed", 0.0)
        #: For straight strokes: how steep they may be (rise over run). 0.4 is about 22 degrees.
        self.max_slope: float = cfg.get("max_slope", 0.4)
        #: When every template is a straight line, only straight paths are tried,
        #: which keeps searching both ends cheap.
        self._lines_only = all(_straight(t.points) for t in templates)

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
            # A dropped frame is ridden through. Losing the point for longer ends
            # the stroke: a hand that sweeps out of the camera has finished, so
            # what was drawn is judged before it is forgotten.
            if self._times and now - self._times[-1] > self.gap_s:
                return self._finish(len(self._points) - 1, now)
            return None
        if self._times and now - self._times[-1] > self.gap_s:
            self._finish(len(self._points) - 1, now)

        self._points.append(point)
        self._times.append(now)
        self._trim(now)

        if now - self._last_fire < self.refractory_s:
            return None
        settle_start = self._settle_start(now)
        if settle_start is None:
            return None

        return self._finish(settle_start, now)

    def _finish(self, last: int, now: float) -> ActionEvent | None:
        """Judge the stroke that ended at `last`, then start afresh."""
        event = None
        if last >= 3 and now - self._last_fire >= self.refractory_s:
            event = self._classify(last, now)
        self.clear()
        if event is not None and event.accepted:
            self._last_fire = now
        return event

    # ---- internals ---------------------------------------------------------

    def _level(self, a: Point, b: Point, length: float) -> bool:
        """A straight sweep, close to level: what a swipe looks like, and a reach mostly does not."""
        dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
        return math.hypot(dx, dy) >= 0.85 * length and dy <= dx * self.max_slope

    def _spread(self, indices) -> list[int]:
        """Those of `indices` at least `start_step_s` apart in time."""
        picked: list[int] = []
        for i in indices:
            if not picked or abs(self._times[i] - self._times[picked[-1]]) >= self.start_step_s:
                picked.append(i)
        return picked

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
        # Distance travelled up to each sample, so any stretch's length is one subtraction.
        along = [0.0]
        for a, b in zip(self._points, self._points[1:]):
            along.append(along[-1] + math.dist(a, b))
        ends = self._spread(range(settle_start, 2, -1)) if self.search_end else [settle_start]
        best, best_span = None, (0, settle_start)
        for last in ends:
            end = last + 1
            for i in self._spread(range(end)):
                if self._times[last] - self._times[i] < self.min_duration_s or end - i < 4:
                    break
                length = along[last] - along[i]
                if length < self.min_travel:
                    break  # later starts only get shorter
                if length < self.min_speed * (self._times[last] - self._times[i]):
                    continue
                if self._lines_only and not self._level(self._points[i], self._points[last], length):
                    continue
                result = self.recognizer.recognize(self._points[i:end])
                if result is None or result.name not in self._enabled:
                    continue
                # A longer stroke wins a near tie: it is the whole of what was drawn.
                if best is None or result.score > best.score + 0.02:
                    best, best_span = result, (i, end)
        if best is None or best.score < self.near_miss:
            return None
        if best.score < self.min_score and _straight(self._points[slice(*best_span)]) and not _straight(
            next(tp.points for tp in self.recognizer.templates if tp.name == best.name)
        ):
            # Moving the pen across the screen is a straight line, and no pen
            # stroke is one. It is not worth a hint every time somebody points.
            return None
        return ActionEvent(best.name, self.source, round(best.score, 3), now, best.score >= self.min_score)
