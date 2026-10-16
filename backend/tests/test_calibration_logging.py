import json
import subprocess
import sys
from pathlib import Path

import pytest

from anatomotion_vision.config import load_config
from anatomotion_vision.interpretation.calibration import CornerCalibration, solve_box
from anatomotion_vision.interpretation.frame_source import IdleFrameSource
from anatomotion_vision.logging.session_log import SessionLog
from anatomotion_vision.transport.ws_server import VisionServer

ROOT = Path(__file__).resolve().parent.parent


def test_solve_box_maps_both_corners_exactly():
    box = solve_box((0.30, 0.25), (0.06, 0.20), (0.70, 0.75), (0.94, 0.84))
    assert box is not None
    x0, y0, x1, y1 = box
    to_screen = lambda x, y: ((x - x0) / (x1 - x0), (y - y0) / (y1 - y0))  # noqa: E731
    assert to_screen(0.30, 0.25) == pytest.approx((0.06, 0.20), abs=1e-3)
    assert to_screen(0.70, 0.75) == pytest.approx((0.94, 0.84), abs=1e-3)


def test_solve_box_rejects_degenerate_corners():
    assert solve_box((0.5, 0.5), (0.1, 0.1), (0.505, 0.6), (0.9, 0.9)) is None  # hand barely moved in x
    assert solve_box((0.3, 0.3), (0.5, 0.5), (0.7, 0.7), (0.55, 0.55)) is None  # targets too close


def test_calibration_persists_and_clears(tmp_path):
    cal = CornerCalibration(tmp_path / "cal.json")
    assert cal.load() is None
    cal.start()
    assert cal.add("tl", (0.3, 0.3), (0.1, 0.1)) is None
    box = cal.add("br", (0.7, 0.7), (0.9, 0.9))
    assert box is not None
    cal.save(box)
    assert cal.load() == box
    cal.clear()
    assert cal.load() is None


def test_session_log_appends_jsonl_with_safe_names(tmp_path):
    sl = SessionLog(tmp_path)
    assert sl.append("../../etc/passwd", [{"event": "select", "ts": 1.0}]) == 1
    files = list(tmp_path.glob("session-*.jsonl"))
    assert len(files) == 1 and files[0].parent == tmp_path
    assert json.loads(files[0].read_text())["event"] == "select"


@pytest.fixture
async def client(aiohttp_client, tmp_path):
    server = VisionServer(load_config(), IdleFrameSource(), SessionLog(tmp_path))
    c = await aiohttp_client(server.build_app())
    c.log_dir = tmp_path
    return c


async def test_server_routes_log_and_calibrate(client):
    async with client.ws_connect("/ws") as ws:
        await ws.receive_json(timeout=2)
        await ws.send_str(json.dumps({"v": 1, "type": "log", "sessionId": "abc", "events": [{"event": "screen_enter", "ts": 1}]}))
        await ws.send_str(json.dumps({"v": 1, "type": "calibrate", "action": "corner", "corner": "tl", "screen": {"x": 0.1, "y": 0.1}}))
        for _ in range(10):
            msg = await ws.receive_json(timeout=2)
            if msg["type"] == "calibration":
                break
        assert msg == {"v": 1, "type": "calibration", "step": "corners", "status": "fail", "detail": "no camera", "corner": "tl"}
    assert (client.log_dir / "session-abc.jsonl").exists()


def test_export_logs_csv(tmp_path):
    events = [
        {"ts": 0.0, "sessionId": "s1", "participantId": "P01", "mode": "pen_hand", "screen": "home", "event": "screen_enter"},
        {"ts": 2.0, "sessionId": "s1", "participantId": "P01", "mode": "pen_hand", "screen": "library", "event": "select", "method": "dwell"},
        {"ts": 5.0, "sessionId": "s1", "participantId": "P01", "mode": "pen_hand", "screen": "viewer", "event": "select", "method": "pinch_tap"},
        {"ts": 6.0, "sessionId": "s1", "participantId": "P01", "mode": "pen_hand", "screen": "viewer", "event": "tracking_lost", "which": "pen", "durationMs": 1500},
    ]
    (tmp_path / "session-s1.jsonl").write_text("\n".join(json.dumps(e) for e in events))
    out = subprocess.run([sys.executable, str(ROOT / "tools/export_logs.py"), str(tmp_path)], capture_output=True, text=True, check=True).stdout
    header, row = out.strip().splitlines()
    rec = dict(zip(header.split(","), row.split(",")))
    assert rec["participant"] == "P01" and rec["select_dwell"] == "1" and rec["select_pinch_tap"] == "1"
    assert rec["tracking_lost_s"] == "1.5" and rec["time_home_s"] == "2.0"
