# Item 4 — Object detection & tracking using YOLO (1 mark)

> **What the brief asks:** *"Object Detection & Tracking using YOLO."*

**Status: code built and tested (23 tests). One step is yours: the trained
model.** Until a model exists the app runs in colour mode, says so on the boot
screen, and nothing breaks — see §5.

---

## 1. What changed, and why it is better

Phase I used a pen with a **neon-green cap**, detected by colour thresholding.
Phase IV detects **any ordinary pen** with YOLO. That is a better product — a
student uses the pen already in their hand, with no tape and no special
equipment — and it is what makes this item genuine object detection rather than
colour thresholding wearing a hat.

Colour mode is kept as an option in Settings for anyone who *does* tape a cap
on, so none of the M2 work is wasted and the report can compare the two
detectors on the same task.

---

## 2. Three steps per frame

```
frame ──► 1. DETECT ──────► 2. TRACK ────────► 3. TIP ──────► pointer
          letterbox          associate boxes    the end of
          + cv2.dnn          by overlap,        the box away
          + NMS              coast on misses    from the hand
```

### The runtime needs nothing new

Inference runs on **`cv2.dnn`**, which reads an exported ONNX model directly.
OpenCV is already a dependency, so the app needs no PyTorch, no ONNX Runtime
and no CUDA install — the single thing most likely to eat a day. Training still
happens with Ultralytics on the GPU; only the exported `.onnx` ships.

```python
self.net = cv2.dnn.readNetFromONNX(str(self.model_path))
...
blob = cv2.dnn.blobFromImage(padded, 1 / 255.0, (self.imgsz, self.imgsz), swapRB=True, crop=False)
self.net.setInput(blob)
raw = self.net.forward()
```

If this OpenCV build has a CUDA backend it is used, otherwise CPU, and the
choice is logged. Pascal (the GTX 1050 Ti) is very slow at FP16, so everything
stays FP32.

### Decoding: the part that is easy to get wrong

A YOLOv8/v11 export has shape `(1, 4 + classes, anchors)` — centre x, centre y,
width, height, then one score per class, in *letterboxed* pixels. With one `pen`
class that is `(1, 5, N)`:

```python
pred = np.squeeze(raw)
if pred.shape[0] < pred.shape[1]:
    pred = pred.T                      # (attributes, anchors) -> one row per anchor
scores = pred[:, 4:].max(axis=1)
keep = scores >= conf_threshold
...
x1 = (cx - w / 2 - pad[0]) / scale     # undo the padding, then the scale
y1 = (cy - h / 2 - pad[1]) / scale
indices = cv2.dnn.NMSBoxes(rects, scores, conf_threshold, nms_threshold)
```

Non-maximum suppression collapses the several boxes a detector always returns
for one object into the best one.

### Tracking: identity, and coasting through misses

```python
class BoxTracker:
    """Keeps box identity across frames, and coasts through missed detections."""
```

Each frame's boxes are matched to the previous frame's **by overlap (IoU)**,
greedily — with at most a pen or two in view, the Hungarian algorithm buys
nothing and costs a dependency. A matched track keeps its id and updates its
velocity. An **unmatched track keeps moving at its last velocity** for a few
frames before being dropped:

```python
else:
    track.misses += 1
    vx, vy = track.velocity
    track.box = (track.box[0] + vx, track.box[1] + vy, track.box[2] + vx, track.box[3] + vy)
```

That coasting is not a nicety. Without it a single missed detection makes the
pointer blink out, which resets the dwell timer and loses the selection the user
was halfway through making.

### The tip: a box is not a pointer

YOLO gives a box around the **whole pen**; the pointer is its **tip**. A pen is
held near one end, so the tip is the far end:

```python
def tip_from_box(box, wrists):
    """Cast a ray from the box centre directly away from the nearest wrist and
    take the point where it leaves the box."""
    anchor = min(wrists, key=lambda w: math.dist((cx, cy), w)) if wrists else (0.5, 1.2)
    dx, dy = cx - anchor[0], cy - anchor[1]
    ...
    t = min(hw / abs(dx), hh / abs(dy))     # scale until the ray touches an edge
    return (cx + dx * t, cy + dy * t)
```

With no hand in view there is no "away", so it falls back to the box corner
furthest from the bottom centre of the frame, which is where a hand usually
enters it. This is a few pixels coarser than a coloured-tip centroid, which the
existing One-Euro filter and target magnetism absorb.

The hands are already computed earlier in the same frame, so passing them costs
nothing:

```python
wrists = [(float(h.landmarks[0][0]), float(h.landmarks[0][1])) for h in hands]
pen = self.pen_detector.detect(frame.image, wrists)
```

---

## 3. Choosing a detector

`pen.detector` in `config/default.yaml` is `auto | yolo | color`:

```python
if kind in ("auto", "yolo"):
    try:
        self.pen_detector = YoloPenDetector(model, ycfg)
        self._pen_kind = "yolo"
        return
    except (FileNotFoundError, RuntimeError) as exc:
        level = log.warning if kind == "yolo" else log.info
        level("%s; using colour mode instead", exc)
self.pen_detector = ColorTipDetector(...)
```

`auto` prefers YOLO and falls back to colour when no model has been trained,
saying so once. The boot screen already reports which one is live, and Settings
already offers all three — that wiring has existed since M2.

---

## 4. Getting the model: what is left to do

**1. Frames.** Start from a public labelled "pen" dataset (Roboflow Universe has
several with thousands of images), then add ~150 of your own so it works in your
room with your webcam:

```bash
cd backend
uv run python tools/capture_pen_dataset.py --out datasets/pen/raw --count 150
```

The tool prompts you to vary what matters: two or three pens, both hands,
40–100 cm, lamp light and daylight and a deliberately dim set, fingers covering
part of the pen, steep angles, motion blur, cluttered backgrounds. Those are the
cases a public dataset will not have from *your* camera, and the cases colour
thresholding fails on.

**2. Labels.** Upload to Roboflow, draw a box round the pen in each frame, merge
the public dataset, export in **YOLOv8** format.

**3. Train and export** (needs Ultralytics + PyTorch, on the machine with the
GPU; the app needs neither):

```bash
uv pip install "torch==2.14.0" "torchvision==0.29.0" --index-url https://download.pytorch.org/whl/cu126
uv pip install ultralytics
uv run python tools/train_pen.py --data datasets/pen/data.yaml --epochs 80
```

It trains, prints mAP50 (**target ≥ 0.85**, SPEC §7.2), exports ONNX at 416 px
and copies it to `models/pen_yolo.onnx`. The app picks it up on the next start.

---

## 5. How to test it

```bash
cd backend && uv run pytest tests/test_yolo_pen.py -v   # 23 tests
```

The network itself needs a trained model and a real pen; **everything around it
is tested**, because that is where the bugs are: letterboxing is square and
undistorted and round-trips a point; decoding maps a box back to frame
coordinates, drops low scores, suppresses duplicates, keeps two separate pens,
and survives a transposed or empty output; the tip lies on the box boundary and
points away from the *nearest* hand; a moving pen keeps its track id, a track
coasts through a missed frame and is dropped after too many, and a second pen
gets its own id.

Plus the honest one: **a missing model raises a message that names the fix**,
and `auto` quietly uses colour instead.

## 6. What is NOT done

The trained model. It needs the physical pen, labelled photos and a GPU run —
hours of human work that cannot be faked from here. Everything the model plugs
into is written, tested and waiting for the file.
