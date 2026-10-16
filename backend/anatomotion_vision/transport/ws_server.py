"""L3 transport: WebSocket `/ws`, `/health` JSON and `/preview` MJPEG (SPEC §6.2).

One aiohttp app serves all three on the same port. The server pushes a
`frame` message to every client at `protocol.frame_hz`, sends `status` on
connect, and keeps the latest `settings`/`context` sent by the frontend.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any
from urllib.parse import urlsplit

from aiohttp import WSMsgType, web

from ..interpretation.frame_source import FrameSource
from . import protocol

log = logging.getLogger(__name__)

ALLOWED_ORIGIN_HOSTS = frozenset({"localhost", "127.0.0.1", "[::1]", "::1"})


def _origin_allowed(origin: str | None) -> bool:
    """Only local pages may connect: no random website can read the camera stream."""
    if origin is None:  # non-browser client (tests, tools)
        return True
    return urlsplit(origin).hostname in ALLOWED_ORIGIN_HOSTS


class VisionServer:
    def __init__(self, config: dict[str, Any], source: FrameSource) -> None:
        self.config = config
        self.source = source
        self.frame_hz: float = config["protocol"]["frame_hz"]
        self.clients: set[web.WebSocketResponse] = set()
        self.settings: dict[str, Any] = {}
        self.active_bindings: list[str] = []
        self.screen: str | None = None
        self._started = time.monotonic()
        self._broadcaster: asyncio.Task[None] | None = None

    # ---- app wiring -------------------------------------------------------

    def build_app(self) -> web.Application:
        app = web.Application()
        app.router.add_get("/ws", self.handle_ws)
        app.router.add_get("/health", self.handle_health)
        app.router.add_get("/preview", self.handle_preview)
        app.on_startup.append(self._on_startup)
        app.on_shutdown.append(self._on_shutdown)
        return app

    async def _on_startup(self, _app: web.Application) -> None:
        self._broadcaster = asyncio.create_task(self._broadcast_frames())

    async def _on_shutdown(self, _app: web.Application) -> None:
        if self._broadcaster:
            self._broadcaster.cancel()
        for ws in list(self.clients):
            await ws.close(message=b"server shutdown")

    # ---- HTTP -------------------------------------------------------------

    async def handle_health(self, request: web.Request) -> web.Response:
        status = protocol.status_message(self.source.status())
        body = {
            "ok": True,
            "v": protocol.PROTOCOL_VERSION,
            "uptimeS": round(time.monotonic() - self._started, 1),
            "clients": len(self.clients),
            "camera": status["camera"],
            "models": status["models"],
            "lighting": status["lighting"],
        }
        headers = {}
        origin = request.headers.get("Origin")
        if origin and _origin_allowed(origin):
            headers["Access-Control-Allow-Origin"] = origin
        return web.json_response(body, headers=headers)

    async def handle_preview(self, _request: web.Request) -> web.Response:
        # M1 replaces this with the MJPEG stream (320x180, 10 fps, overlays).
        return web.json_response(
            {"ok": False, "error": "preview not available yet (camera pipeline lands in M1)"},
            status=503,
        )

    # ---- WebSocket --------------------------------------------------------

    async def handle_ws(self, request: web.Request) -> web.StreamResponse:
        if not _origin_allowed(request.headers.get("Origin")):
            log.warning("rejected WS from origin %s", request.headers.get("Origin"))
            raise web.HTTPForbidden(text="origin not allowed")

        ws = web.WebSocketResponse(heartbeat=10.0)
        await ws.prepare(request)
        self.clients.add(ws)
        log.info("client connected (%d total)", len(self.clients))
        try:
            await ws.send_json(protocol.status_message(self.source.status()))
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    self._handle_client_message(msg.data)
                elif msg.type == WSMsgType.ERROR:
                    log.warning("ws error: %s", ws.exception())
        finally:
            self.clients.discard(ws)
            log.info("client disconnected (%d total)", len(self.clients))
        return ws

    def _handle_client_message(self, raw: str) -> None:
        try:
            msg = protocol.parse_client_message(raw)
        except protocol.ProtocolError as exc:
            log.warning("ignored client message: %s", exc)
            return
        kind = msg["type"]
        if kind == "settings":
            self.settings.update({k: v for k, v in msg.items() if k not in ("v", "type")})
            log.info("settings: %s", self.settings)
        elif kind == "context":
            self.screen = msg.get("screen")
            bindings = msg.get("activeBindings", [])
            self.active_bindings = [b for b in bindings if isinstance(b, str)]
            log.info("context: screen=%s bindings=%s", self.screen, self.active_bindings)
        elif kind == "calibrate":
            log.info("calibrate: %s (handled from M6)", msg)

    async def _broadcast_frames(self) -> None:
        period = 1.0 / self.frame_hz
        loop = asyncio.get_running_loop()
        next_tick = loop.time()
        while True:
            if self.clients:
                payload = json.dumps(protocol.frame_message(self.source.snapshot()))
                await asyncio.gather(
                    *(self._safe_send(ws, payload) for ws in list(self.clients))
                )
            next_tick += period
            await asyncio.sleep(max(0.0, next_tick - loop.time()))

    async def _safe_send(self, ws: web.WebSocketResponse, payload: str) -> None:
        if ws.closed:
            self.clients.discard(ws)
            return
        try:
            await ws.send_str(payload)
        except (ConnectionResetError, RuntimeError):
            self.clients.discard(ws)
