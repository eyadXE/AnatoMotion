"""Hold the AR organ steady on the card (Phase IV item 3).

A pose solved independently on every frame jitters: the four corners move by a
pixel or two between frames, and a couple of pixels at the corners is a visible
wobble by the time it reaches a model held at arm's length. The jitter is
*noise*, not movement, so it is filtered out here rather than left for the
browser to hide with a long animation.

Three things happen:

1. **Exponential smoothing** of the position and of the rotation. The rotation
   is smoothed as a quaternion with the hemisphere fixed first - interpolating
   `q` towards `-q` is the classic way to make an object spin the long way
   round for no reason.
2. **A jump cut.** If the pose moves further than `jump_m` in one frame, the
   filter is reset rather than dragged: that is a card being moved, not noise,
   and smoothing through it would make the organ lag behind the hand.
3. **Coasting.** The card is missed on the odd frame, usually to motion blur.
   Dropping the anchor for one frame makes the organ blink out. The last pose
   is held for `coast_s` before the anchor is reported as lost.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from ..anchor.base import AnchorPose


@dataclass(frozen=True)
class AnchorFilterConfig:
    #: 0..1 per frame. Lower is steadier and laggier.
    smoothing: float = 0.35
    #: A move further than this in one frame is real, so the filter restarts.
    jump_m: float = 0.08
    #: How long the last pose is held when the card is not seen.
    coast_s: float = 0.25

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> AnchorFilterConfig:
        return cls(**{k: v for k, v in cfg.items() if k in cls.__dataclass_fields__})


def _dot(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _normalise(q: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    n = math.sqrt(_dot(q, q)) or 1.0
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


class AnchorFilter:
    """Smooths a stream of poses, and coasts over the frames that have none."""

    def __init__(self, cfg: AnchorFilterConfig | None = None) -> None:
        self.cfg = cfg or AnchorFilterConfig()
        self._pose: AnchorPose | None = None
        self._last_seen = -math.inf

    def reset(self) -> None:
        self._pose = None
        self._last_seen = -math.inf

    def update(self, pose: AnchorPose | None, now: float) -> AnchorPose | None:
        if pose is None:
            if self._pose is None or now - self._last_seen > self.cfg.coast_s:
                self._pose = None
                return None
            return self._pose  # coast: one missed frame must not blink the organ
        self._last_seen = now

        previous = self._pose
        if previous is None:
            self._pose = pose
            return pose

        k = self.cfg.smoothing
        moved = math.dist(previous.position, pose.position)
        if moved > self.cfg.jump_m:
            self._pose = pose  # a real movement; do not drag the organ behind it
            return pose

        position = tuple(p + (n - p) * k for p, n in zip(previous.position, pose.position))
        # Put the new rotation in the same hemisphere first, or the organ spins
        # the long way round between two rotations that are nearly identical.
        target = pose.quaternion
        if _dot(previous.quaternion, target) < 0:
            target = tuple(-v for v in target)  # type: ignore[assignment]
        quaternion = _normalise(
            tuple(p + (n - p) * k for p, n in zip(previous.quaternion, target))  # type: ignore[arg-type]
        )
        self._pose = AnchorPose(
            source=pose.source,
            position=position,  # type: ignore[arg-type]
            quaternion=quaternion,
            size_m=pose.size_m,
            conf=pose.conf,
            id=pose.id,
        )
        return self._pose
