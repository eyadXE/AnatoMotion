# Item 2 (object half): an organ card opens its module

**What the brief asks for:** a context-aware service, and a comparison between
reaching a destination by gesture and by showing the app an object.

**What we built:** a 214 000-parameter CNN of our own, trained from scratch on a
dataset we generated, exported to ONNX and run inside the service's existing
`cv2.dnn` runtime. A student holds an organ card up to the camera and the app
opens **that module**, in one step. The gesture route reaches the same place in
two. Both are timed into the session log, so the comparison is a measurement
rather than an impression.

## Where the code is

| | |
|---|---|
| The cards | [`training/make_cards.py`](../../training/make_cards.py) → `training/cards/` |
| Dataset synthesis | [`training/build_dataset.py`](../../training/build_dataset.py) |
| The network | [`training/model.py`](../../training/model.py) |
| Training + export | [`training/organ_cards.ipynb`](../../training/organ_cards.ipynb), [`train.py`](../../training/train.py) |
| Live check | [`training/check_live.py`](../../training/check_live.py) |
| The detector in the service | [`backend/anatomotion_vision/perception/cards/detector.py`](../../backend/anatomotion_vision/perception/cards/detector.py) |
| Frontend route | [`frontend/src/core/cardRoute.ts`](../../frontend/src/core/cardRoute.ts), `features/home/HomeScreen.tsx` |
| Tests | [`backend/tests/test_cards.py`](../../backend/tests/test_cards.py) |

## The algorithm

### One network, two heads

```
112 x 112 x 3  (BGR, scaled to -1..1)
  -> 5 x [Conv 3x3 -> BatchNorm -> ReLU -> MaxPool 2]      112 -> 3
  -> flatten -> Linear 128 -> ReLU -> Dropout 0.25
  -> head A: 7 logits   (6 organs + background)      <- classify
  -> head B: 4 numbers  (cx, cy, w, h) via sigmoid   <- locate
```

```python
class CardNet(nn.Module):
    def forward(self, x):
        features = self.neck(self.trunk(x))
        return self.classify(features), torch.sigmoid(self.locate(features))
```

The two questions share a trunk because they share their evidence: whatever
tells you *that* this is the kidney card also tells you *where* it is. The box
head ends in a sigmoid because every valid box is in 0..1, and saying that in
the architecture is cheaper than hoping a regression discovers it.

### The loss, and the one subtlety in it

```python
class CardLoss(nn.Module):
    def forward(self, logits, boxes, labels, target_boxes):
        cls = self.ce(logits, labels)
        positive = (labels != BACKGROUND).float().unsqueeze(1)
        count = positive.sum().clamp(min=1.0)
        box = (self.l1(boxes, target_boxes) * positive).sum() / (count * 4)
        return cls + self.box_weight * box, cls.detach(), box.detach()
```

The box loss is applied **only to images that contain a card**. A background
image has no box, and asking the network to predict one would train it to emit
something plausible for an empty frame — exactly the behaviour that makes a
detector open a module when nobody held anything up.

### The geometric gate: why the classifier is never believed on its own

The first version of this detector shipped with only the network, and measured
against the real webcam it called an **empty room "heart" on 81 % of frames**.
It opened the heart module, the student went back, and it opened it again — a
loop with no way out. Two changes fixed it, and both were needed.

**Real camera frames in the training set.** `training/capture_frames.py`
records a few hundred frames of the room the app will be used in. They become
the background class, *and* the backgrounds behind composited cards. Measured
on the same room afterwards: the model says `background` on 100 % of frames.

**A colour quadrilateral.** A classification only counts when the picture
actually contains a card:

```python
corners = find_card_quad(bgr, found.box, organ, self.quad_cfg)
if corners is None:
    return None  # the classifier said card; the picture says room
```

The classifier has already said *which* card, so the gate knows which hue to
look for — it searches for that colour, not for "a rectangle". It masks pixels
near that hue, closes the ring (the white panel would otherwise split the band
in two), takes the largest contour's convex hull, and sweeps the
`approxPolyDP` epsilon until exactly four corners come out. A fixed epsilon
gives three corners on one frame and six on the next; sweeping it does not.

Then it checks the shape is convex, fills most of its own hull, and is not an
absurd aspect ratio. A room contains no such thing. A card always does.

*The gate verifies that a card is there, not which one.* Liver (hue 19) and arm
(hue 11) are close enough to match each other's masks; telling them apart is
the classifier's job, and the picture on the card is what it uses.

### The AR pose comes free

The same four corners, with the card's known real height, are exactly what
`solvePnP` needs:

```python
ok, rvec, tvec = cv2.solvePnP(
    object_points, quad, intrinsics.matrix, intrinsics.distortion,
    flags=cv2.SOLVEPNP_IPPE,   # the planar solver: the card is flat
)
```

So **the card is an AR marker** — and a better one than the ArUco pattern for a
lecture, because it is the object the student is already holding and it carries
its own meaning. Show the heart card, hold the heart. The AR view tries the
marker first, then the card, then the open palm, and says on screen which one
it found.

`SOLVEPNP_IPPE` is the planar solver. The card is flat, and saying so is both
faster and far more stable than the general four-point case.

### Deciding that a card is being held up

A single confident frame is not enough:

```python
self._streak += 1
if self._streak < self.cfg.hits:          # four agreeing frames, ~0.3 s
    return None
if now - self._last_fire < self.cfg.refractory_s:
    return None
self._last_fire = now
self.reset()
return found
```

The cost of a false positive here is unusual: not a wrong label on a screen, but
walking a student into a lesson nobody asked for, mid-sentence. Four frames costs
a third of a second and makes a flicker on a passing T-shirt harmless. One
forgiven miss (`misses: 2`) absorbs a blurred frame without restarting the count.

A card narrower than `min_width` of the frame is ignored: a card across the room
is not a deliberate "look at this", and is too small to be read reliably anyway.

**After it fires, nothing fires again until a frame with no card in it.** The
card is still in shot when the module opens, so a plain refractory window just
re-opened the module a few seconds later, and again, and again. Put the card
down and show it again.

## The data, and what is honest about it

There is no public dataset of photographs of an AnatoMotion organ card — the
cards were designed for this project. Each training image is therefore a card put
through what a webcam does to it: a random perspective tilt, 12–60 % of the frame
width, ±25° of rotation, a synthetic room behind it, brightness and contrast
jitter, a vignette, a glare streak, defocus and sensor noise.

Two choices in the generator are worth defending:

* **The background contains rectangles.** Without them the only straight edges in
  the whole dataset belong to a card, and the network learns *"bright
  rectangle"* — which scores perfectly on the held-out set and then fires at a
  laptop lid.
* **The box is computed from the warped corners**, so it is exact. That is the
  one clear advantage synthesis has over hand labelling, where every box is
  somebody's estimate.

## Results

| | |
|---|---|
| Parameters | 214,459 |
| Validation accuracy | 99.2 % |
| Mean IoU | 0.66 |
| Training time | ~5 minutes, laptop CPU |
| Model on disk | 861 KB |
| **False positives on the real room** | **0 of 452 frames** (was 368 of 452) |

**The accuracy figure should still be read carefully**, even though the
training set now contains real frames. The validation set comes from the same
generator, so 99.2 % establishes that the model learned the generator — it is
the last row that says something about the room.

That last row is the measurement worth quoting. Before real frames were added,
the model answered "heart" on 368 of 452 frames of an empty room; after, on
none of them. No threshold was changed to achieve that.

The mean IoU is well below the accuracy, which is expected. An axis-aligned box
around a card rotated 25° is noticeably bigger than the card, and nothing in the
picture marks where that box should stop. It does not matter here: the app uses
the box for one decision — is this card close enough to count as held up — and
0.63 is far more than that needs.

## Limitations

* **The real frames come from one room.** A few hundred frames of one desk in
  one light. Another room is another distribution, and the honest expectation is
  that the gate carries more of the weight there than the classifier does. Run
  `capture_frames.py` wherever the demo will happen and retrain; it takes about
  seven minutes end to end.
* **Trained mostly on simulated photographs.** `check_live.py` is the test that
  can actually fail; the held-out set cannot.
* **A phone screen is not paper.** It is backlit and reflects; the generator
  models that with a crude bright streak.
* **Colour is the strongest cue, and warm indoor light shifts it.** Liver (amber)
  and arm (orange) are the likeliest pair to confuse, and the confusion matrix
  cannot see that coming because the generator's light jitter is neutral.
* **One card at a time, no tracking.** The card is held up deliberately and the
  app leaves the screen the moment it is recognised. Anything more would be
  machinery for a situation the interaction does not have.
* **Without the model file the route is simply off**, and the app is otherwise
  unaffected — which is deliberate, since the gesture route is the other half of
  the comparison and has to work on a machine that never trained anything.

## How the comparison is recorded

```json
{"event":"route_start","method":"object"}
{"event":"route_open","method":"object","module":"heart","ms":0}
```

`method` is `gesture`, `object` or `pointer`. The object route reports `ms`
close to zero by construction — recognition *is* the navigation, so there is no
second step to time. The gesture route's milliseconds cover revealing the list
and pointing at a module. That difference is the finding, not an artefact.
