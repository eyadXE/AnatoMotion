"""Session recordings (.jsonl) and replay through L2 (SPEC §11).

Format, one JSON object per line:
    {"type": "header", "v": 1, "aspect": 1.778, "dominantHand": "right",
     "bindings": null | [...], "expect": [["pinch_tap", "end"], ...],
     "phases": ["end"], "gestures": null | [...], "note": "..."}
    {"t": 12.345, "hands": [{"lm": [[x, y, z] x 21], "handedness": "left", "score": 0.97}],
     "pen": [{"tip": [x, y], "area": 0.0004, "conf": 0.9}]}   # pen is optional

`expect` (optional) lists the gesture events, in order, that replay must
produce, counting only the phases in `phases` (default ["end"]: the
gestures that actually fired) and, if set, only the gestures in `gestures`. Recordings made with
`tools/record_session.py` and synthetic fixtures share this format.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ..perception.hands import HandObservation
from ..perception.pen.base import PenCandidate
from .gestures.base import Continuous, GestureEvent
from .interpreter import Interpreter, Step


@dataclass
class Session:
    header: dict[str, Any]
    frames: list[tuple[float, list[HandObservation], list[PenCandidate]]]


@dataclass
class ReplayResult:
    events: list[GestureEvent] = field(default_factory=list)
    continuous: Continuous = field(default_factory=Continuous)
    steps: list[Step] = field(default_factory=list)

    def fired(
        self, phases: Iterable[str] = ("end",), gestures: Iterable[str] | None = None
    ) -> list[tuple[str, str]]:
        keep = set(phases)
        names = set(gestures) if gestures is not None else None
        return [
            (e.name, e.phase)
            for e in self.events
            if e.phase in keep and (names is None or e.name in names)
        ]

    def matches(self, header: dict[str, Any]) -> bool:
        return self.fired(header.get("phases", ["end"]), header.get("gestures")) == [
            tuple(x) for x in header.get("expect", [])
        ]


def observation_to_json(h: HandObservation) -> dict[str, Any]:
    return {
        "lm": np.round(h.landmarks, 5).tolist(),
        "handedness": h.handedness,
        "score": round(h.score, 4),
    }


def pen_to_json(p: PenCandidate) -> dict[str, Any]:
    return {"tip": [round(p.tip[0], 5), round(p.tip[1], 5)], "area": round(p.area, 6), "conf": p.conf}


def _pen(d: dict[str, Any]) -> PenCandidate:
    return PenCandidate(tip=(float(d["tip"][0]), float(d["tip"][1])), area=float(d.get("area", 0.0)),
                        conf=float(d.get("conf", 1.0)))


def _observation(d: dict[str, Any]) -> HandObservation:
    return HandObservation(
        landmarks=np.asarray(d["lm"], dtype=np.float32),
        handedness=d["handedness"],
        score=float(d.get("score", 1.0)),
    )


def load_session(path: Path) -> Session:
    header: dict[str, Any] = {}
    frames: list[tuple[float, list[HandObservation], list[PenCandidate]]] = []
    for line in _lines(path):
        rec = json.loads(line)
        if rec.get("type") == "header":
            header = rec
        else:
            frames.append((
                float(rec["t"]),
                [_observation(h) for h in rec.get("hands", [])],
                [_pen(p) for p in rec.get("pen", [])],
            ))
    return Session(header=header, frames=frames)


def _lines(path: Path) -> Iterator[str]:
    with path.open() as fh:
        for line in fh:
            if line.strip():
                yield line


def replay(session: Session, config: dict[str, Any]) -> ReplayResult:
    h = session.header
    interp = Interpreter(config, aspect=float(h.get("aspect", 16 / 9)))
    interp.set_dominant(h.get("dominantHand", "right"))
    interp.set_bindings(h.get("bindings"))
    interp.set_mode(h.get("mode", "pen_hand"))
    result = ReplayResult()
    for t, hands, pen in session.frames:
        step = interp.step(hands, t, pen)
        result.steps.append(step)
        result.events.extend(step.events)
        result.continuous.add(step.continuous)
    return result
