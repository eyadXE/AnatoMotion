"""Runs the NDH gesture machines, applies bindings and mutual exclusion.

- Only gestures in the active bindings are evaluated and emitted (SPEC §6.2),
  which saves CPU and prevents false positives. `None` = all (no context yet).
- Pinch, grab and thumbs-up are exclusive: while one is active the others
  can't start.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any, Protocol

from ..features import HandFeatures
from .base import ALL_GESTURES, GestureName, Output
from .grab import GrabConfig, GrabMachine
from .fingers import COUNTS, finger_pose
from .hold import HoldConfig, HoldMachine, thumbs_up_pose
from .pinch import PinchConfig, PinchMachine
from .pump import PumpConfig, PumpMachine


class Machine(Protocol):
    @property
    def active(self) -> bool: ...

    def reset(self) -> None: ...

    def update(self, f: HandFeatures | None, t: float, allow_start: bool = True) -> Output: ...


class GestureEngine:
    def __init__(self, cfg: dict[str, Any]) -> None:
        self.pinch = PinchMachine(PinchConfig.from_config(cfg.get("pinch", {})))
        self.grab = GrabMachine(GrabConfig.from_config(cfg.get("grab", {})))
        self.thumbs_up = HoldMachine(
            "thumbs_up",
            thumbs_up_pose,
            HoldConfig.from_config({"hold_s": 0.7, "still_tol": 0.045, **cfg.get("thumbs_up", {})}),
        )
        self.pump = PumpMachine(PumpConfig.from_config(cfg.get("hand_pump", {})))
        # G8: counting on one hand. One held-pose machine per count, which is
        # the same machinery the thumbs-up uses - a count is a pose you hold.
        finger_cfg = HoldConfig.from_config(
            {"hold_s": 0.6, "still_tol": 0.06, **cfg.get("fingers", {})}
        )
        self.fingers = {
            n: HoldMachine(f"fingers_{n}", finger_pose(n), finger_cfg) for n in COUNTS
        }
        # machine -> gestures it can emit
        self._machines: list[tuple[Machine, frozenset[GestureName]]] = [
            (self.pinch, frozenset({"pinch_tap", "pinch_hold"})),
            (self.grab, frozenset({"grab"})),
            (self.thumbs_up, frozenset({"thumbs_up"})),
            (self.pump, frozenset({"hand_pump"})),
            *((m, frozenset({f"fingers_{n}"})) for n, m in self.fingers.items()),
        ]
        # Only one timed hold may be forming at a time, so a hand on its way
        # from one shape to another cannot start two answers at once.
        self._exclusive: list[Machine] = [
            self.pinch,
            self.grab,
            self.thumbs_up,
            *self.fingers.values(),
        ]
        self.bindings: frozenset[GestureName] = frozenset(ALL_GESTURES)

    def set_bindings(self, bindings: Iterable[str] | None) -> None:
        new = frozenset(ALL_GESTURES) if bindings is None else frozenset(
            b for b in bindings if b in ALL_GESTURES
        )
        for machine, names in self._machines:
            if not (names & new):
                machine.reset()
        self.bindings = new  # type: ignore[assignment]

    def update(self, f: HandFeatures | None, t: float) -> Output:
        out = Output()
        for machine, names in self._machines:
            if not (names & self.bindings):
                continue
            # The pump goes open -> fist -> open, so on a screen that also uses
            # a fist to rotate there is no way to tell the two apart. Rotation
            # is the older, more frequent gesture, so it wins and the pump
            # stands down. In practice they are never bound together: the pump
            # belongs to the start menu, grab to the viewer.
            if machine is self.pump and "grab" in self.bindings:
                machine.reset()
                continue
            # The other half of that problem, and the one that actually bit:
            # the fist in the middle of a pump is "all four fingers curled",
            # which is most of a thumbs-up. People do not tuck the thumb in
            # when they make a quick fist, so pumping opened the menu. While a
            # pump is under way the thumbs-up stands down.
            if machine is self.thumbs_up and self.pump.in_progress:
                machine.reset()
                continue
            blocked = any(m.active for m in self._exclusive if m is not machine)
            allow = (machine.active or not blocked) if machine in self._exclusive else True
            res = machine.update(f, t, allow_start=allow)
            out.events.extend(e for e in res.events if e.name in self.bindings)
            if "pinch_hold" in names and "pinch_hold" in self.bindings:
                out.continuous.zoom += res.continuous.zoom
                out.continuous.scroll += res.continuous.scroll
            if "grab" in names:
                out.continuous.rotate_dx += res.continuous.rotate_dx
                out.continuous.rotate_dy += res.continuous.rotate_dy
        return out


def classify_pose(f: HandFeatures | None, pinch_on: float) -> str:
    """Coarse pose label for the `ndh.pose` field of frame messages."""
    if f is None:
        return "other"
    if f.thumbs_up:
        return "thumbs_up"
    if f.fist:
        return "fist"
    if f.pinching(pinch_on):
        return "pinch"
    if f.open_palm:
        return "open"
    return "other"
