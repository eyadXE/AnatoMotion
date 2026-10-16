"""L2 output consumed by the transport layer.

The transport only ever sees `FrameSource.snapshot()` (the latest semantic
state) and `FrameSource.status()`, and turns them into protocol messages.
M0 ships `IdleFrameSource`: no camera or models yet, so nothing is tracked.
M1/M2 replace it with the real pipeline.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

TrackState = Literal["ok", "low", "lost"]


@dataclass(frozen=True)
class Pointer:
    x: float  # normalized 0..1, already mirrored + boxed
    y: float
    src: Literal["pen", "finger"]
    conf: float


@dataclass(frozen=True)
class HandState:
    present: bool = False
    pose: Literal["open", "fist", "pinch", "thumbs_up", "other"] = "other"
    conf: float = 0.0


@dataclass(frozen=True)
class FrameState:
    pointer: Pointer | None = None
    ndh: HandState = field(default_factory=HandState)
    pen: TrackState = "lost"
    hand: TrackState = "lost"
    fps: float = 0.0
    latency_ms: int = 0
    zoom_delta: float = 0.0
    rotate_delta: tuple[float, float] = (0.0, 0.0)
    scroll_delta: float = 0.0


@dataclass(frozen=True)
class ServiceStatus:
    camera: Literal["ok", "missing"] = "missing"
    hands: Literal["ok", "missing"] = "missing"
    pen: Literal["yolo", "color", "missing"] = "missing"
    lighting: Literal["ok", "dark"] = "ok"


class FrameSource(Protocol):
    def snapshot(self) -> FrameState: ...

    def status(self) -> ServiceStatus: ...


class IdleFrameSource:
    """Reports 'nothing tracked' until the perception pipeline exists."""

    def snapshot(self) -> FrameState:
        return FrameState()

    def status(self) -> ServiceStatus:
        return ServiceStatus()
