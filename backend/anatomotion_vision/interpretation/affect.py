"""Facial expression monitoring (Phase IV item 7).

MediaPipe's face landmarker reports **52 facial muscle measurements** per frame
- how far each brow is raised, how closed each eye is, how open the jaw is, how
much the mouth is smiling. We read those numbers directly: no training, no
dataset, no emotion classifier.

Six states, each tied to something the interface can usefully do or say:

================  ====================================================  ==========================================
State             Read from                                             What the app does
================  ====================================================  ==========================================
``confused``      brows pulled down **and** eyes squinting               offers help, or a hint in a quiz
``frustrated``    brows down **and** the mouth pressed/jaw clenched      lengthens the dwell, offers the tutorial
``tired``         yawning, or eyes closed a large fraction of the time   suggests a break
``sad``           the mouth pulled down **and** inner brows raised       says it has noticed, nothing more
``happy``         both corners of the mouth pulled up                    says it has noticed, nothing more
``engaged``       anything else                                          nothing visible; recorded only
================  ====================================================  ==========================================

``happy`` and ``sad`` change nothing about the interface on purpose. They are
reported to the student while they study, because being told what the camera
thinks it sees is the only honest way to run a camera that watches a face - but
an interface that rearranges itself because somebody smiled would be worse than
one that does not watch at all.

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

from collections import deque
from dataclasses import dataclass
from typing import Any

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
        self.brow_down: float = cfg.get("brow_down", 0.35)
        self.squint: float = cfg.get("squint", 0.30)
        self.press: float = cfg.get("mouth_press", 0.35)
        self.smile: float = cfg.get("smile", 0.40)
        self.frown: float = cfg.get("mouth_frown", 0.30)
        self.brow_inner: float = cfg.get("brow_inner_up", 0.30)
        self.yawn: float = cfg.get("jaw_open", 0.55)
        self.eye_closed: float = cfg.get("eye_closed", 0.60)
        self.perclos_window_s: float = cfg.get("perclos_window_s", 20.0)
        self.perclos_tired: float = cfg.get("perclos_tired", 0.25)
        self.yawn_hold_s: float = cfg.get("yawn_hold_s", 1.2)

        hold = cfg.get("hold_s", 3.0)
        self._state = Debounced(
            "engaged",
            {
                # Looking stuck for a moment is not being stuck: these need to
                # persist before the interface reacts to them at all.
                "confused": cfg.get("confused_hold_s", 5.0),
                "frustrated": cfg.get("frustrated_hold_s", 5.0),
                "tired": cfg.get("tired_hold_s", 4.0),
                # Nothing hangs on these two, so they can be reported quickly.
                "happy": cfg.get("happy_hold_s", 1.0),
                "sad": cfg.get("sad_hold_s", 2.0),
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
        self._state = Debounced("engaged", self._state.holds, self._state.default_hold)
        self._snapshot = AffectState()

    # ---- reading -----------------------------------------------------------

    def perclos(self) -> float:
        """Fraction of the window with the eyes mostly closed."""
        if len(self._eye_history) < 2:
            return 0.0
        closed = sum(1 for _, v in self._eye_history if v >= self.eye_closed)
        return closed / len(self._eye_history)

    def _raw_state(self, shapes: dict[str, float], now: float) -> str:
        brow = _mean(shapes, BROW_DOWN)
        squint = _mean(shapes, SQUINT)
        press = _mean(shapes, PRESS)
        jaw = float(shapes.get(JAW_OPEN, 0.0))

        # A yawn has to be held: saying a word opens the jaw too.
        if jaw >= self.yawn:
            self._yawn_since = self._yawn_since if self._yawn_since is not None else now
        else:
            self._yawn_since = None
        yawning = self._yawn_since is not None and now - self._yawn_since >= self.yawn_hold_s

        if yawning or self.perclos() >= self.perclos_tired:
            return "tired"
        if brow >= self.brow_down and press >= self.press:
            return "frustrated"
        if brow >= self.brow_down and squint >= self.squint:
            return "confused"
        # A frown alone is a mouth shape; with the inner brows raised it is the
        # expression people read as sad, so both have to be there.
        if _mean(shapes, FROWN) >= self.frown and float(shapes.get(BROW_INNER, 0.0)) >= self.brow_inner:
            return "sad"
        if _mean(shapes, SMILE) >= self.smile:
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

        raw = self._raw_state(shapes, now)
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
