"""S1 step 3 "Reach the corners" -> interaction box (SPEC §3.3, §7.3).

The frontend sends each corner target's screen position (normalized) when
the user dwells on it; we pair it with the pointer source's raw camera
position at that moment. Two pairs define the linear camera -> screen map,
so the box is solved exactly (the targets don't have to sit in the corners).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

log = logging.getLogger(__name__)

Point = tuple[float, float]


def solve_box(raw_tl: Point, scr_tl: Point, raw_br: Point, scr_br: Point) -> tuple[float, float, float, float] | None:
    """Box (x0, y0, x1, y1) in camera coords such that raw_tl -> scr_tl and raw_br -> scr_br."""
    out = []
    for axis in (0, 1):
        ds = scr_br[axis] - scr_tl[axis]
        dr = raw_br[axis] - raw_tl[axis]
        if ds <= 0.1 or dr <= 0.02:  # targets too close, or the hand barely moved: reject
            return None
        span = dr / ds
        lo = raw_tl[axis] - scr_tl[axis] * span
        out.append((lo, lo + span))
    (x0, x1), (y0, y1) = out
    return (round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4))


class CornerCalibration:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._pairs: dict[str, tuple[Point, Point]] = {}

    def start(self) -> None:
        self._pairs.clear()

    def add(self, corner: str, raw: Point, screen: Point) -> tuple[float, float, float, float] | None:
        """Records a corner; returns the solved box once both corners are in."""
        self._pairs[corner] = (raw, screen)
        if "tl" in self._pairs and "br" in self._pairs:
            (rt, st), (rb, sb) = self._pairs["tl"], self._pairs["br"]
            return solve_box(rt, st, rb, sb)
        return None

    def load(self) -> tuple[float, float, float, float] | None:
        try:
            box = json.loads(self.path.read_text())["box"]
            return (float(box[0]), float(box[1]), float(box[2]), float(box[3]))
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            return None

    def save(self, box: tuple[float, float, float, float]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"box": list(box)}, indent=2) + "\n")
        except OSError as exc:
            log.warning("could not save calibration: %s", exc)

    def clear(self) -> None:
        self._pairs.clear()
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
