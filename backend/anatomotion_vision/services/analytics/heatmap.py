"""Attention heatmaps (Phase IV item 8).

Gaze points accumulate into a coarse grid; blurring and colour-mapping that grid
gives the familiar red-yellow overlay. Two levels, because they answer different
questions:

* **Screen heatmap** - where attention went on the *interface*. This is the
  classic usability artefact, and the one the report needs: "students spent
  62 % of their attention on the 3D model, 24 % on the info panel and 3 % on the
  gesture legend" is direct evidence about the design.
* **Per-part attention** - which anatomical structures were looked at, and for
  how long. Nearly free, because the viewer already ray-casts from the pointer
  to decide what is hovered; it ray-casts from the gaze point too.

The grid is deliberately coarse (64x36 by default). Webcam gaze is good to about
a hand's width on screen, and a 1920-wide heatmap would imply an accuracy that
does not exist.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

#: A perceptually ordered ramp: transparent -> blue -> green -> yellow -> red.
COLORS = [
    (0.0, (0, 0, 0, 0)),
    (0.25, (49, 130, 189, 90)),
    (0.5, (49, 189, 128, 150)),
    (0.75, (250, 204, 21, 200)),
    (1.0, (244, 63, 94, 235)),
]


@dataclass
class Heatmap:
    """Accumulated attention over one session."""

    width: int = 64
    height: int = 36
    grid: np.ndarray = field(default_factory=lambda: np.zeros((36, 64), dtype=np.float64))
    #: Seconds of attention per named region, and per anatomical part.
    regions: dict[str, float] = field(default_factory=dict)
    parts: dict[str, float] = field(default_factory=dict)
    samples: int = 0

    def __post_init__(self) -> None:
        if self.grid.shape != (self.height, self.width):
            self.grid = np.zeros((self.height, self.width), dtype=np.float64)

    def add(
        self,
        point: tuple[float, float] | None,
        dt: float = 1 / 10,
        region: str | None = None,
        part: str | None = None,
    ) -> None:
        """Record `dt` seconds of looking at `point`."""
        if point is None or dt <= 0:
            return
        x, y = point
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            return
        col = min(self.width - 1, int(x * self.width))
        row = min(self.height - 1, int(y * self.height))
        self.grid[row, col] += dt
        self.samples += 1
        if region:
            self.regions[region] = self.regions.get(region, 0.0) + dt
        if part:
            self.parts[part] = self.parts.get(part, 0.0) + dt

    # ---- reading it back -------------------------------------------------

    def total_seconds(self) -> float:
        return float(self.grid.sum())

    def region_shares(self) -> dict[str, float]:
        """Fraction of attention per region, which is what the report quotes."""
        total = sum(self.regions.values())
        if total <= 0:
            return {}
        return {name: round(value / total, 4) for name, value in sorted(self.regions.items())}

    def top_parts(self, limit: int = 10) -> list[tuple[str, float]]:
        return sorted(self.parts.items(), key=lambda kv: kv[1], reverse=True)[:limit]

    def blurred(self, sigma: float = 1.6) -> np.ndarray:
        """The grid smoothed into a continuous field, normalised to 0..1.

        A separable Gaussian: blurring rows then columns is the same as a 2D
        blur and costs far less, which matters not at all at this size but is
        the right way to write it.
        """
        if self.grid.max() <= 0:
            return np.zeros_like(self.grid)
        radius = max(1, int(math.ceil(sigma * 3)))
        xs = np.arange(-radius, radius + 1, dtype=np.float64)
        kernel = np.exp(-(xs**2) / (2 * sigma * sigma))
        kernel /= kernel.sum()
        out = np.apply_along_axis(lambda row: np.convolve(row, kernel, mode="same"), 1, self.grid)
        out = np.apply_along_axis(lambda col: np.convolve(col, kernel, mode="same"), 0, out)
        peak = out.max()
        return out / peak if peak > 0 else out

    def to_rgba(self, sigma: float = 1.6) -> np.ndarray:
        """An (h, w, 4) uint8 image of the heatmap, ready to draw over the UI."""
        field_ = self.blurred(sigma)
        stops = np.array([s for s, _ in COLORS])
        colors = np.array([c for _, c in COLORS], dtype=np.float64)
        out = np.zeros((self.height, self.width, 4), dtype=np.uint8)
        for channel in range(4):
            out[:, :, channel] = np.interp(field_, stops, colors[:, channel]).astype(np.uint8)
        return out

    # ---- persistence ----------------------------------------------------------

    def as_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "grid": [round(v, 3) for v in self.grid.flatten().tolist()],
            "regions": {k: round(v, 2) for k, v in self.regions.items()},
            "parts": {k: round(v, 2) for k, v in self.parts.items()},
            "samples": self.samples,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Heatmap":
        if not isinstance(data, dict):
            return cls()
        width = int(data.get("width", 64))
        height = int(data.get("height", 36))
        heatmap = cls(width=width, height=height)
        values = data.get("grid")
        if isinstance(values, list) and len(values) == width * height:
            heatmap.grid = np.asarray(values, dtype=np.float64).reshape(height, width)
        heatmap.regions = {str(k): float(v) for k, v in (data.get("regions") or {}).items()}
        heatmap.parts = {str(k): float(v) for k, v in (data.get("parts") or {}).items()}
        heatmap.samples = int(data.get("samples", 0))
        return heatmap

    def merged(self, other: "Heatmap") -> "Heatmap":
        """Two sessions added together, for a whole-class view."""
        out = Heatmap(self.width, self.height)
        out.grid = self.grid + (other.grid if other.grid.shape == self.grid.shape else 0)
        out.samples = self.samples + other.samples
        for source in (self.regions, other.regions):
            for key, value in source.items():
                out.regions[key] = out.regions.get(key, 0.0) + value
        for source in (self.parts, other.parts):
            for key, value in source.items():
                out.parts[key] = out.parts.get(key, 0.0) + value
        return out
