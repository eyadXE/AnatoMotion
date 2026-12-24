# Item 5 — Action recognition with $1, for objects and skeleton (1 mark)

> **What the brief asks:** *"Action Recognition using $1 for both Objects and
> Skeleton."* So: the $1 recognizer, applied to a tracked **object** and to a
> tracked **skeleton**.

**Status: built.** 38 dedicated backend tests, 3 Playwright tests, all green.

---

## 1. What it does

You **draw a shape in the air** and the app runs a command. Six strokes, four
drawn with the pen (the object) and two swept with the hand (the skeleton):

| Stroke | Drawn with | Default action |
|---|---|---|
| **◯** circle | pen — *object* | Reset the view |
| **✓** tick | pen — *object* | Confirm / submit |
| **✗** cross | pen — *object* | Clear the selection |
| **?** question mark | pen — *object* | What can I do here? |
| **→** sweep right | hand — *skeleton* | Previous structure |
| **←** sweep left | hand — *skeleton* | Next structure |

Both halves of the rubric are covered by **one recogniser reading two
trajectories**: the pen tip in screen space, and the gesture hand's wrist in
frame space.

---

## 2. The algorithm

Wobbrock, Wilson & Li, *"Gestures without libraries, toolkits or training: a $1
recognizer for user interface prototypes"*, UIST 2007. Implemented from the
paper in [`actions/dollar.py`](../../backend/anatomotion_vision/interpretation/actions/dollar.py)
— about 120 lines, no dependencies, no training data, no machine learning.

A drawn path and a stored template are made comparable by four normalisations:

```
raw path ──► 1. resample ──► 2. rotate ──► 3. scale ──► 4. translate ──► compare
             64 even points   indicative    reference    centroid to
             (drops speed)    angle to 0°   square       the origin
                              (drops        (drops       (drops
                               rotation)     size)        position)
```

```python
def normalize(points, rotation_invariant=True):
    pts = resample(points)                                  # 1
    if rotation_invariant:
        pts = rotate_by(pts, -indicative_angle(pts))        # 2
    pts = scale_to_square(pts)                              # 3
    return translate_to_origin(pts)                         # 4
```

**Matching** is then the average distance between corresponding points. The
indicative-angle step leaves a little rotation error behind, so the paper
searches ±45° for the best fit — using a **golden section search**, because the
distance-versus-angle curve has a single minimum in that window, so the right
angle is found in about ten evaluations instead of sweeping hundreds:

```python
def distance_at_best_angle(points, template):
    lo, hi = -ANGLE_RANGE, ANGLE_RANGE
    x1 = PHI * lo + (1 - PHI) * hi;  f1 = distance_at_angle(points, template, x1)
    x2 = (1 - PHI) * lo + PHI * hi;  f2 = distance_at_angle(points, template, x2)
    while abs(hi - lo) > ANGLE_PRECISION:
        if f1 < f2: hi, x2, f2 = x2, x1, f1; x1 = PHI * lo + (1 - PHI) * hi; f1 = ...
        else:       lo, x1, f1 = x1, x2, f2; x2 = (1 - PHI) * lo + PHI * hi; f2 = ...
    return min(f1, f2)
```

The distance becomes a 0–1 score against the longest distance possible inside
the reference square, and anything below **0.80** is ignored.

### Two deliberate departures from the paper

**1. Rotation invariance is per template.** Step 2 makes recognition rotation
invariant — which is exactly *wrong* for a gesture whose direction is its
meaning. A sweep right and a sweep left are the same shape; only direction
separates them. So each template carries a flag:

```python
Template("sweep_right", SWEEP_RIGHT, rotation_invariant=False)
```

With the flag off, the indicative-angle rotation is skipped and only the small
±45° search applies, so the two sweeps stay distinct. The paper raises this case
in its discussion of rotation invariance.

**2. One-dimensional gestures are scaled uniformly.** Stretching a nearly
straight stroke to fill a square magnifies the hand tremor across its thin
axis — a 2 % wobble on a long sweep becomes a 50 % wobble, and the stroke stops
looking like a line. (This was not a theory: before the fix, a realistically
wobbly sweep scored **0.71** and was rejected.) So:

```python
if min(width, height) / longest < THIN_RATIO:   # 0.30
    factor = size / longest
    return [(p[0] * factor, p[1] * factor) for p in points]   # keep the aspect ratio
```

Templates and candidates both pass through the same function, so they stay
comparable.

### The templates are generated, not typed

[`actions/templates.py`](../../backend/anatomotion_vision/interpretation/actions/templates.py)
builds each shape from arcs and lines, so they are exact, reproducible and easy
to re-tune:

```python
CIRCLE   = _arc(0.5, 0.5, 0.5, -90, 270, 40)                       # closed circle
CHECK    = _polyline([(0.0, 0.45), (0.30, 0.95), (1.0, 0.0)], 16)  # a tick
CROSS    = _polyline([(0, 0), (1, 1), (1, 0), (0, 1)], 14)         # an X in one stroke
QUESTION = _arc(0.5, 0.33, 0.33, 180, -40, 26) + _line((0.5, 0.62), (0.5, 1.0), 10)
```

---

## 3. Where a stroke starts and stops

Air drawing has no pen-down event. Two mechanisms decide, in
[`actions/strokes.py`](../../backend/anatomotion_vision/interpretation/actions/strokes.py):

**1. Scope.** A stroke is only looked for when the current screen *binds* one.
The frontend already tells the backend which gestures a screen listens for; it
now sends `activeStrokes` the same way. On a screen with no stroke bindings,
nothing is even buffered — so there is nothing to misfire, and the on-screen
legend still cannot lie about what works.

**2. Settling.** Within such a screen, a candidate ends when the trajectory has
travelled far enough, lasted long enough, and then **stopped moving** for a
short settle time. That matches how people draw in the air: a shape, then a
pause.

```python
tail = self._points[i:]                       # the samples inside the settle window
speed = path_length(tail) / elapsed
return i if speed < self.still_speed else None
```

Returning the *index* matters, and was a real bug when it did not: the closing
pause must not be classified as part of the shape. Left in, it piles a third of
the resampled points on top of each other, and a straight sweep stops looking
like a line.

A refractory window then stops one drawn shape firing twice.

### The viewer is the one place strokes stay off

In the viewer, pinch and fist already mean zoom and rotate, so air-drawing waits
behind the **✎ Air commands** tool. Everywhere else — library, settings, about,
dialogs, the quiz result — strokes are always on, because nothing there can be
confused with them. That is a judgement about *conflict*, made once, and visible
on screen because the legend is generated from the bindings.

---

### Fixed after real use: where a stroke starts, and dropped frames

No stroke was recognised in any real session. A simulation found two causes. The
move to the starting point was glued onto every shape, because nobody pauses
first: 0 circles in 40. And one dropped frame threw the stroke away: 6 in 40 with
3 % of frames lost. Now every point in the last three seconds is tried as a
start and the best match wins, and gaps under `gap_s` (0.3 s) are ridden through.
Both cases: 40 in 40, with no false strokes in a minute of ordinary pointing.

The app also shows the pen's path as fading ink while strokes are listened for,
flashes the symbol in green when one is recognised, and gives a hint for a near
miss (`near_miss` 0.65 up to `min_score`). A straight move is never a near miss.

### Sweeps are Back and Forward

On every screen but the quiz, calibration and welcome, an open-hand sweep **left
goes back** and **right goes forward** (`ui/Screen.tsx`, `store.forward()`). The
hand watcher follows the wrist only while the hand is open, accepts a sweep that
ends with the hand dropping or leaving the camera (`search_end`), and needs it to
be quick (`min_speed`) and level (`max_slope`). With one hand and no pen, that
hand sweeps too: the pen and hand watchers know different strokes, so one movement
cannot fire twice.

## 4. Code map

| File | What |
|---|---|
| `interpretation/actions/dollar.py` | the recognizer: resample, rotate, scale, translate, golden-section match |
| `interpretation/actions/templates.py` | the six templates, generated from arcs and lines |
| `interpretation/actions/strokes.py` | buffering, segmentation, scope and the refractory window |
| `pipeline.py` → `_watch_strokes` | feeds the pen tip and the NDH wrist to two watchers |
| `transport/protocol.py` → `action_message` | the new `action` message (`name`, `source`, `score`) |
| `frontend/src/input/bindings.ts` | `B.stroke(...)`, `activeStrokeNames()`, `dispatchAction()` |
| `backend/config/default.yaml` → `actions:` | every threshold, tunable without touching code |

---

## 5. How to test it

```bash
cd backend  && uv run pytest tests/test_dollar.py -v   # 38 tests
cd frontend && npx playwright test strokes             # 3 tests
```

The backend tests cover each normalisation step on its own (resampling gives
even spacing *along the path*; scaling fits the square; a thin stroke is **not**
stretched; translation centres the centroid), then recognition (every stroke
recognises itself above 0.97; a wobbly hand-drawn version above 0.80; size,
position and start angle do not matter; direction separates the two sweeps; a
scribble scores below the threshold), then segmentation (nothing fires mid
stroke; a screen that binds no strokes buffers nothing; only bound strokes can
fire; losing the pointer abandons the stroke; a twitch is not a stroke; the
refractory window stops a double fire).

In the browser, the dev adapter maps **keys 1–6** to the six strokes, so the
wiring can be tested without a camera.

## 6. Demo script

1. `scripts/dev.sh` and sign in as a student.
2. There is no back gesture: it was removed as unreliable. *Back* is a button.
3. Open an organ → press **✎ Air commands** → the legend grows four pen strokes.
4. Draw a **?** in the air → the app lists what the strokes do.
5. Draw a **◯** after spinning the model → the view resets.
6. Draw a **✗** → the selection clears.
7. Exit → in the confirm dialog, draw a **✓** → confirmed.
