"""Color-tip pen detector (SPEC §7.2 `color` mode).

Full-frame HSV threshold on a downscaled frame, morphological open, then
every blob within the size limits becomes a candidate. Each candidate's
centroid is refined on the full-resolution frame inside a small ROI, for
sub-pixel pointer accuracy at 40-100 cm.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import cv2
import numpy as np

from .base import PenCandidate

# OpenCV HSV: H in 0..180, S and V in 0..255
PRESETS: dict[str, tuple[tuple[int, int, int], tuple[int, int, int]]] = {
    "green": ((35, 90, 90), (85, 255, 255)),  # neon-green highlighter cap (default)
    "magenta": ((140, 90, 90), (172, 255, 255)),
    "orange": ((5, 140, 140), (22, 255, 255)),
    "blue": ((95, 140, 80), (125, 255, 255)),
}


@dataclass(frozen=True)
class ColorTipConfig:
    color: str = "green"
    hsv_low: tuple[int, int, int] | None = None  # overrides the preset when both are set
    hsv_high: tuple[int, int, int] | None = None
    work_width: int = 640  # detection resolution (height keeps the aspect)
    min_area_px: int = 10  # at work resolution; ~1.5 cm cap at 1 m is ~35 px
    max_area_frac: float = 0.02  # anything bigger is not a pen tip (a green shirt, a wall)
    good_area_px: int = 60  # blobs this big or bigger get full size confidence
    max_candidates: int = 4
    refine_margin_px: int = 6  # full-res refinement window = blob bbox + this margin

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> ColorTipConfig:
        vals = {k: v for k, v in cfg.items() if k in cls.__dataclass_fields__}
        for k in ("hsv_low", "hsv_high"):
            if vals.get(k) is not None:
                vals[k] = tuple(vals[k])
        return cls(**vals)

    def hsv_range(self) -> tuple[np.ndarray, np.ndarray]:
        if self.hsv_low is not None and self.hsv_high is not None:
            lo, hi = self.hsv_low, self.hsv_high
        else:
            lo, hi = PRESETS[self.color]
        return np.array(lo, dtype=np.uint8), np.array(hi, dtype=np.uint8)


class ColorTipDetector:
    kind: Literal["color", "yolo"] = "color"

    def __init__(self, cfg: ColorTipConfig) -> None:
        self.cfg = cfg
        self.lo, self.hi = cfg.hsv_range()
        self._kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))

    def mask(self, bgr: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        m = cv2.inRange(hsv, self.lo, self.hi)
        return cv2.morphologyEx(m, cv2.MORPH_OPEN, self._kernel)

    def detect(
        self, bgr: np.ndarray, wrists: list[tuple[float, float]] | None = None
    ) -> list[PenCandidate]:
        c = self.cfg
        h, w = bgr.shape[:2]
        scale = c.work_width / w
        small = cv2.resize(bgr, (c.work_width, round(h * scale)), interpolation=cv2.INTER_AREA)
        sh, sw = small.shape[:2]
        mask = self.mask(small)
        n, _labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
        max_area = c.max_area_frac * sw * sh
        blobs = []
        for i in range(1, n):
            area = int(stats[i, cv2.CC_STAT_AREA])
            if c.min_area_px <= area <= max_area:
                bx, by = stats[i, cv2.CC_STAT_LEFT], stats[i, cv2.CC_STAT_TOP]
                bw, bh = stats[i, cv2.CC_STAT_WIDTH], stats[i, cv2.CC_STAT_HEIGHT]
                solidity = area / float(bw * bh)
                blobs.append((area, solidity, centroids[i], (bx, by, bw, bh)))
        blobs.sort(key=lambda b: -b[0])

        out = []
        for area, solidity, (cx, cy), bbox in blobs[: c.max_candidates]:
            fx, fy = self._refine(bgr, cx / scale, cy / scale, [v / scale for v in bbox])
            size_conf = min(1.0, area / c.good_area_px)
            conf = round(float(size_conf * min(1.0, 0.4 + solidity)), 3)
            out.append(PenCandidate(tip=(fx / w, fy / h), area=area / (sw * sh), conf=conf))
        return out

    def _refine(
        self, bgr: np.ndarray, x: float, y: float, bbox: list[float]
    ) -> tuple[float, float]:
        """Centroid of the color mask in a full-resolution window around the blob."""
        m_px = self.cfg.refine_margin_px
        h, w = bgr.shape[:2]
        bx, by, bw, bh = bbox
        x0, y0 = max(0, int(bx) - m_px), max(0, int(by) - m_px)
        x1, y1 = min(w, int(bx + bw) + m_px + 1), min(h, int(by + bh) + m_px + 1)
        m = self.mask(bgr[y0:y1, x0:x1])
        mom = cv2.moments(m, binaryImage=True)
        if mom["m00"] < 1:
            return x, y
        return x0 + mom["m10"] / mom["m00"], y0 + mom["m01"] / mom["m00"]
