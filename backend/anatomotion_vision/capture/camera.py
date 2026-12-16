"""L0 capture: one thread keeps only the newest camera frame (SPEC §7.4).

Consumers call `latest()` and get the newest frame plus a sequence number;
stale frames are dropped, never queued. The thread survives unplug/replug by
reopening the device every `retry_s` seconds.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from . import v4l2

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Frame:
    image: np.ndarray  # BGR, mirrored (selfie view) if `mirror` is set
    seq: int
    t_capture: float  # time.monotonic() when the frame was read


class Camera:
    def __init__(self, config: dict[str, Any]) -> None:
        self.index: int = config.get("index", 0)
        self.width: int = config.get("width", 1280)
        self.height: int = config.get("height", 720)
        self.fps: int = config.get("fps", 30)
        self.mirror: bool = config.get("mirror", True)
        self.exposure: float | None = config.get("exposure")  # None = camera auto exposure
        # Stop auto exposure from dropping the frame rate in dim light (darker image, steady fps).
        self.fixed_framerate: bool = config.get("fixed_framerate", True)
        self._saved_priority: int | None = None
        self.retry_s: float = config.get("retry_s", 2.0)

        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._frame: Frame | None = None
        self._seq = 0
        self._connected = False
        self._stop = threading.Event()
        # Created in start(), cleared in stop(): a Thread cannot be restarted, and
        # the camera is opened and released each time a study session begins and
        # ends (the device LED must be off while nobody is studying).
        self._thread: threading.Thread | None = None

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """Open the device and begin capturing. Safe to call when already running."""
        if self.running:
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="camera", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Release the device. Safe to call twice; `start()` works again after."""
        thread, self._thread = self._thread, None
        self._stop.set()
        if thread is not None:
            thread.join(timeout=2.0)
        self._connected = False
        with self._cond:
            self._frame = None  # never serve a stale frame after a restart
            self._cond.notify_all()

    def latest(self) -> Frame | None:
        with self._lock:
            return self._frame

    def wait_newer(self, seq: int, timeout: float) -> Frame | None:
        """Block until a frame newer than `seq` exists (or timeout)."""
        with self._cond:
            self._cond.wait_for(
                lambda: self._frame is not None and self._frame.seq > seq, timeout=timeout
            )
            frame = self._frame
        return frame if frame is not None and frame.seq > seq else None

    # ---- thread -----------------------------------------------------------

    def _open(self) -> cv2.VideoCapture | None:
        cap = cv2.VideoCapture(self.index, cv2.CAP_V4L2)
        if not cap.isOpened():
            cap.release()
            return None
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        # Don't set CAP_PROP_BUFFERSIZE=1: on V4L2 it halves the frame rate.
        # This thread reads continuously, so the driver queue stays empty anyway.
        if self.exposure is not None:
            cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)  # V4L2: 1 = manual
            cap.set(cv2.CAP_PROP_EXPOSURE, self.exposure)
        if self.fixed_framerate and self.exposure is None:
            prio = v4l2.get_ctrl(self.index, v4l2.CID_EXPOSURE_AUTO_PRIORITY)
            if prio is not None and v4l2.set_ctrl(self.index, v4l2.CID_EXPOSURE_AUTO_PRIORITY, 0):
                self._saved_priority = prio
        ok, _ = cap.read()
        if not ok:
            self._release(cap)
            return None
        log.info(
            "camera %d open: %dx%d @ %.0f fps",
            self.index,
            cap.get(cv2.CAP_PROP_FRAME_WIDTH),
            cap.get(cv2.CAP_PROP_FRAME_HEIGHT),
            cap.get(cv2.CAP_PROP_FPS),
        )
        return cap

    def _run(self) -> None:
        cap: cv2.VideoCapture | None = None
        while not self._stop.is_set():
            if cap is None:
                cap = self._open()
                if cap is None:
                    if self._connected or self._seq == 0:
                        log.warning("camera %d not available, retrying every %.0fs", self.index, self.retry_s)
                    self._connected = False
                    self._stop.wait(self.retry_s)
                    continue
                self._connected = True
            ok, image = cap.read()
            if not ok:
                log.warning("camera %d read failed (unplugged?)", self.index)
                self._release(cap)
                cap = None
                self._connected = False
                continue
            t = time.monotonic()
            if self.mirror:
                image = cv2.flip(image, 1)
            with self._cond:
                self._seq += 1
                self._frame = Frame(image=image, seq=self._seq, t_capture=t)
                self._cond.notify_all()
        if cap is not None:
            self._release(cap)

    def _release(self, cap: cv2.VideoCapture) -> None:
        """Release the device and restore any control we changed, so other apps aren't affected."""
        if self._saved_priority is not None:
            v4l2.set_ctrl(self.index, v4l2.CID_EXPOSURE_AUTO_PRIORITY, self._saved_priority)
            self._saved_priority = None
        cap.release()
