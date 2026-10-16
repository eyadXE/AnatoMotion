"""DH/NDH assignment (SPEC §7.1).

Hands have no identity across frames, so each detected hand is matched to a
short-lived track by nearest wrist. Each track keeps the last `window`
handedness labels, and its label is the majority vote, so a one-frame
label flip can't swap the hands. The NDH is the track whose label is the
opposite of the user's dominant hand. (M2 adds: the hand nearest the pen
bbox is the DH.)
"""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field

import numpy as np

from ..perception.hands import Handedness, HandObservation


@dataclass
class _Track:
    wrist: np.ndarray
    labels: deque[Handedness] = field(default_factory=deque)
    missed: int = 0

    def label(self) -> Handedness:
        return Counter(self.labels).most_common(1)[0][0]


class HandAssigner:
    def __init__(self, dominant: Handedness = "right", window: int = 10, max_jump: float = 0.25) -> None:
        self.dominant: Handedness = dominant
        self.window = window
        self.max_jump = max_jump  # max wrist travel per frame to keep a track (normalized)
        self._tracks: list[_Track] = []

    def assign(
        self, hands: list[HandObservation]
    ) -> tuple[HandObservation | None, HandObservation | None]:
        """Returns (dominant, non_dominant) observations; either may be None."""
        matched: list[tuple[HandObservation, _Track]] = []
        free = list(self._tracks)
        for obs in sorted(hands, key=lambda h: -h.score):
            wrist = obs.landmarks[0, :2]
            best = min(free, key=lambda tr: float(np.linalg.norm(tr.wrist - wrist)), default=None)
            if best is not None and float(np.linalg.norm(best.wrist - wrist)) <= self.max_jump:
                free.remove(best)
                track = best
            else:
                track = _Track(wrist=wrist)
                self._tracks.append(track)
            track.wrist = wrist
            track.missed = 0
            track.labels.append(obs.handedness)
            while len(track.labels) > self.window:
                track.labels.popleft()
            matched.append((obs, track))

        for track in free:
            track.missed += 1
        self._tracks = [t for t in self._tracks if t.missed <= 3]

        dh = ndh = None
        if len(matched) == 2:
            (a, ta), (b, tb) = matched
            la, lb = ta.label(), tb.label()
            if la == lb:  # both voted the same: the higher-voted hand keeps it, the other flips
                share_a = ta.labels.count(la) / len(ta.labels)
                share_b = tb.labels.count(lb) / len(tb.labels)
                if share_a >= share_b:
                    lb = "left" if la == "right" else "right"
                else:
                    la = "left" if lb == "right" else "right"
            dh, ndh = (a, b) if la == self.dominant else (b, a)
        elif len(matched) == 1:
            obs, track = matched[0]
            if track.label() == self.dominant:
                dh = obs
            else:
                ndh = obs
        return dh, ndh
