"""L3 transport: WebSocket `/ws`, `/health` JSON and `/preview` MJPEG (SPEC §6.2).

One aiohttp app serves all three on the same port. Frames are pushed as
soon as the pipeline has new state (no fixed-tick latency), or at
`protocol.frame_hz` when the source is idle. Gesture events go out right
before the frame they belong to. `status` is sent on connect and whenever
it changes.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from aiohttp import WSMsgType, web

from ..interpretation.frame_source import FrameSource
from ..logging.session_log import SessionLog
from . import protocol
from .http_api import AccountsApi, cors_middleware
from .origins import origin_allowed as _origin_allowed

log = logging.getLogger(__name__)

BOUNDARY = "anatomotionframe"
#: How long the `face` message may stay unsent while nothing about it changes.
FACE_HEARTBEAT_S = 0.2


class VisionServer:
    def __init__(
        self,
        config: dict[str, Any],
        source: FrameSource,
        session_log: SessionLog | None = None,
        accounts: AccountsApi | None = None,
        defer_source: bool = False,
    ) -> None:
        self.config = config
        self.source = source
        self.session_log = session_log
        self.accounts = accounts
        # True in the real app: the camera waits for POST /api/session/start
        # instead of opening when the service boots (see http_api.session_start).
        self.defer_source = defer_source
        self.frame_hz: float = config["protocol"]["frame_hz"]
        self.preview_fps: float = config.get("preview", {}).get("fps", 10)
        self.clients: set[web.WebSocketResponse] = set()
        self.settings: dict[str, Any] = {}
        self.active_bindings: list[str] | None = None
        self.active_strokes: list[str] | None = None
        self.screen: str | None = None
        self._started = time.monotonic()
        self._broadcaster: asyncio.Task[None] | None = None
        self._wake: asyncio.Event | None = None
        self._last_status: dict[str, Any] | None = None
        self._last_awareness: dict[str, Any] | None = None
        self._last_face: dict[str, Any] | None = None
        self._last_face_at = -1e9

    # ---- app wiring -------------------------------------------------------

    def build_app(self) -> web.Application:
        app = web.Application(middlewares=[cors_middleware])
        if self.accounts is not None:
            self.accounts.add_routes(app)
        app.router.add_get("/ws", self.handle_ws)
        app.router.add_get("/health", self.handle_health)
        app.router.add_get("/preview", self.handle_preview)
        app.router.add_get("/camera", self.handle_camera)
        app.router.add_post("/api/logs", self.handle_logs)
        app.on_startup.append(self._on_startup)
        app.on_shutdown.append(self._on_shutdown)
        app.on_cleanup.append(self._on_cleanup)
        return app

    async def _on_startup(self, _app: web.Application) -> None:
        loop = asyncio.get_running_loop()
        wake = self._wake = asyncio.Event()
        self.source.set_listener(lambda: loop.call_soon_threadsafe(wake.set))
        if self.defer_source:
            log.info("camera deferred: waiting for a study session to start")
        else:
            self.source.start()
        self._broadcaster = asyncio.create_task(self._broadcast())

    async def _on_shutdown(self, _app: web.Application) -> None:
        if self._broadcaster:
            self._broadcaster.cancel()
        for ws in list(self.clients):
            await ws.close(message=b"server shutdown")

    async def _on_cleanup(self, _app: web.Application) -> None:
        # LivePipeline.close() also disposes of the hand model; plain sources only stop.
        dispose = getattr(self.source, "close", None) or self.source.stop
        await asyncio.to_thread(dispose)

    # ---- HTTP -------------------------------------------------------------

    def _cors(self, request: web.Request) -> dict[str, str]:
        origin = request.headers.get("Origin")
        return {"Access-Control-Allow-Origin": origin} if origin and _origin_allowed(origin) else {}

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
        return web.json_response(body, headers=self._cors(request))

    async def handle_preview(self, request: web.Request) -> web.StreamResponse:
        if not _origin_allowed(request.headers.get("Origin")):
            raise web.HTTPForbidden(text="origin not allowed")
        if self.source.status().camera != "ok":
            return web.json_response(
                {"ok": False, "error": "camera not available"}, status=503, headers=self._cors(request)
            )
        resp = web.StreamResponse(
            headers={
                "Content-Type": f"multipart/x-mixed-replace; boundary={BOUNDARY}",
                "Cache-Control": "no-store",
                **self._cors(request),
            }
        )
        await resp.prepare(request)
        period = 1.0 / self.preview_fps
        last: bytes | None = None
        try:
            while True:
                jpg = self.source.preview_jpeg()
                if jpg and jpg is not last:
                    last = jpg
                    await resp.write(
                        f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                        f"Content-Length: {len(jpg)}\r\n\r\n".encode() + jpg + b"\r\n"
                    )
                await asyncio.sleep(period)
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        return resp

    async def handle_camera(self, request: web.Request) -> web.StreamResponse:
        """Clean camera MJPEG for the AR background (Phase IV item 3).

        Separate from `/preview`, which is small and carries debug overlays. This
        one is larger, has nothing drawn on it, and only runs while the AR view
        is on - so the extra JPEG encoding costs nothing the rest of the time.
        """
        if not _origin_allowed(request.headers.get("Origin")):
            raise web.HTTPForbidden(text="origin not allowed")
        read = getattr(self.source, "ar_jpeg", None)
        if not callable(read):
            return web.json_response({"ok": False, "error": "no camera"}, status=503, headers=self._cors(request))

        resp = web.StreamResponse(
            headers={
                "Content-Type": f"multipart/x-mixed-replace; boundary={BOUNDARY}",
                "Cache-Control": "no-store",
                **self._cors(request),
            }
        )
        await resp.prepare(request)
        last: bytes | None = None
        try:
            while True:
                jpg = read()
                if jpg and jpg is not last:
                    last = jpg
                    await resp.write(
                        f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                        f"Content-Length: {len(jpg)}\r\n\r\n".encode() + jpg + b"\r\n"
                    )
                await asyncio.sleep(0.02)
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        return resp

    async def handle_logs(self, request: web.Request) -> web.Response:
        """Interaction events over HTTP, for the last moment of a session.

        Events normally travel on the WebSocket, batched once a second. The
        final batch would be lost when the page closes - and in an experiment
        that times how long a route took, the event most likely to be lost is
        the one that says the route finished. The page sends what is left here
        with `navigator.sendBeacon`, which browsers promise to deliver even as
        the tab goes away.

        Beacons arrive as `text/plain` to avoid a CORS preflight the page would
        not survive long enough to complete, so the body is parsed by hand.
        """
        if not _origin_allowed(request.headers.get("Origin")):
            raise web.HTTPForbidden(text="origin not allowed")
        try:
            msg = json.loads(await request.text())
        except (json.JSONDecodeError, UnicodeDecodeError):
            return web.json_response({"ok": False}, status=400, headers=self._cors(request))
        events = msg.get("events") if isinstance(msg, dict) else None
        if self.session_log is not None and isinstance(events, list):
            written = self.session_log.append(str(msg.get("sessionId", "unknown")), events)
            return web.json_response({"ok": True, "written": written}, headers=self._cors(request))
        return web.json_response({"ok": True, "written": 0}, headers=self._cors(request))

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
            # A fresh page has no context yet: send the current snapshot once,
            # then only on change.
            # A fresh page has no context yet. Both of these are sent only when
            # they change, and the broadcaster keeps comparing even while nobody
            # is connected - so without this a page joining a session in progress
            # would never learn the current state.
            read = getattr(self.source, "awareness", None)
            snapshot = read() if callable(read) else None
            if snapshot:
                await ws.send_json(protocol.awareness_message(snapshot))
                # Prime the broadcaster too, or it would immediately repeat it.
                self._last_awareness = snapshot
            read_face = getattr(self.source, "face_state", None)
            face = read_face() if callable(read_face) else None
            if face:
                await ws.send_json(protocol.face_message(face))
                self._last_face = face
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
            self.source.apply_settings(self.settings)
            log.info("settings: %s", self.settings)
        elif kind == "context":
            self.screen = msg.get("screen")
            bindings = msg.get("activeBindings", [])
            self.active_bindings = [b for b in bindings if isinstance(b, str)]
            self.source.set_bindings(self.active_bindings)
            strokes = msg.get("activeStrokes", [])
            self.active_strokes = [s for s in strokes if isinstance(s, str)]
            set_strokes = getattr(self.source, "set_strokes", None)
            if callable(set_strokes):
                set_strokes(self.active_strokes)
            # Item 2: only the screens that can act on a card look for one, the
            # same rule the gestures follow - a detector running where nothing
            # would happen is CPU spent on a false positive waiting to happen.
            watch_cards = bool(msg.get("watchCards"))
            set_cards = getattr(self.source, "set_cards", None)
            if callable(set_cards):
                set_cards(watch_cards)
            log.info(
                "context: screen=%s bindings=%s strokes=%s cards=%s",
                self.screen,
                self.active_bindings,
                self.active_strokes,
                watch_cards,
            )
        elif kind == "calibrate":
            reply = self.source.calibrate(msg)
            log.info("calibrate %s -> %s", msg.get("action"), reply)
            if reply is not None:
                payload = json.dumps(protocol.calibration_message(**reply))
                for ws in list(self.clients):
                    asyncio.ensure_future(self._safe_send(ws, [payload]))
        elif kind == "log":
            events = msg.get("events")
            if self.session_log is not None and isinstance(events, list):
                self.session_log.append(str(msg.get("sessionId", "unknown")), events)

    async def _broadcast(self) -> None:
        assert self._wake is not None
        idle_period = 1.0 / self.frame_hz
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=idle_period)
            except TimeoutError:
                pass
            self._wake.clear()

            payloads: list[str] = []
            status = protocol.status_message(self.source.status())
            if status != self._last_status:
                if self._last_status is not None:
                    payloads.append(json.dumps(status))
                self._last_status = status
            awareness = self._awareness_payload()
            if awareness is not None:
                payloads.append(awareness)
            face = self._face_payload()
            if face is not None:
                payloads.append(face)
            payloads.extend(json.dumps(protocol.gesture_message(e)) for e in self.source.drain_events())
            drain_actions = getattr(self.source, "drain_actions", None)
            if callable(drain_actions):
                payloads.extend(json.dumps(protocol.action_message(a)) for a in drain_actions())
            drain_cards = getattr(self.source, "drain_cards", None)
            if callable(drain_cards):
                payloads.extend(json.dumps(protocol.card_message(c)) for c in drain_cards())
            payloads.append(json.dumps(protocol.frame_message(self.source.take_frame())))
            if self.clients:
                await asyncio.gather(*(self._safe_send(ws, payloads) for ws in list(self.clients)))

    def _face_payload(self) -> str | None:
        """The `face` message: on every change, and at least every `FACE_HEARTBEAT_S`.

        The heartbeat is what makes "you left the camera" work. With nobody in
        view this state never changes, so sending changes alone meant exactly
        one message and then silence - and the quiz, which times how long the
        student has been gone *from these messages*, never saw time pass and
        never spoke.
        """
        read = getattr(self.source, "face_state", None)
        state = read() if callable(read) else None
        now = time.monotonic()
        if not state or (state == self._last_face and now - self._last_face_at < FACE_HEARTBEAT_S):
            return None
        self._last_face = state
        self._last_face_at = now
        return json.dumps(protocol.face_message(state))

    def _awareness_payload(self) -> str | None:
        """The `awareness` message, but only when the context actually changed."""
        read = getattr(self.source, "awareness", None)
        snapshot = read() if callable(read) else None
        if not snapshot:
            return None
        # Session length ticks every minute; compare everything else exactly.
        if snapshot == self._last_awareness:
            return None
        self._last_awareness = snapshot
        return json.dumps(protocol.awareness_message(snapshot))

    async def _safe_send(self, ws: web.WebSocketResponse, payloads: list[str]) -> None:
        if ws.closed:
            self.clients.discard(ws)
            return
        try:
            for payload in payloads:
                await ws.send_str(payload)
        except (ConnectionResetError, RuntimeError):
            self.clients.discard(ws)
