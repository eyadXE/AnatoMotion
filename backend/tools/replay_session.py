"""Feed a recorded session through L2 and print the gesture events.

    uv run python tools/replay_session.py recordings/pinch.jsonl [--all-phases]

Exits 1 if the header has an `expect` list and replay doesn't match it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from anatomotion_vision.config import load_config
from anatomotion_vision.interpretation.replay import load_session, replay


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("session", type=Path)
    ap.add_argument("--config", type=Path)
    ap.add_argument("--all-phases", action="store_true", help="also print start/progress/cancel")
    args = ap.parse_args()

    session = load_session(args.session)
    result = replay(session, load_config(args.config))
    t0 = session.frames[0][0] if session.frames else 0.0
    srcs = [s.pointer.src if s.pointer else "none" for s in result.steps]
    for e in result.events:
        if args.all_phases or e.phase == "end":
            prog = f" {e.progress:.2f}" if e.progress is not None else ""
            print(f"{e.ts - t0:7.3f}s  {e.name:<12} {e.phase}{prog}")
    c = result.continuous
    print(f"frames={len(session.frames)}  zoom={c.zoom:+.3f}  rotate=({c.rotate_dx:+.3f}, "
          f"{c.rotate_dy:+.3f})  scroll={c.scroll:+.3f}")
    print("pointer: " + ", ".join(f"{k}={srcs.count(k)}" for k in ("pen", "finger", "none")))

    expect = session.header.get("expect")
    if expect is not None:
        if not result.matches(session.header):
            got = result.fired(session.header.get("phases", ["end"]), session.header.get("gestures"))
            print(f"MISMATCH: expected {[tuple(x) for x in expect]}, got {got}")
            return 1
        print("matches expect")
    return 0


if __name__ == "__main__":
    sys.exit(main())
