"""Summarize interaction logs to CSV for the Phase III/IV analysis (SPEC §10).

    uv run python tools/export_logs.py [logs/] [-o summary.csv]

One row per session: participant, mode, duration, time per screen, select
counts by method, cancels, errors, tracking-loss time and count.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

SCREENS = ["home", "library", "viewer", "tutorial", "settings", "about", "calibration"]


def summarize(path: Path) -> dict[str, object]:
    events = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if not events:
        return {}
    events.sort(key=lambda e: e.get("ts", 0))
    screen_time: dict[str, float] = defaultdict(float)
    for a, b in zip(events, events[1:]):
        screen_time[a.get("screen", "?")] += max(0.0, b["ts"] - a["ts"])
    methods = Counter(e.get("method") for e in events if e.get("event") == "select")
    lost = [e for e in events if e.get("event") == "tracking_lost"]
    row: dict[str, object] = {
        "session": events[0].get("sessionId"),
        "participant": next((e["participantId"] for e in events if e.get("participantId")), ""),
        "mode": Counter(e.get("mode") for e in events).most_common(1)[0][0],
        "duration_s": round(events[-1]["ts"] - events[0]["ts"], 1),
        "selects": sum(methods.values()),
        "select_dwell": methods.get("dwell", 0),
        "select_pinch_tap": methods.get("pinch_tap", 0),
        "select_thumbs_up": methods.get("thumbs_up", 0),
        "part_selects": sum(1 for e in events if e.get("event") == "part_select" and e.get("part")),
        "cancels": sum(1 for e in events if e.get("event") == "cancel"),
        "errors": sum(1 for e in events if e.get("event") == "error"),
        "tracking_lost_count": len(lost),
        "tracking_lost_s": round(sum(e.get("durationMs", 0) for e in lost) / 1000, 1),
    }
    for s in SCREENS:
        row[f"time_{s}_s"] = round(screen_time.get(s, 0.0), 1)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="?", type=Path, default=Path(__file__).resolve().parent.parent / "logs")
    ap.add_argument("-o", "--out", type=Path)
    args = ap.parse_args()
    rows = [r for p in sorted(args.logs.glob("session-*.jsonl")) if (r := summarize(p))]
    if not rows:
        print(f"no session logs in {args.logs}", file=sys.stderr)
        return 1
    out = args.out.open("w", newline="") if args.out else sys.stdout
    w = csv.DictWriter(out, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
    if args.out:
        out.close()
        print(f"wrote {len(rows)} sessions to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
