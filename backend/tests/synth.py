"""Synthetic hand landmarks for gesture fixtures.

A simple 2D hand model: joints are placed in "hand space" (wrist at the
origin, +v toward the fingers, 1 unit = wrist -> middle MCP), then mapped
into normalized image coordinates of a mirrored 16:9 frame. A right hand
with its palm facing the camera has the thumb on the image-left side. Left
hands are mirrored.

Synthetic fixtures pin the state-machine logic. Real recordings
(tools/record_session.py) go in tests/fixtures/recorded/ to pin the
thresholds against real MediaPipe output.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

#: `count_1` .. `count_4` are the G8 counting shapes: that many fingers up,
#: thumb folded in - which is how people count on one hand, and what keeps
#: "four" from being the same shape as a hand resting open in the frame.
Pose = Literal["open", "fist", "pinch", "thumbs_up", "count_1", "count_2", "count_3", "count_4"]
ASPECT = 16 / 9
FPS = 30.0

_THUMB = {
    "open": [(-0.25, 0.2), (-0.45, 0.4), (-0.7, 0.6), (-0.9, 0.78)],
    "fist": [(-0.25, 0.2), (-0.45, 0.4), (-0.35, 0.65), (-0.15, 0.7)],
    "thumbs_up": [(-0.25, 0.2), (-0.45, 0.4), (-0.5, 0.8), (-0.52, 1.15)],
    "pinch": [(-0.25, 0.2), (-0.45, 0.4), (-0.6, 0.7), (-0.5, 1.0)],
}
# Counting folds the thumb in, exactly as a fist does.
_THUMB.update({f"count_{n}": _THUMB["fist"] for n in (1, 2, 3, 4)})
_MCPS = [(-0.3, 0.95), (0.0, 1.0), (0.27, 0.93), (0.5, 0.8)]
_SPREAD = [-0.08, 0.0, 0.06, 0.12]


def _finger(i: int, state: Literal["extended", "curled", "pinch"]) -> list[tuple[float, float]]:
    u, v = _MCPS[i]
    if state == "pinch":  # index bends to meet the thumb tip
        return [(u, v), (-0.35, 1.35), (-0.5, 1.2), (-0.52, 1.02)]
    if state == "curled":
        return [(u, v), (u, v + 0.3), (u, v + 0.1), (u, v - 0.15)]
    s = _SPREAD[i]
    return [(u, v), (u + s, v + 0.45), (u + 1.6 * s, v + 0.75), (u + 2 * s, v + 1.0)]


def hand_space(pose: Pose) -> list[tuple[float, float]]:
    pts = [(0.0, 0.0), *_THUMB[pose]]
    for i in range(4):
        if pose == "open":
            state = "extended"
        elif pose == "pinch":
            state = "pinch" if i == 0 else "extended"
        elif pose.startswith("count_"):
            state = "extended" if i < int(pose[-1]) else "curled"
        else:
            state = "curled"
        pts += _finger(i, state)  # type: ignore[arg-type]
    return pts


@dataclass(frozen=True)
class Hand:
    pose: Pose
    wrist: tuple[float, float] = (0.35, 0.7)
    scale: float = 0.18  # wrist -> middle MCP, in image heights
    handedness: Literal["left", "right"] = "left"
    score: float = 0.95

    def landmarks(self) -> list[list[float]]:
        mirror = -1.0 if self.handedness == "left" else 1.0
        wx, wy = self.wrist
        return [
            [round(wx + mirror * u * self.scale / ASPECT, 5), round(wy - v * self.scale, 5), 0.0]
            for u, v in hand_space(self.pose)
        ]

    def to_json(self) -> dict:
        return {"lm": self.landmarks(), "handedness": self.handedness, "score": self.score}


class Script:
    """Builds a session frame by frame at 30 fps."""

    def __init__(self, dominant: str = "right", bindings: list[str] | None = None) -> None:
        self.header: dict = {"type": "header", "v": 1, "aspect": ASPECT, "dominantHand": dominant,
                             "bindings": bindings}
        self.frames: list[dict] = []
        self.t = 100.0

    def hold(self, n: int, *hands: Hand) -> Script:
        for _ in range(n):
            self._frame(list(hands))
        return self

    def move(self, n: int, start: Hand, end_wrist: tuple[float, float], end_scale: float | None = None,
             *others: Hand) -> Script:
        """Interpolate the wrist (and optionally the scale) over n frames."""
        (x0, y0), (x1, y1) = start.wrist, end_wrist
        s0 = start.scale
        s1 = s0 if end_scale is None else end_scale
        for i in range(1, n + 1):
            a = i / n
            h = Hand(start.pose, (x0 + (x1 - x0) * a, y0 + (y1 - y0) * a), s0 + (s1 - s0) * a,
                     start.handedness, start.score)
            self._frame([h, *others])
        return self

    def empty(self, n: int) -> Script:
        for _ in range(n):
            self._frame([])
        return self

    def _frame(self, hands: list[Hand]) -> None:
        self.frames.append({"t": round(self.t, 4), "hands": [h.to_json() for h in hands]})
        self.t += 1 / FPS

    def write(self, path: Path, expect: list[list[str]], note: str,
              phases: tuple[str, ...] = ("end",), gestures: list[str] | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        header = {**self.header, "expect": expect, "phases": list(phases), "gestures": gestures,
                  "note": note}
        with path.open("w") as fh:
            fh.write(json.dumps(header) + "\n")
            for f in self.frames:
                fh.write(json.dumps(f) + "\n")
