"""Record raw hand landmarks from the webcam to .jsonl for replay and tests.

    uv run python tools/record_session.py out.jsonl --seconds 5 \
        --expect palm_hold:end --note "open palm held still"

Stop the vision service first (only one process can own the camera).
Copy good recordings to tests/fixtures/recorded/ and they become tests.
Each frame stores hand landmarks and color-tip pen candidates, never images.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from anatomotion_vision.capture.camera import Camera
from anatomotion_vision.config import load_config
from anatomotion_vision.interpretation.replay import observation_to_json, pen_to_json
from anatomotion_vision.perception.hands import HandTracker
from anatomotion_vision.perception.pen.color_tip import ColorTipConfig, ColorTipDetector

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--seconds", type=float, default=5.0)
    ap.add_argument("--countdown", type=float, default=3.0)
    ap.add_argument("--dominant", choices=["left", "right"], default="right")
    ap.add_argument("--expect", nargs="*", default=None, help="name:phase, e.g. pinch_tap:end")
    ap.add_argument("--phases", nargs="*", default=None, help="phases --expect counts (default: end)")
    ap.add_argument("--gestures", nargs="*", default=None, help="only count these gestures")
    ap.add_argument("--note", default="")
    ap.add_argument("--config", type=Path)
    args = ap.parse_args()

    cfg = load_config(args.config)
    cam = Camera(cfg["camera"])
    tracker = HandTracker(ROOT / cfg["hands"]["model"], cfg["hands"])
    pen = ColorTipDetector(ColorTipConfig.from_config(cfg.get("pen", {}).get("color_tip", {})))
    cam.start()
    try:
        if cam.wait_newer(0, timeout=5.0) is None:
            print("no camera frames", file=sys.stderr)
            return 1
        for i in range(int(args.countdown), 0, -1):
            print(f"recording in {i}…", flush=True)
            time.sleep(1)
        print("RECORDING", flush=True)

        header = {
            "type": "header",
            "v": 1,
            "aspect": cfg["camera"]["width"] / cfg["camera"]["height"],
            "dominantHand": args.dominant,
            "bindings": None,
            "note": args.note,
        }
        if args.expect is not None:
            header["expect"] = [e.split(":", 1) for e in args.expect]
        if args.phases is not None:
            header["phases"] = args.phases
        if args.gestures is not None:
            header["gestures"] = args.gestures

        n = 0
        seq = 0
        end = time.monotonic() + args.seconds
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("w") as fh:
            fh.write(json.dumps(header) + "\n")
            while time.monotonic() < end:
                frame = cam.wait_newer(seq, timeout=1.0)
                if frame is None:
                    continue
                seq = frame.seq
                hands = tracker.detect(frame.image, frame.t_capture)
                rec = {
                    "t": round(frame.t_capture, 4),
                    "hands": [observation_to_json(h) for h in hands],
                    "pen": [pen_to_json(p) for p in pen.detect(frame.image)],
                }
                fh.write(json.dumps(rec) + "\n")
                n += 1
        print(f"saved {n} frames ({n / args.seconds:.1f} fps) to {args.out}")
    finally:
        cam.stop()
        tracker.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
