"""Recognise an organ card held up to the camera, and say where it is.

The network is ours: a 214 000-parameter CNN trained from scratch on a
synthesised set of photographs of the six cards (see ``training/``). It is
exported to ONNX and run here through ``cv2.dnn``, the same runtime the YOLO pen
detector uses, so recognising a card adds **no new dependency at all** to the
service.

## What one frame costs

One forward pass on a 112 x 112 crop of the frame - about 25 million multiply
-adds, which is under a millisecond on a laptop CPU. That is cheap enough to run
in the camera loop, but it is still work with no purpose most of the time, so
the detector only runs when a screen has asked for it (the student's start
menu), and no more often than ``every_s``.

## Why the classifier is never believed on its own

Trained on synthesised photographs, this network called an **empty room
"heart" on 81 % of frames**. Raising the threshold would not have fixed that -
it is what a model does when the input is unlike anything it was trained on.
Two things fixed it, and both are needed:

1. **Real camera frames in the training set** as the background class
   (``training/capture_frames.py``), so "no card" means something to the model.
2. **A geometric gate.** A classification is only counted when
   :func:`~.quad.find_card_quad` finds an actual convex quadrilateral of the
   right colour in the picture. A room does not contain one; a card always
   does. Those same four corners are what the AR view uses for its pose, so the
   check pays for itself twice.

## Why a card must still be seen several times

Even then, a single confident frame is not enough to open a module. The cost of
a false positive here is high and strange: the app would walk a student into a
lesson nobody asked for, mid-sentence. ``hits`` consecutive frames agreeing on
the same organ costs about a third of a second.

And after it fires, the detector will not fire again until it has seen a frame
with **no** card in it. Holding the card up continuously used to re-open the
module every ``refractory_s``, which is how a student ends up in a loop they
cannot get out of: put it down, show it again.

## What it deliberately does not do

No tracking, no multi-card handling, no sliding window. The card is held up on
purpose, to fill a good part of the frame, and the moment it is recognised the
app leaves this screen. Anything more would be machinery for a situation the
interaction does not have.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .quad import QuadConfig, find_card_quad

log = logging.getLogger(__name__)

#: Must match `training/model.py`. The service reads BGR frames and the dataset
#: was built in BGR, so there is no channel swap anywhere in the path.
INPUT_SIZE = 112
MEAN = 127.5
SCALE = 1.0 / 127.5

#: Class order is the export's, not a configuration: changing it would silently
#: relabel every prediction.
ORGANS = ("heart", "brain", "lungs", "liver", "kidney", "arm")
BACKGROUND = len(ORGANS)


@dataclass(frozen=True)
class CardDetection:
    """One recognised card."""

    organ: str
    conf: float
    #: Centre and size in fractions of the frame, as the model predicts them.
    box: tuple[float, float, float, float]
    #: The card's four corners in frame pixels, clockwise from the top-left,
    #: when the geometric gate found them. `None` means the classifier said
    #: this but the picture does not actually contain a card.
    quad: Any | None = None


@dataclass(frozen=True)
class CardDetectorConfig:
    model: str = "models/organ_cards.onnx"
    #: Minimum softmax probability for the winning organ.
    conf: float = 0.80
    #: Consecutive agreeing frames before a card counts as held up.
    hits: int = 4
    #: One frame may miss without starting the count again (a blink of blur).
    misses: int = 2
    #: Seconds between inferences: the card is not going anywhere.
    every_s: float = 0.08
    #: Nothing fires again inside this, so one card is not read as two.
    refractory_s: float = 3.0
    #: A card smaller than this fraction of the frame width is too far away to
    #: be a deliberate "look at this" - and too small to be read reliably.
    min_width: float = 0.10
    #: Require the geometric gate. Off is only for testing the classifier alone.
    require_quad: bool = True

    @classmethod
    def from_config(cls, cfg: dict[str, Any]) -> CardDetectorConfig:
        known = {k: v for k, v in cfg.items() if k in cls.__dataclass_fields__}
        return cls(**known)


def softmax(x: np.ndarray) -> np.ndarray:
    shifted = x - x.max()
    exp = np.exp(shifted)
    return exp / exp.sum()


class CardDetector:
    """Loads the ONNX once and answers "is a card being held up?" per frame."""

    def __init__(
        self, cfg: CardDetectorConfig, root: Path | None = None, quad: QuadConfig | None = None
    ) -> None:
        self.cfg = cfg
        self.quad_cfg = quad or QuadConfig()
        self.net: Any = None
        self._seen_empty = True
        self._streak = 0
        self._missed = 0
        self._organ: str | None = None
        self._last_at = -math.inf
        self._last_fire = -math.inf
        self._last: CardDetection | None = None

        path = Path(cfg.model)
        if root is not None and not path.is_absolute():
            path = root / path
        if not path.exists():
            # Not an error: the service runs perfectly well without the object
            # route, which is the point of having two routes to compare.
            log.info("organ-card model not found at %s - the object route is off", path)
            return
        try:
            self.net = cv2.dnn.readNetFromONNX(str(path))
            log.info("organ-card detector loaded from %s", path)
        except cv2.error as exc:  # pragma: no cover - depends on the build
            log.warning("could not load the organ-card model: %s", exc)
            self.net = None

    @property
    def ready(self) -> bool:
        return self.net is not None

    def reset(self) -> None:
        self._streak = 0
        self._missed = 0
        self._organ = None
        self._last = None

    def rearm(self) -> None:
        """Allow the next card to fire without waiting to see an empty frame.

        Used when a screen starts watching: whatever happened on the last
        screen is not this screen's business.
        """
        self._seen_empty = True
        self.reset()

    # ---- one frame ------------------------------------------------------------

    def predict(self, bgr: np.ndarray, verify: bool | None = None) -> CardDetection | None:
        """Run the network once, and check the picture backs up what it said.

        `verify` overrides the configured gate; tests use it to look at the
        classifier on its own.
        """
        if self.net is None:
            return None
        blob = cv2.dnn.blobFromImage(
            bgr, SCALE, (INPUT_SIZE, INPUT_SIZE), (MEAN, MEAN, MEAN), swapRB=False, crop=False
        )
        self.net.setInput(blob)
        logits, box = self.net.forward(["logits", "box"])
        probs = softmax(np.asarray(logits, dtype=np.float64).reshape(-1))
        index = int(np.argmax(probs))
        if index == BACKGROUND:
            return None
        cx, cy, w, h = (float(v) for v in np.asarray(box, dtype=np.float64).reshape(-1))
        organ = ORGANS[index]
        found = CardDetection(organ, float(probs[index]), (cx, cy, w, h))
        if verify is None:
            verify = self.cfg.require_quad
        if not verify:
            return found
        corners = find_card_quad(bgr, found.box, organ, self.quad_cfg)
        if corners is None:
            return None  # the classifier said card; the picture says room
        return CardDetection(organ, found.conf, found.box, corners)

    def update(self, bgr: np.ndarray | None, now: float) -> CardDetection | None:
        """Feed one camera frame. Returns a detection **only** when it should act.

        The return is the event, not the state: it is non-None on the single
        frame where the card has been seen enough times to be believed.
        """
        if self.net is None or bgr is None:
            self.reset()
            return None
        if now - self._last_at < self.cfg.every_s:
            return None
        self._last_at = now

        found = self.predict(bgr)
        if found is not None and (found.conf < self.cfg.conf or found.box[2] < self.cfg.min_width):
            found = None

        if found is None:
            # A frame with no card in it is what re-arms the detector after it
            # has fired. Without this, holding a card up re-opens the module
            # every refractory window - a loop a student cannot escape.
            self._seen_empty = True

        if found is None or (self._organ is not None and found.organ != self._organ):
            # A different card, or none: tolerate a miss before giving up, but a
            # genuine switch between cards starts the new one's count at once.
            self._missed += 1
            if found is not None:
                self._organ, self._streak, self._missed = found.organ, 1, 0
                self._last = found
            elif self._missed > self.cfg.misses:
                self.reset()
            return None

        self._organ = found.organ
        self._last = found
        self._missed = 0
        self._streak += 1
        if self._streak < self.cfg.hits:
            return None
        if now - self._last_fire < self.cfg.refractory_s or not self._seen_empty:
            return None
        self._last_fire = now
        self._seen_empty = False
        self.reset()
        return found

    @property
    def pending(self) -> tuple[str | None, float]:
        """What it is leaning towards and how far through, for a progress hint."""
        if self._organ is None:
            return None, 0.0
        return self._organ, min(1.0, self._streak / max(1, self.cfg.hits))
