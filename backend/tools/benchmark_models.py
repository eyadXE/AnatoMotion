#!/usr/bin/env python3
"""How long does each neural network take on one camera frame?

    uv run python tools/benchmark_models.py --image photo_with_a_face_and_a_hand.jpg

Runs on the CPU, like the service. Uses the same classes and the same configuration as
the live pipeline, so the numbers include pre- and post-processing. A model that found
nothing in the picture is reported as such, because it then skipped part of its work.
"""

from __future__ import annotations

import argparse
import statistics
import time
from pathlib import Path

import cv2
import numpy as np

from anatomotion_vision.config import load_config
from anatomotion_vision.perception.cards.detector import CardDetector, CardDetectorConfig
from anatomotion_vision.perception.cards.quad import QuadConfig
from anatomotion_vision.perception.face.identify import FaceIdentifier
from anatomotion_vision.perception.face.landmarks import FaceTracker
from anatomotion_vision.perception.hands import HandTracker

ROOT = Path(__file__).resolve().parents[1]
CARD = ROOT.parent / "training" / "cards" / "heart.png"


def measure(name, run, repeats, warm_up=10):
    times, found = [], None
    for i in range(repeats + warm_up):
        start = time.perf_counter()
        found = run(i)
        if i >= warm_up:
            times.append(1000 * (time.perf_counter() - start))
    p95 = statistics.quantiles(times, n=20)[-1]
    note = "" if found else "  (found nothing)"
    print(f"{name:34s} {statistics.median(times):7.1f} ms   p95 {p95:7.1f} ms{note}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--image", type=Path, required=True)
    ap.add_argument("--repeats", type=int, default=100)
    args = ap.parse_args()

    config = load_config()
    size = (config["camera"]["width"], config["camera"]["height"])
    image = cv2.imread(str(args.image))
    if image is None:
        raise SystemExit(f"cannot read {args.image}")
    scale = min(size[0] / image.shape[1], size[1] / image.shape[0])
    small = cv2.resize(image, None, fx=scale, fy=scale)
    pad_y, pad_x = size[1] - small.shape[0], size[0] - small.shape[1]
    frame = cv2.copyMakeBorder(small, pad_y // 2, pad_y - pad_y // 2, pad_x // 2, pad_x - pad_x // 2,
                               cv2.BORDER_CONSTANT, value=(120, 120, 120))
    card = cv2.imread(str(CARD))
    height = size[1] // 2
    card = cv2.resize(card, (card.shape[1] * height // card.shape[0], height))
    with_card = np.full_like(frame, 120)
    with_card[20:20 + height, 20:20 + card.shape[1]] = card

    face, cards = config["face"], config["cards"]
    hands = HandTracker(ROOT / config["hands"]["model"], config["hands"])
    landmarks = FaceTracker(ROOT / face["landmark_model"], face)
    identity = FaceIdentifier(ROOT / face["detector_model"], ROOT / face["recognizer_model"], face["identify"])
    detector = CardDetector(CardDetectorConfig.from_config(cards), root=ROOT, quad=QuadConfig.from_config(cards["quad"]))

    print(f"{size[0]}x{size[1]} frame, CPU, median of {args.repeats} runs\n")
    clock = time.monotonic()  # the trackers expect timestamps that increase
    measure("Organ card: CNN only", lambda _: detector.predict(with_card, verify=False), args.repeats)
    measure("Organ card: CNN + geometric gate", lambda _: detector.predict(with_card), args.repeats)
    measure("Hand landmarks", lambda i: hands.detect(frame, clock + i / 30), args.repeats)
    measure("Face landmarks + 52 blendshapes", lambda i: landmarks.detect(frame, clock + i / 10), args.repeats)
    measure("Face detection + embedding", lambda _: identity.embed(frame), args.repeats)


if __name__ == "__main__":
    main()
