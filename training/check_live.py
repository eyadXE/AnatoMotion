#!/usr/bin/env python3
"""Point the webcam at a real card and see what the network actually says.

    uv run python check_live.py            # q or Esc to quit

The held-out set cannot answer the question that matters. It came out of the
same generator as the training set, so 99 % on it means "the model learned the
generator", not "the model will work in the room". This is the test that can
fail: a real camera, a real phone screen, real light.

It draws the predicted box and the full probability bar, so a wrong answer is
legible rather than just wrong - whether it is confusing two cards or simply
not seeing one is a different problem each time.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "backend"))

from anatomotion_vision.perception.cards import (  # noqa: E402
    ORGANS,
    CardDetector,
    CardDetectorConfig,
)

MODEL = ROOT / "out" / "organ_cards.onnx"


def main() -> None:
    if not MODEL.exists():
        raise SystemExit(f"{MODEL} is missing - train first (train.py or the notebook).")
    detector = CardDetector(CardDetectorConfig(model=str(MODEL), every_s=0.0))
    if not detector.ready:
        raise SystemExit("OpenCV could not load the ONNX.")

    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        raise SystemExit("no camera on index 0")
    print("hold a card up. q or Esc to quit.")

    while True:
        ok, frame = camera.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)  # selfie view, like the service
        h, w = frame.shape[:2]

        found = detector.predict(frame)
        if found is not None:
            cx, cy, bw, bh = found.box
            x0, y0 = int((cx - bw / 2) * w), int((cy - bh / 2) * h)
            x1, y1 = int((cx + bw / 2) * w), int((cy + bh / 2) * h)
            colour = (0, 220, 0) if found.conf >= 0.8 else (0, 190, 220)
            cv2.rectangle(frame, (x0, y0), (x1, y1), colour, 3)
            cv2.putText(
                frame,
                f"{found.organ} {found.conf:.2f}",
                (x0, max(24, y0 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                colour,
                2,
            )
        else:
            cv2.putText(frame, "background", (16, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (160, 160, 160), 2)

        # the whole distribution, so a near-miss is visible rather than hidden
        blob = cv2.dnn.blobFromImage(frame, 1 / 127.5, (112, 112), (127.5,) * 3, swapRB=False)
        detector.net.setInput(blob)
        logits = np.asarray(detector.net.forward(["logits", "box"])[0]).reshape(-1)
        probs = np.exp(logits - logits.max())
        probs /= probs.sum()
        for i, name in enumerate([*ORGANS, "background"]):
            y = h - 20 - i * 22
            cv2.rectangle(frame, (16, y - 12), (16 + int(probs[i] * 220), y + 4), (90, 90, 200), -1)
            cv2.putText(frame, f"{name} {probs[i]:.2f}", (246, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230,) * 3, 1)

        cv2.imshow("organ cards - live check", frame)
        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
            break

    camera.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
