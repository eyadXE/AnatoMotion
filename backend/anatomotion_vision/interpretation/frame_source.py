"""L2 output consumed by the transport layer.

The transport only talks to a `FrameSource`: it takes the latest semantic
state, drains gesture events, and fetches the preview JPEG, then turns them
into protocol messages. `IdleFrameSource` (no camera) is used by tests and
when the camera pipeline is disabled.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal, Protocol

if TYPE_CHECKING:
    from .gestures.base import GestureEvent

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
class ARAnchor:
    """Where the AR object sits, in camera space (Phase IV item 3)."""

    source: Literal["card"]
    position: tuple[float, float, float]
    quaternion: tuple[float, float, float, float]
    size_m: float
    conf: float
    id: int | None = None
    #: Which organ card the pose is sitting on. The viewer shows *this* organ,
    #: so holding up the brain card puts a brain in your hand whatever module
    #: happens to be open behind the AR view.
    organ: str | None = None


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
    #: Only while AR view is on; None means "nothing to anchor to right now".
    anchor: ARAnchor | None = None


@dataclass(frozen=True)
class ServiceStatus:
    camera: Literal["ok", "missing"] = "missing"
    hands: Literal["ok", "missing"] = "missing"
    pen: Literal["yolo", "color", "missing"] = "missing"
    lighting: Literal["ok", "dark"] = "ok"


class FrameSource(Protocol):
    def start(self) -> None: ...

    def stop(self) -> None: ...

    def take_frame(self) -> FrameState:
        """Latest state; continuous deltas are summed since the previous call."""
        ...

    def drain_events(self) -> list[GestureEvent]: ...

    def status(self) -> ServiceStatus: ...

    def preview_jpeg(self) -> bytes | None: ...

    def awareness(self) -> dict[str, Any] | None:
        """Context snapshot for the `awareness` message, or None if not sensed."""
        ...

    def drain_actions(self) -> list[Any]:
        """Strokes recognised since the last call (Phase IV item 5)."""
        ...

    def ar_jpeg(self) -> bytes | None:
        """Clean camera frame for the AR background, or None when AR is off."""
        ...

    def set_strokes(self, names: list[str] | None) -> None:
        """Which strokes the active screen listens for."""
        ...

    def apply_settings(self, settings: dict[str, Any]) -> None: ...

    def set_bindings(self, bindings: list[str] | None) -> None: ...

    def set_listener(self, cb: Callable[[], None]) -> None:
        """`cb` is called from the worker thread whenever new state is ready."""
        ...

    def calibrate(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """Handles a `calibrate` message; returns fields for the `calibration` reply, if any."""
        ...


class IdleFrameSource:
    """Reports 'nothing tracked'. No camera, no models."""

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def take_frame(self) -> FrameState:
        return FrameState()

    def drain_events(self) -> list[GestureEvent]:
        return []

    def status(self) -> ServiceStatus:
        return ServiceStatus()

    def preview_jpeg(self) -> bytes | None:
        return None

    def awareness(self) -> dict[str, Any] | None:
        return None

    def drain_actions(self) -> list[Any]:
        return []

    def ar_jpeg(self) -> bytes | None:
        return None

    def set_strokes(self, names: list[str] | None) -> None:
        pass

    def apply_settings(self, settings: dict[str, Any]) -> None:
        pass

    def set_bindings(self, bindings: list[str] | None) -> None:
        pass

    def set_listener(self, cb: Callable[[], None]) -> None:
        pass

    def calibrate(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        if msg.get("action") == "corner":
            return {"step": "corners", "status": "fail", "detail": "no camera", "corner": msg.get("corner")}
        return None
