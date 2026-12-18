#!/usr/bin/env python3
"""Record real camera frames for training. Nothing is uploaded; nothing is committed.

    uv run python capture_frames.py negatives --seconds 40     # a room with no card in it
    uv run python capture_frames.py positives/heart --seconds 20

## Why this exists

The first version of the organ-card model was trained only on synthesised
photographs, and it called an **empty room** "heart" on 81 % of frames. That is
not a threshold that needed raising: the model had never seen a real camera
image, so a real one fell outside everything it knew and it answered with
whatever class had the most generic features.

Real frames of the room the app will actually be used in are the fix. A few
hundred of them, labelled `background`, teach the model what "no card" looks
like far better than any amount of synthetic gradient.

## Privacy

Frames are written to `training/<folder>/` as JPEGs and that folder is
**gitignored**. They stay on this machine. If anybody is in shot, that is a
photograph of them: delete the folder when you are done training, or capture an
empty room.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="where to write, under training/ (e.g. negatives)")
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--every", type=float, default=0.15, help="seconds between saved frames")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--show", action="store_true", help="open a preview window")
    args = ap.parse_args()

    out = ROOT / args.folder
    out.mkdir(parents=True, exist_ok=True)

    cam = cv2.VideoCapture(args.camera)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    if not cam.isOpened():
        raise SystemExit(f"no camera on index {args.camera}")

    # Let exposure settle: the first second of a webcam is usually black.
    for _ in range(15):
        cam.read()

    print(f"recording {args.seconds:.0f}s into {out} ...")
    saved, start, last = 0, time.monotonic(), 0.0
    while time.monotonic() - start < args.seconds:
        ok, frame = cam.read()
        if not ok:
            continue
        frame = cv2.flip(frame, 1)  # selfie view, like the service
        now = time.monotonic()
        if now - last >= args.every:
            last = now
            cv2.imwrite(str(out / f"{int(now*1000)}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 88])
            saved += 1
        if args.show:
            cv2.imshow("capturing - q to stop", frame)
            if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                break

    cam.release()
    cv2.destroyAllWindows()
    print(f"{saved} frames in {out}")


if __name__ == "__main__":
    main()
