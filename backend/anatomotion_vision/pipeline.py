"""Live pipeline: camera (L0) -> hands (L1) -> interpreter (L2), as a FrameSource.

One worker thread always processes the newest camera frame (stale frames
are dropped by the camera's single-slot buffer) and publishes state for the
transport. The camera has its own capture thread.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2

from .capture.camera import Camera
from .interpretation.actions.strokes import ActionEvent, StrokeWatcher
from .interpretation.actions.templates import hand_templates, pen_templates
from .interpretation.calibration import CornerCalibration
from .interpretation.frame_source import ARAnchor, FrameState, ServiceStatus
from .interpretation.gestures.base import Continuous, GestureEvent
from .interpretation.interpreter import Interpreter, Step
from .perception.anchor import MarkerAnchor, PalmAnchor
from .perception.hands import HandTracker
from .perception.pen.base import PenDetector
from .perception.pen.color_tip import ColorTipConfig, ColorTipDetector
from .perception.pen.yolo import YoloPenDetector
from .preview import render_preview
from .services.context import ContextService

log = logging.getLogger(__name__)


class LivePipeline:
    def __init__(self, config: dict[str, Any], root: Path) -> None:
        self.config = config
        self.root = root
        self.camera = Camera(config.get("camera", {}))
        hcfg = config.get("hands", {})
        model_path = root / hcfg.get("model", "models/hand_landmarker.task")
        self.tracker: HandTracker | None = None
        try:
            self.tracker = HandTracker(model_path, hcfg)
        except (FileNotFoundError, RuntimeError) as exc:
            log.error("hand model unavailable: %s", exc)
        aspect = config["camera"]["width"] / config["camera"]["height"]
        self.interpreter = Interpreter(config, aspect=aspect)
        self.default_box = tuple(config.get("pointer", {}).get("box", (0.2, 0.2, 0.8, 0.8)))
        self.calibration = CornerCalibration(root / config.get("calibration", {}).get("path", "config/calibration.json"))
        saved = self.calibration.load()
        if saved:
            self.interpreter.pointer.set_box(*saved)
            log.info("loaded calibration box %s", saved)
        self.pen_cfg = config.get("pen", {})
        self.pen_detector: PenDetector | None = None
        self._pen_kind = "missing"
        self._pen_requested: str | None = None
        self._choose_pen_detector(self.pen_cfg.get("detector", "auto"))

        pcfg = config.get("preview", {})
        self.preview_size = tuple(pcfg.get("size", (320, 180)))
        self.preview_quality: int = pcfg.get("quality", 70)
        self.preview_period = 1.0 / pcfg.get("fps", 10)
        lcfg = config.get("lighting", {})
        self.dark_below: float = lcfg.get("dark_below", 55)
        self.ok_above: float = lcfg.get("ok_above", 70)
        # L2.5 context awareness (Phase IV item 2): fed from signals this loop
        # already computes, so it costs nothing per frame.
        self.context = ContextService(config.get("context", {}))
        # Action recognition (Phase IV item 5): $1 over two trajectories - the
        # tracked object (the pen tip) and the skeleton (the gesture wrist).
        # AR anchors (Phase IV item 3): a marker when one is in view, the palm
        # otherwise. Both are idle until the viewer turns the AR view on.
        arcfg = config.get("ar", {})
        self.ar_enabled = False
        self.marker_anchor = MarkerAnchor(arcfg)
        self.palm_anchor = PalmAnchor(arcfg)
        self.ar_stream_size = tuple(arcfg.get("stream_size", (960, 540)))
        self.ar_stream_quality: int = arcfg.get("stream_quality", 72)
        self.ar_stream_period = 1.0 / arcfg.get("stream_fps", 24)
        self._ar_frame: bytes | None = None
        self._anchor: ARAnchor | None = None

        acfg = config.get("actions", {})
        self.pen_strokes = StrokeWatcher("pen", pen_templates(), acfg.get("pen", {}))
        self.hand_strokes = StrokeWatcher("hand", hand_templates(), acfg.get("hand", {}))
        self._actions: list[ActionEvent] = []

        self._lock = threading.Lock()
        self._state = FrameState()
        self._pending = Continuous()
        self._events: list[GestureEvent] = []
        self._preview: bytes | None = None
        self._next_ar_frame = 0.0
        self._lighting = "ok"
        self._fps = 0.0
        self._last_error_log = 0.0
        self._listener: Callable[[], None] | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---- FrameSource ------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Open the camera and start processing. Idempotent.

        Called when a study session begins (`POST /api/session/start`), so the
        camera is only ever open while somebody is actually studying.
        """
        if self.running:
            return
        self._stop = threading.Event()
        self.context.reset()
        self.camera.start()
        self._thread = threading.Thread(target=self._run, name="pipeline", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Release the camera and stop processing. `start()` works again after.

        The hand model is *not* closed here: MediaPipe landmarkers cannot be
        reopened, and keeping one idle costs only memory. `close()` disposes of
        it when the process shuts down.
        """
        thread, self._thread = self._thread, None
        self._stop.set()
        if thread is not None:
            thread.join(timeout=2.0)
        self.camera.stop()
        self._publish_lost(time.monotonic())

    def close(self) -> None:
        """Shut down for good (process exit)."""
        self.stop()
        if self.tracker:
            self.tracker.close()
            self.tracker = None

    def take_frame(self) -> FrameState:
        with self._lock:
            p = self._pending
            self._pending = Continuous()
            s = self._state
        return FrameState(
            pointer=s.pointer,
            ndh=s.ndh,
            pen=s.pen,
            hand=s.hand,
            fps=s.fps,
            latency_ms=s.latency_ms,
            zoom_delta=round(p.zoom, 4),
            rotate_delta=(round(p.rotate_dx, 4), round(p.rotate_dy, 4)),
            scroll_delta=round(p.scroll, 4),
            anchor=self._anchor,
        )

    def drain_events(self) -> list[GestureEvent]:
        with self._lock:
            events, self._events = self._events, []
        return events

    def status(self) -> ServiceStatus:
        return ServiceStatus(
            camera="ok" if self.camera.connected else "missing",
            hands="ok" if self.tracker else "missing",
            pen=self._pen_kind,  # type: ignore[arg-type]
            lighting=self._lighting,  # type: ignore[arg-type]
        )

    def preview_jpeg(self) -> bytes | None:
        return self._preview

    def apply_settings(self, settings: dict[str, Any]) -> None:
        with self._lock:
            hand = settings.get("dominantHand")
            if hand in ("left", "right"):
                self.interpreter.set_dominant(hand)
            if isinstance(settings.get("mode"), str):
                self.interpreter.set_mode(settings["mode"])
            if isinstance(settings.get("smoothing"), str):
                self.interpreter.set_smoothing(settings["smoothing"])
            if settings.get("penDetector") in ("auto", "color", "yolo"):
                self._choose_pen_detector(settings["penDetector"])
            if isinstance(settings.get("ar"), bool):
                self.set_ar(settings["ar"])

    def _choose_pen_detector(self, kind: str) -> None:
        """Pick the pen detector for `kind` = auto | yolo | color (Phase IV item 4).

        `auto` prefers YOLO, because it works with any pen; it falls back to
        colour when no model has been trained yet, saying so once.
        """
        if self.pen_detector is not None and self._pen_requested == kind:
            return
        self._pen_requested = kind
        if kind in ("auto", "yolo"):
            ycfg = self.pen_cfg.get("yolo", {})
            model = self.root / ycfg.get("model", "models/pen_yolo.onnx")
            try:
                self.pen_detector = YoloPenDetector(model, ycfg)
                self._pen_kind = "yolo"
                return
            except (FileNotFoundError, RuntimeError) as exc:
                level = log.warning if kind == "yolo" else log.info
                level("%s; using colour mode instead", exc)
        self.pen_detector = ColorTipDetector(ColorTipConfig.from_config(self.pen_cfg.get("color_tip", {})))
        self._pen_kind = "color"

    def set_bindings(self, bindings: list[str] | None) -> None:
        with self._lock:
            self.interpreter.set_bindings(bindings)

    def set_listener(self, cb: Callable[[], None]) -> None:
        self._listener = cb

    def calibrate(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        action = msg.get("action")
        with self._lock:
            mapper = self.interpreter.pointer
            if action == "start":
                # corners must be reachable with the default mapping
                self.calibration.start()
                mapper.set_box(*self.default_box)
                return {"step": "corners", "status": "waiting"}
            if action == "reset":
                self.calibration.clear()
                mapper.set_box(*self.default_box)
                return None
            if action == "corner":
                corner = msg.get("corner")
                screen = msg.get("screen") or {}
                raw = mapper.last_raw
                if corner not in ("tl", "br") or raw is None:
                    return {"step": "corners", "status": "fail", "detail": "pointer not visible", "corner": corner}
                try:
                    scr = (float(screen["x"]), float(screen["y"]))
                except (KeyError, TypeError, ValueError):
                    return {"step": "corners", "status": "fail", "detail": "bad screen position", "corner": corner}
                box = self.calibration.add(corner, raw, scr)
                if corner == "br":
                    if box is None:
                        return {"step": "corners", "status": "fail", "detail": "corners too close", "corner": corner}
                    mapper.set_box(*box)
                    self.calibration.save(box)
                    log.info("calibrated interaction box %s", box)
                return {"step": "corners", "status": "ok", "corner": corner}
        return None

    # ---- worker -----------------------------------------------------------

    def _run(self) -> None:
        seq = 0
        last_t = time.monotonic()
        next_preview = 0.0
        while not self._stop.is_set():
            frame = self.camera.wait_newer(seq, timeout=0.5)
            if frame is None:
                if not self.camera.connected:
                    self._publish_lost(time.monotonic())
                continue
            seq = frame.seq
            try:
                hands = self.tracker.detect(frame.image, frame.t_capture) if self.tracker else []
                # The YOLO detector needs the hands: a box covers the whole pen,
                # and the tip is its end away from the hand holding it.
                wrists = [(float(h.landmarks[0][0]), float(h.landmarks[0][1])) for h in hands]
                pen = self.pen_detector.detect(frame.image, wrists) if self.pen_detector else []
                with self._lock:
                    step = self.interpreter.step(hands, frame.t_capture, pen)
            except Exception:
                # one bad frame must never stop tracking: log it (rate-limited) and carry on
                now = time.monotonic()
                if now - self._last_error_log > 5.0:
                    log.exception("frame processing failed; continuing")
                    self._last_error_log = now
                continue
            now = time.monotonic()
            dt = now - last_t
            last_t = now
            if dt > 0:
                self._fps = 1 / dt if self._fps == 0 else 0.9 * self._fps + 0.1 / dt
            if self.ar_enabled:
                self._update_ar(frame.image, hands, now_hint=time.monotonic())
            luminance = self._update_lighting(frame.image)
            self.context.observe(
                luminance=luminance,
                pen=step.pen,
                hand=step.hand,
                pointer_present=step.pointer is not None,
                now=now,
            )
            self._watch_strokes(step, now)
            if now >= next_preview:
                next_preview = now + self.preview_period
                self._preview = render_preview(
                    frame.image, step, self.preview_size, self.preview_quality  # type: ignore[arg-type]
                )
            self._publish(step, latency_ms=int((now - frame.t_capture) * 1000))

    def _publish(self, step: Step, latency_ms: int) -> None:
        with self._lock:
            self._state = FrameState(
                pointer=step.pointer,
                ndh=step.ndh,
                pen=step.pen,
                hand=step.hand,
                fps=round(self._fps, 1),
                latency_ms=latency_ms,
            )
            self._pending.add(step.continuous)
            self._events.extend(step.events)
        if self._listener:
            self._listener()

    def _update_ar(self, bgr: Any, hands: list[Any], now_hint: float) -> None:
        """Find something to anchor the organ to, and encode the clean stream.

        A marker gives a true 6-degree-of-freedom pose, so it wins whenever one
        is in view. The palm is the fallback: rougher, but it needs no printout.
        """
        h, w = bgr.shape[:2]
        pose = self.marker_anchor.detect(bgr)
        if pose is None and hands:
            # Prefer an open hand that is not holding the pen; any hand will do.
            pose = self.palm_anchor.from_landmarks(hands[-1].landmarks, w, h)
        self._anchor = (
            ARAnchor(
                source=pose.source,
                position=pose.position,
                quaternion=pose.quaternion,
                size_m=pose.size_m,
                conf=pose.conf,
                id=pose.id,
            )
            if pose
            else None
        )

        if now_hint >= self._next_ar_frame:
            self._next_ar_frame = now_hint + self.ar_stream_period
            small = cv2.resize(bgr, self.ar_stream_size, interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, self.ar_stream_quality])
            self._ar_frame = buf.tobytes() if ok else None

    def ar_jpeg(self) -> bytes | None:
        """Latest clean camera frame for the AR background, or None when AR is off."""
        return self._ar_frame if self.ar_enabled else None

    def set_ar(self, enabled: bool) -> None:
        if enabled == self.ar_enabled:
            return
        self.ar_enabled = enabled
        self._anchor = None
        self._ar_frame = None
        self._next_ar_frame = 0.0
        log.info("AR view %s", "on" if enabled else "off")

    def _watch_strokes(self, step: Step, now: float) -> None:
        """Feed both trajectories to the $1 watchers (item 5).

        The object trajectory is the pointer in screen space - already mapped
        and smoothed, so a stroke means the same thing wherever the interaction
        box sits. The skeleton trajectory is the gesture hand's wrist in frame
        space.
        """
        pen_point = (step.pointer.x, step.pointer.y) if step.pointer else None
        event = self.pen_strokes.push(pen_point, now)
        if event:
            self._actions.append(event)

        wrist = None
        if step.ndh_obs is not None:
            lm = step.ndh_obs.landmarks
            wrist = (float(lm[0][0]), float(lm[0][1]))
        event = self.hand_strokes.push(wrist, now)
        if event:
            self._actions.append(event)

    def drain_actions(self) -> list[ActionEvent]:
        with self._lock:
            actions, self._actions = self._actions, []
        return actions

    def set_strokes(self, names: list[str] | None) -> None:
        """Which strokes the current screen listens for (from the `context` message)."""
        self.pen_strokes.set_enabled(names)
        self.hand_strokes.set_enabled(names)

    def awareness(self) -> dict[str, Any]:
        """The current context snapshot, for the `awareness` message (§item 2)."""
        return self.context.snapshot().as_dict()

    def _publish_lost(self, t: float) -> None:
        """Camera gone: cancel any gesture in progress and report nothing tracked."""
        self.context.observe(pen="lost", hand="lost", pointer_present=False, now=t)
        with self._lock:
            step = self.interpreter.step([], t)
            self._events.extend(step.events)
            self._state = FrameState()
            self._preview = None
        if self._listener:
            self._listener()

    def _update_lighting(self, bgr: Any) -> float:
        """Mean luminance of the frame, with the two-level banner state alongside."""
        small = cv2.resize(bgr, (64, 36), interpolation=cv2.INTER_AREA)
        lum = float(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).mean())
        if self._lighting == "ok" and lum < self.dark_below:
            self._lighting = "dark"
        elif self._lighting == "dark" and lum > self.ok_above:
            self._lighting = "ok"
        return lum
