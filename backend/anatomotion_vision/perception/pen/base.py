"""Pen detector contract (L1).

A detector returns every plausible tip candidate in the frame. Choosing
which candidate is the pen (tracking continuity, nearness to the pen hand)
is interpretation, done in L2 (`interpretation/pointer.py`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

import numpy as np


@dataclass(frozen=True)
class PenCandidate:
    tip: tuple[float, float]  # normalized image coords (0..1), mirrored frame
    area: float  # blob area as a fraction of the frame area
    conf: float  # 0..1, detector's own confidence (blob size and solidity)


class PenDetector(Protocol):
    kind: Literal["color", "yolo"]

    def detect(
        self, bgr: np.ndarray, wrists: list[tuple[float, float]] | None = None
    ) -> list[PenCandidate]:
        """Every plausible tip in the frame.

        `wrists` are the wrist positions of the hands currently in view, in
        normalized image coordinates. The YOLO detector needs them: a detection
        box covers the whole pen, and the tip is its end *away from the hand*.
        The colour detector ignores them - a coloured tip is already the tip.
        """
        ...
