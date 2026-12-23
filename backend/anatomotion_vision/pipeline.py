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
from dataclasses import dataclass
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
from .interpretation.affect import AffectReader
from .interpretation.gaze import GazeEstimator, fit_error, gaze_features, on_screen, region_at
from .perception.cards import (
    AnchorFilter,
    AnchorFilterConfig,
    CardDetector,
    CardDetectorConfig,
    QuadConfig,
    pose_from_quad,
)
from .perception.face import FaceIdentifier, FaceTracker
from .perception.hands import HandTracker
from .perception.pen.base import PenDetector
from .perception.pen.color_tip import ColorTipConfig, ColorTipDetector
from .perception.pen.yolo import YoloPenDetector
from .preview import render_preview
from .services.context import ContextService

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class CardEvent:
    """One organ card recognised, ready for `protocol.card_message`."""

    ts: float
    organ: str
    conf: float
    box: tuple[float, float, float, float]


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
        # AR (Phase IV item 3): the organ card is the anchor. Idle until the
        # viewer turns the AR view on.
        arcfg = config.get("ar", {})
        self.ar_enabled = False
        #: Off: the organ stands still in the picture and only the video is
        #: needed. On: it follows the organ card, which costs a search per frame.
        self.ar_follow_card = False
        self.ar_stream_size = tuple(arcfg.get("stream_size", (960, 540)))
        self.ar_stream_quality: int = arcfg.get("stream_quality", 72)
        self.ar_stream_period = 1.0 / arcfg.get("stream_fps", 24)
        self._ar_frame: bytes | None = None
        self._anchor: ARAnchor | None = None

        # Face pipeline (Phase IV items 6, 7 and 8). One thread at ~10 fps feeds
        # all three: identity, expression and gaze. It is separate from the main
        # loop because hands already cost ~25 ms a frame, and the pointer's
        # responsiveness is the thing the whole app rests on.
        fcfg = config.get("face", {})
        self.face_cfg = fcfg
        self.face_enabled: bool = fcfg.get("enabled", True)
        self.face_fps: float = fcfg.get("fps", 10.0)
        self.face_tracker: FaceTracker | None = None
        self.face_identifier: FaceIdentifier | None = None
        self.affect = AffectReader(fcfg.get("affect", {}))
        gcfg = fcfg.get("gaze", {})
        #: A calibration sample older than this is not this dot's.
        self.gaze_sample_max_age_s: float = gcfg.get("sample_max_age_s", 0.6)
        self.gaze_min_samples: int = gcfg.get("min_samples", 12)
        #: ...and they must come from this many different dots, or the mapping
        #: is a guess about every part of the screen nobody looked at.
        self.gaze_min_dots: int = gcfg.get("min_dots", 7)
        #: Mean distance from the dots, as a fraction of the screen, above
        #: which the fit is refused rather than reported as a success.
        self.gaze_max_error: float = gcfg.get("max_error", 0.22)
        #: Pen and hand tracking stand down until this moment. Every calibration
        #: sample pushes it forward, so it lapses on its own if the browser goes
        #: away half-way through and tracking can never be left switched off.
        self.gaze_quiet_s: float = gcfg.get("quiet_s", 2.0)
        self._gaze_quiet_until = -1e9
        self.gaze = GazeEstimator(fcfg.get("gaze", {}))
        self._face_thread: threading.Thread | None = None
        self._face_stop = threading.Event()
        self._face_seen = False
        self._gaze_point: tuple[float, float] | None = None
        #: The newest gaze feature vector the face thread computed, and when.
        self._gaze_features: Any | None = None
        self._gaze_features_at: float = -1e9
        self._gaze_samples: list[tuple[Any, tuple[float, float]]] = []

        acfg = config.get("actions", {})
        self.pen_strokes = StrokeWatcher("pen", pen_templates(), acfg.get("pen", {}))
        self.hand_strokes = StrokeWatcher("hand", hand_templates(), acfg.get("hand", {}))
        self._actions: list[ActionEvent] = []

        # Item 2, the object route: a CNN of our own that recognises the six
        # organ cards. Off until a screen asks for it (`set_cards`), because
        # most screens could do nothing with a card anyway.
        ccfg = config.get("cards", {})
        self.cards = CardDetector(
            CardDetectorConfig.from_config(ccfg),
            root=root,
            quad=QuadConfig.from_config(ccfg.get("quad", {})),
        )
        # Item 3: the AR pose is solved per frame, and a pose solved per frame
        # jitters. This takes the noise out without hiding real movement.
        self.anchor_filter = AnchorFilter(
            AnchorFilterConfig.from_config(config.get("ar", {}).get("smoothing", {}))
        )
        self._ar_card_organ: str | None = None
        self.cards_enabled = False
        self._card_events: list[CardEvent] = []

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

    # ---- face pipeline (items 6-8) -----------------------------------------

    def _build_face_tracker(self) -> FaceTracker | None:
        if self.face_tracker is not None or not self.face_enabled:
            return self.face_tracker
        try:
            self.face_tracker = FaceTracker(
                self.root / self.face_cfg.get("landmark_model", "models/face_landmarker.task"),
                self.face_cfg,
            )
        except (FileNotFoundError, RuntimeError, ImportError) as exc:
            log.warning("face tracking unavailable: %s", exc)
            self.face_enabled = False
        return self.face_tracker

    def identifier(self) -> FaceIdentifier | None:
        """The face recogniser, built on first use (item 6)."""
        if self.face_identifier is None:
            try:
                self.face_identifier = FaceIdentifier(
                    self.root / self.face_cfg.get("detector_model", "models/face_detection_yunet_2023mar.onnx"),
                    self.root / self.face_cfg.get("recognizer_model", "models/face_recognition_sface_2021dec.onnx"),
                    self.face_cfg.get("identify", {}),
                )
            except (FileNotFoundError, RuntimeError) as exc:
                log.warning("face identification unavailable: %s", exc)
                return None
        return self.face_identifier

    def _run_face(self) -> None:
        """Watch the face at a low rate: expression (item 7) and gaze (item 8)."""
        tracker = self._build_face_tracker()
        if tracker is None:
            return
        period = 1.0 / max(self.face_fps, 1.0)
        seq = -1
        while not self._face_stop.is_set():
            frame = self.camera.latest()
            if frame is None or frame.seq == seq:
                self._face_stop.wait(period)
                continue
            seq = frame.seq
            now = time.monotonic()
            try:
                face = tracker.detect(frame.image, frame.t_capture)
            except Exception:
                if now - self._last_error_log > 5.0:
                    log.exception("face frame failed; continuing")
                    self._last_error_log = now
                self._face_stop.wait(period)
                continue

            self._face_seen = face is not None
            self.affect.observe(face.blendshapes if face else None, now)
            self._gaze_point = self.gaze.update(face.landmarks if face else None)
            # Calibration reads these rather than running its own detection.
            # One MediaPipe landmarker in VIDEO mode will not take timestamps
            # from two threads: the websocket thread calling detect() on the
            # same object raced this one, and the dropped frames came back as
            # "face not visible" in the middle of a calibration.
            if face is not None:
                try:
                    self._gaze_features = gaze_features(face.landmarks)
                    self._gaze_features_at = now
                except Exception:  # noqa: BLE001 - a bad frame must not stop the thread
                    self._gaze_features = None
            else:
                self._gaze_features = None
            self._face_stop.wait(period)

    def face_state(self) -> dict[str, Any]:
        """What the browser is told about the face (items 7 and 8)."""
        affect = self.affect.snapshot()
        point = self._gaze_point
        return {
            "present": self._face_seen,
            "expression": affect.state,
            "confidence": affect.confidence,
            "perclos": affect.perclos,
            "gaze": (
                {
                    "x": round(point[0], 4),
                    "y": round(point[1], 4),
                    "region": region_at(point),
                    # Item 8 / R5: the estimate may sit outside 0..1, which is
                    # how the quiz monitor sees somebody look away.
                    "onScreen": on_screen(point),
                }
                if point
                else None
            ),
            "gazeCalibrated": self.gaze.calibrated,
        }

    @property
    def calibrating_gaze(self) -> bool:
        """True while the gaze dots are on screen: pen and hands stand down."""
        return time.monotonic() < self._gaze_quiet_until

    def set_gaze_calibration(self, weights: list[list[float]] | None) -> None:
        self.gaze.set_calibration(weights)

    def capture_face(self, frames: int = 5, timeout_s: float = 4.0) -> dict[str, Any]:
        """Grab a few frames and embed the face in them (item 6).

        Opens the camera if it is closed - sign-in happens in the desk stage,
        where the camera is deliberately off - and closes it again afterwards if
        it was the one to open it.
        """
        identifier = self.identifier()
        if identifier is None:
            return {"ok": False, "reason": "Face recognition is not available on this machine."}

        started_here = not self.camera.running
        if started_here:
            self.camera.start()
        deadline = time.monotonic() + timeout_s
        embeddings: list[list[float]] = []
        avatar: bytes | None = None
        seq = -1
        try:
            while len(embeddings) < frames and time.monotonic() < deadline:
                frame = self.camera.latest()
                if frame is None or frame.seq == seq:
                    time.sleep(0.05)
                    continue
                seq = frame.seq
                embedding = identifier.embed(frame.image)
                if embedding is None:
                    continue
                embeddings.append(embedding)
                if avatar is None:
                    face = identifier.detect(frame.image)
                    if face is not None:
                        x, y, w, h = (int(v) for v in face[:4])
                        pad = int(0.25 * max(w, h))
                        crop = frame.image[
                            max(0, y - pad) : y + h + pad, max(0, x - pad) : x + w + pad
                        ]
                        if crop.size:
                            ok, buf = cv2.imencode(
                                ".jpg", cv2.resize(crop, (160, 160)), [cv2.IMWRITE_JPEG_QUALITY, 85]
                            )
                            avatar = buf.tobytes() if ok else None
        finally:
            if started_here:
                self.camera.stop()

        if not embeddings:
            return {"ok": False, "reason": "No face found. Sit facing the camera, with some light on you."}
        return {
            "ok": True,
            "embedding": identifier.average(embeddings),
            "frames": len(embeddings),
            "avatar": avatar,
        }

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
        self.affect.reset()
        self.camera.start()
        self._thread = threading.Thread(target=self._run, name="pipeline", daemon=True)
        self._thread.start()
        if self.face_enabled:
            self._face_stop = threading.Event()
            self._face_thread = threading.Thread(target=self._run_face, name="face", daemon=True)
            self._face_thread.start()

    def stop(self) -> None:
        """Release the camera and stop processing. `start()` works again after.

        The hand model is *not* closed here: MediaPipe landmarkers cannot be
        reopened, and keeping one idle costs only memory. `close()` disposes of
        it when the process shuts down.
        """
        thread, self._thread = self._thread, None
        face_thread, self._face_thread = self._face_thread, None
        self._stop.set()
        self._face_stop.set()
        if thread is not None:
            thread.join(timeout=2.0)
        if face_thread is not None:
            face_thread.join(timeout=2.0)
        self.camera.stop()
        self._publish_lost(time.monotonic())

    def close(self) -> None:
        """Shut down for good (process exit)."""
        self.stop()
        if self.tracker:
            self.tracker.close()
            self.tracker = None
        if self.face_tracker:
            self.face_tracker.close()
            self.face_tracker = None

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
            if isinstance(settings.get("arCard"), bool):
                self.set_ar_card(settings["arCard"])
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

    def _calibrate_gaze(self, action: str, msg: dict[str, Any]) -> dict[str, Any] | None:
        """The nine-dot gaze calibration (Phase IV item 8).

        The browser shows a dot, says where it is, and asks for samples; the
        features are computed here, because they come from the face mesh. After
        the last dot, `gaze_fit` solves for the mapping and hands the weights
        back so they can be saved in the user's profile.
        """
        from .interpretation.gaze import GazeCalibration, gaze_features

        if action == "gaze_reset":
            self._gaze_samples = []
            self.gaze.set_calibration(None)
            self._gaze_quiet_until = time.monotonic() + self.gaze_quiet_s
            return {"step": "gaze", "status": "ok", "detail": "reset"}

        if action == "gaze_set":
            weights = msg.get("weights")
            self.gaze.set_calibration(weights if isinstance(weights, list) else None)
            return None  # restoring a saved calibration is silent

        if action == "gaze":
            self._gaze_quiet_until = time.monotonic() + self.gaze_quiet_s
            screen = msg.get("screen") or {}
            try:
                target = (float(screen["x"]), float(screen["y"]))
            except (KeyError, TypeError, ValueError):
                return {"step": "gaze", "status": "fail", "detail": "bad target"}
            if not 0.0 <= target[0] <= 1.0 or not 0.0 <= target[1] <= 1.0:
                # The dot has to be where it says it is, in fractions of the
                # whole screen. A target outside that range means the browser
                # measured a box instead, and the whole fit would be skewed.
                return {"step": "gaze", "status": "fail", "detail": "target off screen"}
            features = self._gaze_features
            age = time.monotonic() - self._gaze_features_at
            if features is None or age > self.gaze_sample_max_age_s:
                return {"step": "gaze", "status": "fail", "detail": "face not visible"}
            self._gaze_samples.append((features, target))
            return {"step": "gaze", "status": "ok", "detail": f"{len(self._gaze_samples)} samples"}

        # gaze_fit: the eyes are done with, so the pen may come back at once.
        self._gaze_quiet_until = -1e9
        dots = len({target for _, target in self._gaze_samples})
        if len(self._gaze_samples) < self.gaze_min_samples or dots < self.gaze_min_dots:
            return {
                "step": "gaze",
                "status": "fail",
                "detail": f"only {len(self._gaze_samples)} samples from {dots} dots",
            }
        try:
            calibration = GazeCalibration.from_samples(
                self._gaze_samples, ridge=self.face_cfg.get("gaze", {}).get("ridge", 1e-3)
            )
        except (ValueError, Exception) as exc:  # noqa: BLE001 - a singular fit must not kill the wizard
            log.warning("gaze fit failed: %s", exc)
            return {"step": "gaze", "status": "fail", "detail": "could not fit"}

        # A fit always returns *something*. Measuring how far it lands from the
        # dots the person actually looked at is the only way to tell a usable
        # mapping from a useless one, and saying "calibrated" over a useless
        # one is how this feature came to look broken.
        error = fit_error(calibration, self._gaze_samples)
        if error > self.gaze_max_error:
            log.warning("gaze fit rejected: mean error %.3f of the screen", error)
            return {
                "step": "gaze",
                "status": "fail",
                "detail": f"too inaccurate ({error * 100:.0f}% of the screen off)",
                "error": round(error, 4),
            }
        self.gaze.set_calibration(calibration.weights)
        self._gaze_samples = []
        log.info("gaze calibrated: mean error %.1f%% of the screen", error * 100)
        return {
            "step": "gaze",
            "status": "ok",
            "detail": "fitted",
            "weights": calibration.weights,
            "error": round(error, 4),
        }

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
            if action in ("gaze", "gaze_fit", "gaze_set", "gaze_reset"):
                return self._calibrate_gaze(action, msg)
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
            if self.calibrating_gaze:
                # The eyes are being measured. A pen pointer or a hand gesture
                # arriving now can only do harm: it moves something on screen,
                # which is what the eyes follow, and it takes processor time
                # from the face thread. Nothing is detected and nothing is
                # reported until the dots are finished - including presence, or
                # "no pen for 20 s" would pause the app in the middle of it.
                last_t = time.monotonic()
                self._stand_down(last_t)
                continue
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
            if self.cards_enabled:
                self._watch_cards(frame.image, now)
            luminance = self._update_lighting(frame.image)
            self.context.observe(
                luminance=luminance,
                pen=step.pen,
                hand=step.hand,
                pointer_present=step.pointer is not None,
                face_present=self._face_seen,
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

        **The organ card is the only anchor.** It used to try an ArUco marker,
        then the card, then the open palm. Three ways to fail is not three ways
        to succeed: the palm pose is inherently rough and wobbled badly, the
        marker is a second object to carry, and having the organ silently
        change which of the three it was following made a bad pose impossible
        to diagnose. The card is the object the student is already holding, it
        gives a true 6-DoF pose from its four corners, and its real size is
        known - so the organ is drawn life-size and turns when the card turns.

        The card search only runs when the viewer asks to follow the card. By
        default the organ stands still in the picture, and all this sends is
        the video behind it.
        """
        # With nothing in view the filter coasts for a moment and then lets go:
        # the organ never lingers on a card that is no longer there.
        pose = self.anchor_filter.update(self._card_pose(bgr), now_hint) if self.ar_follow_card else None
        if pose is None:
            self._ar_card_organ = None
        self._anchor = (
            ARAnchor(
                source=pose.source,  # type: ignore[arg-type]
                position=pose.position,
                quaternion=pose.quaternion,
                size_m=pose.size_m,
                conf=pose.conf,
                id=pose.id,
                organ=self._ar_card_organ,
            )
            if pose
            else None
        )

        if now_hint >= self._next_ar_frame:
            self._next_ar_frame = now_hint + self.ar_stream_period
            small = cv2.resize(bgr, self.ar_stream_size, interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, self.ar_stream_quality])
            self._ar_frame = buf.tobytes() if ok else None

    def _card_pose(self, bgr: Any) -> Any | None:
        """An organ card held up, as an AR anchor.

        The classifier names the card, which tells the colour gate which hue to
        look for; the gate returns the four corners; `solvePnP` turns those into
        a pose. The organ shown is whichever card is being held, so a teacher
        can change organs mid-lecture by picking up a different card.
        """
        if not self.cards.ready:
            return None
        found = self.cards.predict(bgr)
        if found is None or found.quad is None or found.conf < self.cards.cfg.conf:
            return None
        self._ar_card_organ = found.organ
        return pose_from_quad(found.quad, bgr.shape, self.cards.quad_cfg)

    @property
    def ar_card_organ(self) -> str | None:
        """Which card the AR view is currently anchored to, if any."""
        return getattr(self, "_ar_card_organ", None)

    def ar_jpeg(self) -> bytes | None:
        """Latest clean camera frame for the AR background, or None when AR is off."""
        return self._ar_frame if self.ar_enabled else None

    def set_ar(self, enabled: bool) -> None:
        if enabled == self.ar_enabled:
            return
        self.ar_enabled = enabled
        self.anchor_filter.reset()
        self._ar_card_organ = None
        self._anchor = None
        self._ar_frame = None
        self._next_ar_frame = 0.0
        log.info("AR view %s", "on" if enabled else "off")

    def set_ar_card(self, follow: bool) -> None:
        """Follow the organ card, or leave the organ standing where it is."""
        if follow == self.ar_follow_card:
            return
        self.ar_follow_card = follow
        self.anchor_filter.reset()
        self._ar_card_organ = None
        self._anchor = None

    def _watch_strokes(self, step: Step, now: float) -> None:
        """Feed both trajectories to the $1 watchers (item 5).

        The object trajectory is the pointer in screen space - already mapped
        and smoothed, so a stroke means the same thing wherever the interaction
        box sits. The skeleton trajectory is the gesture hand's wrist in frame
        space.

        The skeleton is followed **only while the hand is open**. A sweep is
        made with an open hand; a fist moving sideways is rotating the model,
        and must never be read as "go back". A frame or two of another pose
        (motion blur) is ridden through like any dropped frame.

        With one hand up and no pen, that hand is both the pointer and the
        gesture hand, and it is followed for sweeps too. The two watchers know
        different strokes - the pen draws shapes, the hand sweeps lines - so one
        movement cannot fire twice.
        """
        pen_point = (step.pointer.x, step.pointer.y) if step.pointer else None
        event = self.pen_strokes.push(pen_point, now)
        if event:
            self._actions.append(event)

        wrist = None
        if step.ndh_obs is not None and step.ndh.pose == "open":
            lm = step.ndh_obs.landmarks
            wrist = (float(lm[0][0]), float(lm[0][1]))
        event = self.hand_strokes.push(wrist, now)
        if event:
            self._actions.append(event)

    def _watch_cards(self, bgr: Any, now: float) -> None:
        """Item 2: is an organ card being held up to the camera.

        The detector reports only the frame on which it is sure, so there is
        one event per card shown and nothing to debounce here.
        """
        found = self.cards.update(bgr, now)
        if found is None:
            return
        log.info("organ card: %s (%.2f)", found.organ, found.conf)
        with self._lock:
            self._card_events.append(
                CardEvent(ts=now, organ=found.organ, conf=found.conf, box=found.box)
            )

    def drain_cards(self) -> list[CardEvent]:
        with self._lock:
            events, self._card_events = self._card_events, []
        return events

    def set_cards(self, enabled: bool) -> None:
        """Switch the organ-card detector on for the screens that use it."""
        if enabled == self.cards_enabled:
            return
        self.cards_enabled = enabled
        # A screen that starts watching should not inherit "a card is still in
        # shot" from the screen before it.
        self.cards.rearm()
        log.info("organ-card detector %s", "on" if enabled else "off")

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
        """Camera gone: report nobody there, and nothing tracked."""
        self.context.observe(pen="lost", hand="lost", pointer_present=False, now=t)
        self._preview = None
        self._stand_down(t)

    def _stand_down(self, t: float) -> None:
        """Cancel any gesture in progress and report no pen and no hand."""
        with self._lock:
            step = self.interpreter.step([], t)
            self._events.extend(step.events)
            self._state = FrameState()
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
