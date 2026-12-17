"""YOLO pen detection and tracking (Phase IV item 4).

Detects **any** ordinary pen, not a pen with a coloured cap, so a student can
use the pen already in their hand. That is a better product, and it is also
what makes this item real object detection rather than colour thresholding.

**Inference runs on `cv2.dnn`**, which reads an exported ONNX model directly.
OpenCV is already a dependency, so the runtime needs no PyTorch, no ONNX
Runtime and no CUDA install - the thing most likely to eat a day. Training
still happens with Ultralytics on the GPU (`tools/train_pen.py`); only the
exported `.onnx` file is needed here.

Three steps per frame:

1. **Detect.** Letterbox the frame to the model's input size, run the network,
   decode the YOLOv8/v11 output and run non-maximum suppression.
2. **Track.** Associate this frame's boxes with the previous frame's by
   overlap, so each pen keeps a stable track id, and let a track coast on its
   own velocity through a few missed frames instead of blinking out.
3. **Find the tip.** A detection box is the whole pen; the pointer is its tip.
   The tip is the point where the box boundary is crossed by a ray from the box
   centre pointing *away from the hand holding it* - see :func:`tip_from_box`.

If the model file is missing, or OpenCV cannot read it, construction raises and
the pipeline falls back to colour mode with a clear message. Nothing crashes
because a model was not trained yet.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import cv2
import numpy as np

from .base import PenCandidate

log = logging.getLogger(__name__)

Box = tuple[float, float, float, float]  # x1, y1, x2, y2 in normalized image coords


# ---- geometry ------------------------------------------------------------------


def letterbox(bgr: np.ndarray, size: int) -> tuple[np.ndarray, float, float, float]:
    """Resize keeping the aspect ratio and pad to a square.

    Returns the padded image plus the scale and padding needed to map model
    coordinates back to the original frame.
    """
    h, w = bgr.shape[:2]
    scale = min(size / w, size / h)
    nw, nh = int(round(w * scale)), int(round(h * scale))
    resized = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_LINEAR)
    out = np.full((size, size, 3), 114, dtype=bgr.dtype)
    dx, dy = (size - nw) // 2, (size - nh) // 2
    out[dy : dy + nh, dx : dx + nw] = resized
    return out, scale, float(dx), float(dy)


def iou(a: Box, b: Box) -> float:
    """Intersection over union of two boxes."""
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0:
        return 0.0
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return inter / (area_a + area_b - inter)


def tip_from_box(box: Box, wrists: list[tuple[float, float]] | None) -> tuple[float, float]:
    """Where the pen's tip is, given its bounding box and the hands in view.

    A pen is held near one end, so the tip is the far end: cast a ray from the
    box centre directly away from the nearest wrist and take the point where it
    leaves the box. With no hand in view there is no "away", so fall back to the
    box corner furthest from the bottom centre of the frame, which is where a
    hand usually enters it.

    This is a few pixels coarser than a coloured-tip centroid, which the
    One-Euro filter and the target magnetism absorb.
    """
    x1, y1, x2, y2 = box
    cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    hw, hh = max((x2 - x1) / 2, 1e-6), max((y2 - y1) / 2, 1e-6)

    anchor: tuple[float, float] | None = None
    if wrists:
        anchor = min(wrists, key=lambda w: math.dist((cx, cy), w))
    if anchor is None:
        # No hand: assume it came from the bottom centre of the frame.
        anchor = (0.5, 1.2)

    dx, dy = cx - anchor[0], cy - anchor[1]
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return (cx, y1)  # degenerate: take the top of the box
    dx, dy = dx / length, dy / length

    # Scale the ray until it touches the box edge (whichever it reaches first).
    t = min(hw / abs(dx) if abs(dx) > 1e-9 else math.inf, hh / abs(dy) if abs(dy) > 1e-9 else math.inf)
    return (cx + dx * t, cy + dy * t)


# ---- decoding the network output -------------------------------------------------


def decode_predictions(
    raw: np.ndarray,
    *,
    frame_w: int,
    frame_h: int,
    scale: float,
    pad: tuple[float, float],
    conf_threshold: float,
    nms_threshold: float,
) -> list[tuple[Box, float]]:
    """Turn a YOLOv8/v11 ONNX output into boxes in normalized frame coordinates.

    The export has shape ``(1, 4 + classes, anchors)``: centre x, centre y,
    width, height, then one score per class, all in letterboxed pixels. With a
    single `pen` class that is ``(1, 5, N)``. Transposing gives one row per
    anchor, which is the shape OpenCV's NMS wants.
    """
    pred = np.squeeze(raw)
    if pred.ndim != 2:
        return []
    if pred.shape[0] < pred.shape[1]:
        pred = pred.T  # (attributes, anchors) -> (anchors, attributes)
    if pred.shape[1] < 5:
        return []

    scores = pred[:, 4:].max(axis=1)
    keep = scores >= conf_threshold
    if not np.any(keep):
        return []
    rows = pred[keep]
    scores = scores[keep]

    cx, cy, w, h = rows[:, 0], rows[:, 1], rows[:, 2], rows[:, 3]
    # Undo the letterbox: remove the padding, then the scale.
    x1 = (cx - w / 2 - pad[0]) / scale
    y1 = (cy - h / 2 - pad[1]) / scale
    bw, bh = w / scale, h / scale

    rects = [[float(x1[i]), float(y1[i]), float(bw[i]), float(bh[i])] for i in range(len(scores))]
    indices = cv2.dnn.NMSBoxes(rects, scores.astype(float).tolist(), conf_threshold, nms_threshold)
    if indices is None or len(indices) == 0:
        return []

    out: list[tuple[Box, float]] = []
    for i in np.asarray(indices).flatten():
        x, y, bw_i, bh_i = rects[int(i)]
        box = (
            max(0.0, x / frame_w),
            max(0.0, y / frame_h),
            min(1.0, (x + bw_i) / frame_w),
            min(1.0, (y + bh_i) / frame_h),
        )
        if box[2] > box[0] and box[3] > box[1]:
            out.append((box, float(scores[int(i)])))
    return out


# ---- tracking ---------------------------------------------------------------------


@dataclass
class Track:
    id: int
    box: Box
    velocity: tuple[float, float] = (0.0, 0.0)
    misses: int = 0
    hits: int = 1
    history: list[Box] = field(default_factory=list)

    @property
    def center(self) -> tuple[float, float]:
        return ((self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2)


class BoxTracker:
    """Keeps box identity across frames, and coasts through missed detections.

    Association is greedy by overlap, which is enough when there is at most a
    pen or two in view: the alternative (the Hungarian algorithm) buys nothing
    here and costs a dependency.

    A track that is not matched keeps moving at its last velocity for a few
    frames before being dropped. Without that, one missed detection makes the
    pointer blink out and the dwell timer reset.
    """

    def __init__(self, iou_threshold: float = 0.2, max_misses: int = 5) -> None:
        self.iou_threshold = iou_threshold
        self.max_misses = max_misses
        self.tracks: list[Track] = []
        self._next_id = 1

    def update(self, detections: list[Box]) -> list[Track]:
        unmatched = list(range(len(detections)))
        for track in self.tracks:
            best, best_iou = -1, self.iou_threshold
            for j in unmatched:
                score = iou(track.box, detections[j])
                if score > best_iou:
                    best, best_iou = j, score
            if best >= 0:
                box = detections[best]
                old = track.center
                track.box = box
                track.velocity = (track.center[0] - old[0], track.center[1] - old[1])
                track.misses = 0
                track.hits += 1
                unmatched.remove(best)
            else:
                track.misses += 1
                vx, vy = track.velocity
                track.box = (track.box[0] + vx, track.box[1] + vy, track.box[2] + vx, track.box[3] + vy)

        self.tracks = [t for t in self.tracks if t.misses <= self.max_misses]
        for j in unmatched:
            self.tracks.append(Track(self._next_id, detections[j]))
            self._next_id += 1
        # Steadiest first: a long-lived track outranks one that just appeared.
        self.tracks.sort(key=lambda t: (t.misses, -t.hits))
        return self.tracks


# ---- the detector --------------------------------------------------------------------


class YoloPenDetector:
    kind: Literal["color", "yolo"] = "yolo"

    def __init__(self, model_path: Path, config: dict[str, Any] | None = None) -> None:
        cfg = dict(config or {})
        self.model_path = Path(model_path)
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"pen model not found: {self.model_path}. Train one with tools/train_pen.py, "
                "or set pen.detector: color in config/default.yaml."
            )
        try:
            self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
        except cv2.error as exc:  # pragma: no cover - depends on the file on disk
            raise RuntimeError(f"could not read {self.model_path}: {exc}") from exc

        self.imgsz: int = cfg.get("imgsz", 416)
        self.conf_threshold: float = cfg.get("conf", 0.35)
        self.nms_threshold: float = cfg.get("nms", 0.45)
        self.max_candidates: int = cfg.get("max_candidates", 4)
        self.tracker = BoxTracker(cfg.get("iou", 0.2), cfg.get("max_misses", 5))
        self._use_gpu = bool(cfg.get("gpu", True)) and self._try_cuda()
        log.info(
            "YOLO pen detector: %s at %dpx on %s",
            self.model_path.name,
            self.imgsz,
            "GPU" if self._use_gpu else "CPU",
        )

    def _try_cuda(self) -> bool:
        """Use OpenCV's CUDA backend when this build has one; CPU otherwise."""
        try:
            if cv2.cuda.getCudaEnabledDeviceCount() < 1:
                return False
            self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_CUDA)
            # Pascal (GTX 1050 Ti) is very slow at FP16, so stay in FP32.
            self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CUDA)
            return True
        except (AttributeError, cv2.error):
            return False

    def detect(self, bgr: np.ndarray, wrists: list[tuple[float, float]] | None = None) -> list[PenCandidate]:
        h, w = bgr.shape[:2]
        padded, scale, dx, dy = letterbox(bgr, self.imgsz)
        blob = cv2.dnn.blobFromImage(padded, 1 / 255.0, (self.imgsz, self.imgsz), swapRB=True, crop=False)
        self.net.setInput(blob)
        raw = self.net.forward()

        found = decode_predictions(
            raw,
            frame_w=w,
            frame_h=h,
            scale=scale,
            pad=(dx, dy),
            conf_threshold=self.conf_threshold,
            nms_threshold=self.nms_threshold,
        )
        scores = {box: score for box, score in found}
        tracks = self.tracker.update([box for box, _ in found])

        candidates: list[PenCandidate] = []
        for track in tracks[: self.max_candidates]:
            box = track.box
            area = max(0.0, (box[2] - box[0])) * max(0.0, (box[3] - box[1]))
            # A coasting track is less trustworthy the longer it has coasted.
            conf = scores.get(box, 0.5) * (1.0 - track.misses / (self.tracker.max_misses + 1))
            candidates.append(PenCandidate(tip=tip_from_box(box, wrists), area=area, conf=round(conf, 3)))
        return candidates
