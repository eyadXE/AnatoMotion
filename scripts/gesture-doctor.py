#!/usr/bin/env python3
"""Live read-out of what the vision service sees. Use it to prove a gesture works.

    scripts/dev.sh                 # in one terminal
    uv run --project backend python scripts/gesture-doctor.py   # in another

It opens the camera, turns on every gesture and every stroke, and prints one
line per camera frame plus one line per gesture event. If a gesture does not
fire, this says which part of the chain is missing: no hand, the wrong shape,
or a shape the machine saw but did not accept.

    HAND ok   POSE open     PEN lost  fps 30.1  |  extended ####  pump idle
    >>> palm_hold  start
    >>> palm_hold  end        <- the menu would have opened here
"""

from __future__ import annotations

import asyncio
import json
import sys

import aiohttp

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1:8765"
GESTURES = ["pinch_tap", "pinch_hold", "grab", "palm_hold", "thumbs_up", "swipe_right", "hand_pump"]
STROKES = ["circle", "check", "cross", "question", "sweep_right", "sweep_left"]

POSE_NOTE = {
    "open": "open palm      -> palm_hold (menu), swipe_right (back), start of a pump",
    "fist": "fist           -> grab (rotate), middle of a pump",
    "pinch": "pinch          -> pinch_tap / pinch_hold",
    "thumbs_up": "thumbs-up      -> thumbs_up (confirm)",
    "other": "no clear shape -> nothing will fire",
}


async def main() -> None:
    async with aiohttp.ClientSession() as http:
        try:
            async with http.post(f"http://{HOST}/api/session/start") as r:
                print(f"camera session: {r.status}")
        except aiohttp.ClientError as exc:
            print(f"cannot reach the service at {HOST}: {exc}")
            print("start it first:  scripts/dev.sh")
            return

        async with http.ws_connect(f"http://{HOST}/ws") as ws:
            await ws.send_json(
                {
                    "v": 1,
                    "type": "context",
                    "screen": "doctor",
                    "activeBindings": GESTURES,
                    "activeStrokes": STROKES,
                }
            )
            print("every gesture is now armed. Try them. Ctrl-C to stop.\n")
            seen: dict[str, int] = {}
            last_pose = ""
            async for msg in ws:
                if msg.type is not aiohttp.WSMsgType.TEXT:
                    continue
                data = json.loads(msg.data)
                kind = data.get("type")

                if kind == "frame":
                    ndh = data.get("ndh") or {}
                    tr = data.get("tracking") or {}
                    pose = ndh.get("pose", "?")
                    line = (
                        f"HAND {tr.get('hand','?'):<5} POSE {pose:<10}"
                        f" PEN {tr.get('pen','?'):<5} fps {tr.get('fps',0):>5}"
                        f"  conf {ndh.get('conf',0):.2f}"
                    )
                    print(f"\r{line}   ", end="", flush=True)
                    if pose != last_pose:
                        last_pose = pose
                        print(f"\n    {POSE_NOTE.get(pose, pose)}")
                elif kind == "gesture":
                    name, phase = data.get("name"), data.get("phase")
                    if phase in ("start", "end", "cancel"):
                        seen[name] = seen.get(name, 0) + (1 if phase == "end" else 0)
                        mark = "  <- THIS ONE FIRED" if phase == "end" else ""
                        print(f"\n>>> {name:<12} {phase}{mark}")
                elif kind == "action":
                    print(f"\n>>> stroke {data.get('name')} (drawn with the {data.get('source')})")
                elif kind == "status":
                    print(f"\nservice: camera={data.get('camera')} models={data.get('models')}")

            print("\n\nfired at least once:", ", ".join(k for k, v in seen.items() if v) or "nothing")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print()
