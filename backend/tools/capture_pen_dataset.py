#!/usr/bin/env python
"""Capture photos of your pen for the YOLO dataset (Phase IV item 4).

Public pen datasets cover other people's cameras and rooms; a couple of hundred
frames from *your* webcam, in *your* light, is what makes the detector reliable
where it will actually be used.

    cd backend
    uv run python tools/capture_pen_dataset.py --out datasets/pen/raw --count 150

Keys: SPACE saves the current frame, A toggles auto-capture (one every 0.6 s),
Q or Esc quits. The preview shows how many frames you have and reminds you what
to vary.

**Vary these, or the model learns your desk instead of your pen:**

* two or three different pens, held in both hands;
* 40 cm to 100 cm from the camera;
* lamp light and daylight, and one deliberately dim set;
* the pen partly hidden by fingers, and at a steep angle;
* a cluttered desk behind it, and the pen moving (motion blur is real input).

Then label them. The quickest route is Roboflow: upload this folder, draw a box
round the pen in each frame, merge in a public "pen" dataset, and export in
**YOLOv8** format. `tools/train_pen.py` takes it from there.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import cv2

HINTS = [
    "hold it closer, then further away",
    "turn the lamp down for a few frames",
    "let some fingers cover part of the pen",
    "try the other hand",
    "hold it at a steep angle",
    "move it while the shutter is open (motion blur)",
    "put some clutter behind it",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=Path("datasets/pen/raw"))
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--count", type=int, default=150, help="target number of frames")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--interval", type=float, default=0.6, help="seconds between auto captures")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    saved = len(list(args.out.glob("*.jpg")))

    cap = cv2.VideoCapture(args.camera)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, args.width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, args.height)
    if not cap.isOpened():
        raise SystemExit(f"could not open camera {args.camera}")

    auto = False
    next_auto = 0.0
    print(f"saving to {args.out.resolve()} (already have {saved})")
    print("SPACE save · A auto · Q quit")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("camera read failed")
                break

            now = time.monotonic()
            take = False
            key = cv2.waitKey(1) & 0xFF
            if key in (ord("q"), 27):
                break
            if key == ord(" "):
                take = True
            if key in (ord("a"), ord("A")):
                auto = not auto
                next_auto = now
            if auto and now >= next_auto:
                take = True
                next_auto = now + args.interval

            if take:
                saved += 1
                path = args.out / f"pen_{int(time.time() * 1000)}.jpg"
                cv2.imwrite(str(path), frame, [cv2.IMWRITE_JPEG_QUALITY, 92])

            shown = frame.copy()
            hint = HINTS[(saved // 20) % len(HINTS)]
            bar = f"{saved}/{args.count}   {'AUTO' if auto else 'manual'}   next: {hint}"
            cv2.rectangle(shown, (0, 0), (shown.shape[1], 46), (18, 24, 38), -1)
            cv2.putText(shown, bar, (14, 31), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (235, 240, 255), 2)
            if take:
                cv2.rectangle(shown, (0, 0), (shown.shape[1] - 1, shown.shape[0] - 1), (45, 212, 191), 8)
            cv2.imshow("capture pen dataset - SPACE save, A auto, Q quit", shown)

            if saved >= args.count and not auto:
                print(f"reached {saved} frames")
    finally:
        cap.release()
        cv2.destroyAllWindows()
    print(f"{saved} frames in {args.out.resolve()}")


if __name__ == "__main__":
    main()
