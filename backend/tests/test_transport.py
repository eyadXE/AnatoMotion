import json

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
