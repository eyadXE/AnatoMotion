"""One-Euro filter (Casiez et al., CHI 2012) for the pointer.

Low speed -> low cutoff (removes jitter while aiming); high speed -> higher
cutoff (removes lag while moving). Values are in normalized screen units
(0..1), so `beta` is larger than the pixel-space values in the paper.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OneEuroParams:
    min_cutoff: float = 1.5  # Hz
    beta: float = 10.0
    d_cutoff: float = 1.0  # Hz, for the speed estimate

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> OneEuroParams:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


def _alpha(cutoff: float, dt: float) -> float:
    tau = 1.0 / (2 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


class OneEuro1D:
    def __init__(self, p: OneEuroParams) -> None:
        self.p = p
        self._x: float | None = None
        self._dx = 0.0
        self._t = 0.0

    def reset(self) -> None:
        self._x = None
        self._dx = 0.0

    def __call__(self, x: float, t: float) -> float:
        if self._x is None:
            self._x, self._t = x, t
            return x
        dt = t - self._t
        if dt <= 0:
            return self._x
        self._t = t
        dx = (x - self._x) / dt
        self._dx += _alpha(self.p.d_cutoff, dt) * (dx - self._dx)
        cutoff = self.p.min_cutoff + self.p.beta * abs(self._dx)
        self._x += _alpha(cutoff, dt) * (x - self._x)
        return self._x


class OneEuro2D:
    def __init__(self, p: OneEuroParams) -> None:
        self.fx = OneEuro1D(p)
        self.fy = OneEuro1D(p)

    @property
    def params(self) -> OneEuroParams:
        return self.fx.p

    @params.setter
    def params(self, p: OneEuroParams) -> None:
        self.fx.p = self.fy.p = p

    def reset(self) -> None:
        self.fx.reset()
        self.fy.reset()

    def __call__(self, x: float, y: float, t: float) -> tuple[float, float]:
        return self.fx(x, t), self.fy(y, t)
