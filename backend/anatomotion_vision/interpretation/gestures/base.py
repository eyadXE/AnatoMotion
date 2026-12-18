"""Shared types for the gesture state machines (SPEC §4).

Two gestures were retired after testing with the real camera:

* **G4 open-palm hold** - the menu. An open palm is also the resting shape of a
  hand that happens to be in frame, so the menu opened on its own. The menu is
  a thumbs-up now: a shape nobody makes by accident.
* **G5 swipe right** - Back. The one gesture fast enough to blur the hand, and
  the least reliable of the six in practice. Back is the button in the top-left
  corner, which was always there and always worked.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

GestureName = Literal[
    "pinch_tap",
    "pinch_hold",
    "grab",
    "thumbs_up",
    "hand_pump",
    # Counting on one hand, to answer a multiple-choice question.
    "fingers_1",
    "fingers_2",
    "fingers_3",
    "fingers_4",
]
Phase = Literal["start", "progress", "end", "cancel"]

ALL_GESTURES: tuple[GestureName, ...] = (
    "pinch_tap",
    "pinch_hold",
    "grab",
    # The menu. Half a second, and a shape nobody holds by accident.
    "thumbs_up",
    # G7, Phase IV item 2: open, fist, open - the gesture route to your modules
    "hand_pump",
    # G8: hold up 1-4 fingers to pick that option. See `fingers.py`.
    "fingers_1",
    "fingers_2",
    "fingers_3",
    "fingers_4",
)


@dataclass(frozen=True)
class GestureEvent:
    name: GestureName
    phase: Phase
    ts: float
    progress: float | None = None


@dataclass
class Continuous:
    """Per-frame continuous outputs, summed into the next `frame` message."""

    zoom: float = 0.0  # + = zoom in (hand toward camera)
    rotate_dx: float = 0.0  # + = hand moved right (yaw)
    rotate_dy: float = 0.0  # + = hand moved down (pitch)
    scroll: float = 0.0  # + = scroll forward/down (hand moved up, like dragging content)

    def add(self, other: Continuous) -> None:
        self.zoom += other.zoom
        self.rotate_dx += other.rotate_dx
        self.rotate_dy += other.rotate_dy
        self.scroll += other.scroll


@dataclass
class Output:
    events: list[GestureEvent] = field(default_factory=list)
    continuous: Continuous = field(default_factory=Continuous)
