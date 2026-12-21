"""What the situation is, as a few debounced words.

The service watches signals the pipeline already computes - how bright the
room is, how steady the tracking is, whether a pointer is in view - adds the
clock, and turns them into a small vocabulary:

======================  ===========================================
``timeOfDay``           morning | afternoon | evening | night
``lighting``            ok | dim | dark
``tracking``            steady | unsteady | lost
``presence``            present | away
``sessionMinutes``      minutes since this study session started
======================  ===========================================

It publishes **signals, not decisions**: what to do about "the room is dim" is
a question about the interface, so the rule table lives in the browser
(`frontend/src/core/context.ts`). That keeps the table that the report prints
and the code that runs it the same thing.

**Debouncing is the whole trick.** Raw signals flicker - a hand wobbles for two
frames, a cloud passes the window - and an interface that reacts to flicker is
worse than one that does not react at all. Every signal here must hold its new
value continuously for a configured time before the change is published, so
`tracking` does not rattle between steady and unsteady at 30 Hz.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Awareness:
    """One published snapshot of the situation."""

    timeOfDay: str = "afternoon"
    hour: int = 12
    lighting: str = "ok"
    tracking: str = "lost"
    presence: str = "away"
    sessionMinutes: float = 0.0   # whole minutes since the session started

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class Debounced:
    """Holds a value until a different one has persisted long enough.

    `hold_s` may differ per target value: going *to* "away" should take 20 s,
    while coming *back* to "present" should be immediate.
    """

    def __init__(self, value: str, holds: dict[str, float], default_hold: float) -> None:
        self.value = value
        self.holds = holds
        self.default_hold = default_hold
        self._candidate: str | None = None
        self._since = 0.0

    def hold_for(self, value: str) -> float:
        return self.holds.get(value, self.default_hold)

    def observe(self, raw: str, now: float) -> bool:
        """Feed a raw reading. Returns True if the published value just changed."""
        if raw == self.value:
            self._candidate = None
            return False
        if raw != self._candidate:
            self._candidate = raw
            self._since = now
            return False
        if now - self._since >= self.hold_for(raw):
            self.value = raw
            self._candidate = None
            return True
        return False


class ContextService:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        cfg = dict(config or {})
        self.enabled: bool = cfg.get("enabled", True)

        clock = cfg.get("clock", {})
        self.morning_from: int = clock.get("morning_from", 5)
        self.afternoon_from: int = clock.get("afternoon_from", 12)
        self.evening_from: int = clock.get("evening_from", 18)
        self.night_from: int = clock.get("night_from", 22)

        light = cfg.get("lighting", {})
        self.dark_below: float = light.get("dark_below", 55.0)
        self.dim_below: float = light.get("dim_below", 75.0)
        # A small gap on the way back up stops a value sitting on a threshold
        # from oscillating (classic Schmitt-trigger hysteresis).
        self.light_margin: float = light.get("margin", 6.0)

        track = cfg.get("tracking", {})
        presence = cfg.get("presence", {})

        self._lighting = Debounced("ok", {}, light.get("hold_s", 2.0))
        self._tracking = Debounced(
            "lost",
            {
                "steady": track.get("steady_hold_s", 1.5),
                "unsteady": track.get("unsteady_hold_s", 1.0),
                "lost": track.get("lost_hold_s", 0.6),
            },
            1.0,
        )
        self._presence = Debounced(
            "away",
            {"away": presence.get("away_after_s", 20.0), "present": presence.get("back_after_s", 0.2)},
            1.0,
        )

        # Anchored on the first observe(), so the session clock always uses the
        # same time source as the caller rather than assuming time.monotonic().
        self._started: float | None = None
        self._snapshot = Awareness()
        self._hour = -1

    # ---- lifecycle -------------------------------------------------------

    def reset(self) -> None:
        """A new study session: the clock on "how long have you been at this" restarts."""
        self._started = None
        self._lighting = Debounced("ok", self._lighting.holds, self._lighting.default_hold)
        self._tracking = Debounced("lost", self._tracking.holds, self._tracking.default_hold)
        self._presence = Debounced("away", self._presence.holds, self._presence.default_hold)
        self._snapshot = Awareness()
        self._hour = -1

    # ---- sensing -----------------------------------------------------------

    def _light_level(self, luminance: float) -> str:
        """Three bands with hysteresis: a reading on a threshold must clearly cross it."""
        current = self._lighting.value
        m = self.light_margin
        if current == "dark":
            return "dark" if luminance < self.dark_below + m else ("dim" if luminance < self.dim_below + m else "ok")
        if current == "dim":
            if luminance < self.dark_below:
                return "dark"
            return "dim" if luminance < self.dim_below + m else "ok"
        # currently ok
        if luminance < self.dark_below:
            return "dark"
        return "dim" if luminance < self.dim_below else "ok"

    @staticmethod
    def _track_level(pen: str, hand: str, pointer_present: bool) -> str:
        """How trustworthy the pointer is right now.

        "unsteady" is the interesting one: tracking is working, but not well, so
        dwell selection becomes error-prone and the interface should slow down
        rather than guess.
        """
        if not pointer_present and pen == "lost" and hand == "lost":
            return "lost"
        if pen == "low" or hand == "low" or (not pointer_present and hand != "lost"):
            return "unsteady"
        return "steady"

    def time_of_day(self, hour: int) -> str:
        if hour >= self.night_from or hour < self.morning_from:
            return "night"
        if hour < self.afternoon_from:
            return "morning"
        if hour < self.evening_from:
            return "afternoon"
        return "evening"

    def observe(
        self,
        *,
        luminance: float | None = None,
        pen: str = "lost",
        hand: str = "lost",
        pointer_present: bool = False,
        face_present: bool = False,
        now: float | None = None,
        wall_hour: int | None = None,
    ) -> bool:
        """Feed one frame's worth of signals. Returns True if the snapshot changed."""
        if not self.enabled:
            return False
        now = time.monotonic() if now is None else now
        hour = datetime.now().hour if wall_hour is None else wall_hour
        if self._started is None:
            self._started = now

        changed = False
        if luminance is not None:
            changed |= self._lighting.observe(self._light_level(luminance), now)
        changed |= self._tracking.observe(self._track_level(pen, hand, pointer_present), now)
        # Reading with both hands down is not leaving: a face in view is somebody.
        changed |= self._presence.observe("present" if pointer_present or face_present else "away", now)
        if hour != self._hour:
            self._hour = hour
            changed = True

        # Session length changes constantly; publish it in **whole minutes** only,
        # so it cannot become a 30 Hz stream of "awareness" messages on its own.
        minutes = float(int((now - self._started) / 60.0))
        if minutes != self._snapshot.sessionMinutes:
            changed = True

        if changed:
            self._snapshot = Awareness(
                timeOfDay=self.time_of_day(hour),
                hour=hour,
                lighting=self._lighting.value,
                tracking=self._tracking.value,
                presence=self._presence.value,
                sessionMinutes=minutes,
            )
        return changed

    def snapshot(self) -> Awareness:
        return self._snapshot
