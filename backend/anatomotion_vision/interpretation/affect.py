"""Facial expression monitoring (Phase IV item 7).

MediaPipe's face landmarker reports **52 facial muscle measurements** per frame
- how far each brow is raised, how closed each eye is, how open the jaw is, how
much the mouth is smiling. We read those numbers directly: no training, no
dataset, no emotion classifier.

Six states, each tied to something the interface can usefully do or say:

================  ====================================================  ==========================================
State             Read from                                             What the app does
================  ====================================================  ==========================================
``confused``      brows pulled down, with a squint or strongly           offers help, or a hint in a quiz
``frustrated``    brows down **and** the mouth pressed/jaw clenched      lengthens the dwell, offers the tutorial
``tired``         yawning, or eyes closed a large fraction of the time   suggests a break
``sad``           the mouth pulled down **and** inner brows raised       says it has noticed; never counts as focus
``happy``         both corners of the mouth pulled up                    says it has noticed, nothing more
``engaged``       anything else                                          nothing visible; recorded only
================  ====================================================  ==========================================

``happy`` and ``sad`` change nothing about the interface on purpose. They are
reported to the student while they study, because being told what the camera
thinks it sees is the only honest way to run a camera that watches a face - but
an interface that rearranges itself because somebody smiled would be worse than
one that does not watch at all.

Three things make the quieter expressions reachable
---------------------------------------------------
Only ``happy`` and ``engaged`` ever appeared in use, for three reasons, each
answered here:

1. **The scales are not alike.** A grin drives ``mouthSmile`` close to 1.0, but
   an obvious frown moves ``mouthFrown`` or ``mouthPress`` by only a few tenths.
   One threshold for all of them means the quiet ones never fire, so each has
   its own.
2. **Faces rest differently.** Low brows read as "brows down" all day long, and
   high ones never do. Each measurement is taken *relative to this person's own
   resting face*: the low end of the last minute, capped so that an expression
   held for a long time cannot become the new normal.
3. **One stray frame restarted the clock.** A state has to hold for a couple of
   seconds, and a single noisy frame reset it. The measurements are smoothed
   over about half a second first.

**These are expression states, not emotions.** Reading emotion from faces is
scientifically contested (Barrett et al., 2019: the same expression means
different things in different people and settings). Calling them what they are -
measurements of facial movement - is both honest and defensible, and it is what
the report says.

"Tired" uses **PERCLOS**, the fraction of a time window with the eyes mostly
closed, which is the standard drowsiness measure in driver-monitoring research -
far more reliable than counting blinks.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..services.context import Debounced

#: The blendshape names we read, out of MediaPipe's 52.
BROW_DOWN = ("browDownLeft", "browDownRight")
SQUINT = ("eyeSquintLeft", "eyeSquintRight")
BLINK = ("eyeBlinkLeft", "eyeBlinkRight")
SMILE = ("mouthSmileLeft", "mouthSmileRight")
PRESS = ("mouthPressLeft", "mouthPressRight")
FROWN = ("mouthFrownLeft", "mouthFrownRight")
BROW_INNER = "browInnerUp"
JAW_OPEN = "jawOpen"

STATES = ("engaged", "happy", "sad", "confused", "frustrated", "tired")


def _mean(shapes: dict[str, float], names: tuple[str, ...]) -> float:
    values = [float(shapes.get(n, 0.0)) for n in names]
    return sum(values) / len(values) if values else 0.0


#: The measurements that decide a state, each smoothed and taken from rest.
CHANNELS: dict[str, tuple[str, ...]] = {
    "brow": BROW_DOWN,
    "squint": SQUINT,
    "press": PRESS,
    "smile": SMILE,
    "frown": FROWN,
    "inner": (BROW_INNER,),
}


class RestingFace:
    """What each measurement reads when this person's face is doing nothing."""

    def __init__(self, window_s: float, percentile: float, cap: float, min_s: float) -> None:
        self.window_s = window_s
        self.percentile = percentile
        #: The most that may ever be subtracted: a long frown stays a frown.
        self.cap = cap
        #: Until this much has been seen there is no telling rest from expression.
        self.min_s = min_s
        self._history: deque[tuple[float, tuple[float, ...]]] = deque()

    def reset(self) -> None:
        self._history.clear()

    def observe(self, values: dict[str, float], now: float) -> dict[str, float]:
        """Add one frame and return `values` measured from the resting face."""
        self._history.append((now, tuple(values[k] for k in CHANNELS)))
        while self._history[0][0] < now - self.window_s:
            self._history.popleft()
        if now - self._history[0][0] < self.min_s:
            return values
        rest = np.percentile(np.array([v for _, v in self._history]), self.percentile, axis=0)
        return {k: max(0.0, values[k] - min(self.cap, float(r))) for k, r in zip(CHANNELS, rest)}


@dataclass(frozen=True)
class AffectState:
    state: str = "engaged"
    confidence: float = 0.0
    #: Fraction of the recent window spent with the eyes mostly closed.
    perclos: float = 0.0


class AffectReader:
    """Turns a stream of blendshapes into one debounced expression state."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = dict(config or {})
        self.brow_down: float = cfg.get("brow_down", 0.22)
        #: Brows this far down are confusion even without a squint.
        self.brow_down_strong: float = cfg.get("brow_down_strong", 0.40)
        self.squint: float = cfg.get("squint", 0.25)
        self.press: float = cfg.get("mouth_press", 0.20)
        self.smile: float = cfg.get("smile", 0.35)
        self.frown: float = cfg.get("mouth_frown", 0.12)
        self.brow_inner: float = cfg.get("brow_inner_up", 0.18)
        self.smoothing_s: float = cfg.get("smoothing_s", 0.5)
        self.yawn: float = cfg.get("jaw_open", 0.55)
        self.eye_closed: float = cfg.get("eye_closed", 0.60)
        self.perclos_window_s: float = cfg.get("perclos_window_s", 20.0)
        self.perclos_tired: float = cfg.get("perclos_tired", 0.25)
        self.yawn_hold_s: float = cfg.get("yawn_hold_s", 1.2)

        rest = dict(cfg.get("resting", {}))
        self._rest = RestingFace(
            window_s=rest.get("window_s", 60.0),
            percentile=rest.get("percentile", 20.0),
            cap=rest.get("cap", 0.15),
            min_s=rest.get("min_s", 3.0),
        )
        self._smoothed: dict[str, float] | None = None
        self._smoothed_at = 0.0

        hold = cfg.get("hold_s", 3.0)
        self._state = Debounced(
            "engaged",
            {
                # Looking stuck for a moment is not being stuck: these need to
                # persist before the interface reacts to them at all.
                "confused": cfg.get("confused_hold_s", 2.5),
                "frustrated": cfg.get("frustrated_hold_s", 2.5),
                "tired": cfg.get("tired_hold_s", 4.0),
                # Nothing hangs on these two, so they can be reported quickly.
                "happy": cfg.get("happy_hold_s", 1.0),
                "sad": cfg.get("sad_hold_s", 1.5),
                "engaged": cfg.get("engaged_hold_s", 2.0),
            },
            hold,
        )
        self._eye_history: deque[tuple[float, float]] = deque()
        self._yawn_since: float | None = None
        self._snapshot = AffectState()

    def reset(self) -> None:
        self._eye_history.clear()
        self._yawn_since = None
        self._rest.reset()
        self._smoothed = None
        self._state = Debounced("engaged", self._state.holds, self._state.default_hold)
        self._snapshot = AffectState()

    # ---- reading -----------------------------------------------------------

    def perclos(self) -> float:
        """Fraction of the window with the eyes mostly closed."""
        if len(self._eye_history) < 2:
            return 0.0
        closed = sum(1 for _, v in self._eye_history if v >= self.eye_closed)
        return closed / len(self._eye_history)

    def _measure(self, shapes: dict[str, float], now: float) -> dict[str, float]:
        """Each channel, smoothed, and measured from this person's resting face."""
        raw = {k: _mean(shapes, names) for k, names in CHANNELS.items()}
        if self._smoothed is None:
            self._smoothed = raw
        else:
            dt = max(0.0, now - self._smoothed_at)
            k = 1.0 - math.exp(-dt / self.smoothing_s) if self.smoothing_s > 0 else 1.0
            self._smoothed = {c: v + (raw[c] - v) * k for c, v in self._smoothed.items()}
        self._smoothed_at = now
        return self._rest.observe(self._smoothed, now)

    def _raw_state(self, shapes: dict[str, float], m: dict[str, float], now: float) -> str:
        jaw = float(shapes.get(JAW_OPEN, 0.0))

        # A yawn has to be held: saying a word opens the jaw too.
        if jaw >= self.yawn:
            self._yawn_since = self._yawn_since if self._yawn_since is not None else now
        else:
            self._yawn_since = None
        yawning = self._yawn_since is not None and now - self._yawn_since >= self.yawn_hold_s

        if yawning or self.perclos() >= self.perclos_tired:
            return "tired"
        if m["brow"] >= self.brow_down and m["press"] >= self.press:
            return "frustrated"
        if m["brow"] >= self.brow_down_strong or (m["brow"] >= self.brow_down and m["squint"] >= self.squint):
            return "confused"
        # A frown alone is a mouth shape; with the inner brows raised it is the
        # expression people read as sad, so both have to be there.
        if m["frown"] >= self.frown and m["inner"] >= self.brow_inner:
            return "sad"
        if m["smile"] >= self.smile:
            return "happy"
        return "engaged"

    def observe(self, shapes: dict[str, float] | None, now: float) -> bool:
        """Feed one frame of blendshapes. Returns True if the state changed."""
        if not shapes:
            # No face in view: let it decay towards "engaged" rather than
            # freezing on whatever it last saw.
            changed = self._state.observe("engaged", now)
            if changed:
                self._snapshot = AffectState("engaged", 0.0, self.perclos())
            return changed

        eye = _mean(shapes, BLINK)
        self._eye_history.append((now, eye))
        cutoff = now - self.perclos_window_s
        while self._eye_history and self._eye_history[0][0] < cutoff:
            self._eye_history.popleft()

        raw = self._raw_state(shapes, self._measure(shapes, now), now)
        changed = self._state.observe(raw, now)
        # The state is debounced, but the number behind it is read every frame:
        # a badge whose confidence only moves when the state changes looks
        # frozen, and the student cannot tell it is still watching.
        strength = {
            "confused": max(_mean(shapes, BROW_DOWN), _mean(shapes, SQUINT)),
            "frustrated": max(_mean(shapes, BROW_DOWN), _mean(shapes, PRESS)),
            "tired": max(self.perclos(), float(shapes.get(JAW_OPEN, 0.0))),
            "happy": _mean(shapes, SMILE),
            "sad": max(_mean(shapes, FROWN), float(shapes.get(BROW_INNER, 0.0))),
            "engaged": 1.0 - max(_mean(shapes, BROW_DOWN), _mean(shapes, FROWN), self.perclos()),
        }.get(self._state.value, 0.0)
        self._snapshot = AffectState(
            self._state.value, round(min(1.0, max(0.0, strength)), 3), round(self.perclos(), 3)
        )
        return changed

    def snapshot(self) -> AffectState:
        return self._snapshot
