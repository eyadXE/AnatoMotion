"""DH/NDH assignment (SPEC §7.1).

Hands have no identity across frames, so each detected hand is matched to a
short-lived track by nearest wrist. Each track keeps the last `window`
handedness votes, and its label is the majority, so a one-frame flip can't
swap the hands. A vote is MediaPipe's handedness label, except when the pen
tip is seen: then the hand nearest the pen votes "dominant" and the other
"non-dominant" (the pen hand is the DH by definition). The NDH is the track
labelled opposite to the user's dominant hand.
"""

from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field

import numpy as np

from ..perception.hands import Handedness, HandObservation


@dataclass(eq=False)  # identity equality: fields hold numpy arrays, which can't be compared with ==
class _Track:
    wrist: np.ndarray
    labels: deque[Handedness] = field(default_factory=deque)
    missed: int = 0

    def label(self) -> Handedness:
        return Counter(self.labels).most_common(1)[0][0]


class HandAssigner:
    def __init__(
        self,
        dominant: Handedness = "right",
        window: int = 10,
        max_jump: float = 0.25,
        pen_gate: float = 0.15,
    ) -> None:
        self.dominant: Handedness = dominant
        self.window = window
        self.max_jump = max_jump  # max wrist travel per frame to keep a track (normalized)
        self.pen_gate = pen_gate  # max pen-tip distance from a hand's landmarks to claim it (normalized)
        self._tracks: list[_Track] = []

    @property
    def non_dominant(self) -> Handedness:
        return "left" if self.dominant == "right" else "right"

    def assign(
        self, hands: list[HandObservation], pen_tip: tuple[float, float] | None = None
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
            matched.append((obs, track))

        pen_hand = self._pen_hand([obs for obs, _ in matched], pen_tip)
        for obs, track in matched:
            if pen_hand is None:
                vote = obs.handedness
            else:
                vote = self.dominant if obs is pen_hand else self.non_dominant
            track.labels.append(vote)
            while len(track.labels) > self.window:
                track.labels.popleft()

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

    def _pen_hand(
        self, hands: list[HandObservation], pen_tip: tuple[float, float] | None
    ) -> HandObservation | None:
        if pen_tip is None or not hands:
            return None
        tip = np.array(pen_tip)
        dists = [float(np.min(np.linalg.norm(h.landmarks[:, :2] - tip, axis=1))) for h in hands]
        i = int(np.argmin(dists))
        return hands[i] if dists[i] <= self.pen_gate else None
