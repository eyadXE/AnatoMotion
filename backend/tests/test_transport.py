import json
import time

import pytest

from anatomotion_vision.config import load_config
from anatomotion_vision.interpretation.frame_source import IdleFrameSource
from anatomotion_vision.transport import protocol
from anatomotion_vision.transport.ws_server import VisionServer


@pytest.fixture
def server():
    return VisionServer(load_config(), IdleFrameSource())


@pytest.fixture
async def client(aiohttp_client, server):
    return await aiohttp_client(server.build_app())


async def test_health_ok(client):
    resp = await client.get("/health")
    assert resp.status == 200
    body = await resp.json()
    assert body["ok"] is True
    assert body["v"] == 1
    assert body["camera"] in ("ok", "missing")


async def test_health_cors_only_for_local_origins(client):
    local = await client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert local.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"
    remote = await client.get("/health", headers={"Origin": "https://evil.example"})
    assert "Access-Control-Allow-Origin" not in remote.headers


async def test_ws_sends_status_then_frames(client):
    async with client.ws_connect("/ws") as ws:
        status = await ws.receive_json(timeout=2)
        assert status["v"] == 1 and status["type"] == "status"
        assert set(status["models"]) == {"hands", "pen"}

        frame = await ws.receive_json(timeout=2)
        assert frame["v"] == 1 and frame["type"] == "frame"
        assert frame["pointer"] is None
        assert set(frame["tracking"]) == {"pen", "hand", "fps", "latencyMs"}
        assert set(frame["rotateDelta"]) == {"dx", "dy"}


async def test_ws_rejects_foreign_origin(client):
    resp = await client.get(
        "/ws",
        headers={
            "Origin": "https://evil.example",
            "Upgrade": "websocket",
            "Connection": "Upgrade",
            "Sec-WebSocket-Version": "13",
            "Sec-WebSocket-Key": "dGhlIHNhbXBsZSBub25jZQ==",
        },
    )
    assert resp.status == 403


async def test_ws_stores_context_and_settings(client, server):
    async with client.ws_connect("/ws") as ws:
        await ws.receive_json(timeout=2)
        await ws.send_str(json.dumps({"v": 1, "type": "context", "screen": "viewer",
                                      "activeBindings": ["grab", "pinch_tap"]}))
        await ws.send_str(json.dumps({"v": 1, "type": "settings", "dominantHand": "left"}))
        await ws.send_str("not json")  # ignored, connection stays open
        await ws.receive_json(timeout=2)  # let the server process the messages
        await ws.receive_json(timeout=2)
    assert server.screen == "viewer"
    assert server.active_bindings == ["grab", "pinch_tap"]
    assert server.settings == {"dominantHand": "left"}


@pytest.mark.parametrize("raw", ['{"v":2,"type":"settings"}', '{"v":1,"type":"nope"}', "[]", "{"])
def test_parse_rejects_invalid(raw):
    with pytest.raises(protocol.ProtocolError):
        protocol.parse_client_message(raw)


# ---- the beacon log endpoint (Phase IV item 2) --------------------------------


async def test_logs_posted_as_a_beacon_are_written(aiohttp_client, tmp_path):
    """The last batch of a session arrives by HTTP, not the WebSocket.

    A page that is closing cannot be relied on to flush a socket, and in an
    experiment that times routes the event most likely to be lost is the one
    saying the route finished.
    """
    from anatomotion_vision.logging.session_log import SessionLog

    server = VisionServer(load_config(), IdleFrameSource(), SessionLog(tmp_path))
    client = await aiohttp_client(server.build_app())

    body = json.dumps(
        {
            "v": 1,
            "type": "log",
            "sessionId": "test-session",
            "events": [{"event": "route_open", "method": "gesture", "module": "heart", "ms": 2500}],
        }
    )
    resp = await client.post(
        "/api/logs",
        data=body,
        headers={"Content-Type": "text/plain", "Origin": "http://127.0.0.1:5173"},
    )
    assert resp.status == 200
    assert (await resp.json())["written"] == 1

    written = (tmp_path / "session-test-session.jsonl").read_text()
    assert "route_open" in written and "2500" in written


async def test_a_foreign_page_cannot_write_to_the_log(aiohttp_client, tmp_path):
    from anatomotion_vision.logging.session_log import SessionLog

    server = VisionServer(load_config(), IdleFrameSource(), SessionLog(tmp_path))
    client = await aiohttp_client(server.build_app())
    resp = await client.post(
        "/api/logs", data="{}", headers={"Content-Type": "text/plain", "Origin": "https://evil.example"}
    )
    assert resp.status == 403
    assert list(tmp_path.glob("*.jsonl")) == []


async def test_a_malformed_beacon_is_refused_without_fuss(aiohttp_client, tmp_path):
    from anatomotion_vision.logging.session_log import SessionLog

    server = VisionServer(load_config(), IdleFrameSource(), SessionLog(tmp_path))
    client = await aiohttp_client(server.build_app())
    resp = await client.post(
        "/api/logs", data="not json", headers={"Content-Type": "text/plain", "Origin": "http://localhost:5173"}
    )
    assert resp.status == 400


class _NobodyThere(IdleFrameSource):
    """A camera with an empty chair in front of it: the face state never changes."""

    def face_state(self):
        return {"present": False, "expression": "engaged", "confidence": 0.0, "perclos": 0.0,
                "gaze": None, "gazeCalibrated": True}


async def test_an_empty_chair_keeps_being_reported(aiohttp_client):
    """The quiz times an absence from these messages. Sending only *changes*
    meant one message and then silence, so it never noticed anybody leave."""
    client = await aiohttp_client(VisionServer(load_config(), _NobodyThere()).build_app())
    async with client.ws_connect("/ws") as ws:
        faces = 0
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            msg = await ws.receive_json(timeout=2)
            faces += msg["type"] == "face"
    assert faces >= 5


def test_an_action_says_whether_it_was_accepted():
    from anatomotion_vision.interpretation.actions.strokes import ActionEvent

    assert protocol.action_message(ActionEvent("circle", "pen", 0.91, 1.0))["accepted"] is True
    assert protocol.action_message(ActionEvent("circle", "pen", 0.7, 1.0, False))["accepted"] is False
