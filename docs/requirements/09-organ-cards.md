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
| Validation accuracy | 99.3 % |
| Mean IoU | 0.63 |
| IoU ≥ 0.5 | 81 % of cards |
| Training time | ~5 minutes, laptop CPU |
| Model on disk | 861 KB |

**The accuracy figure should be read carefully.** The validation set came from
the same generator as the training set, so 99.3 % establishes that the model
learned the generator — not that the object route works in a room. What it does
prove is that nothing is broken: the preprocessing matches end to end, the two
heads train together, and the export computes the same thing as PyTorch (the
notebook checks that explicitly, to ~1e-5).

The mean IoU is well below the accuracy, which is expected. An axis-aligned box
around a card rotated 25° is noticeably bigger than the card, and nothing in the
picture marks where that box should stop. It does not matter here: the app uses
the box for one decision — is this card close enough to count as held up — and
0.63 is far more than that needs.

## Limitations

* **Trained on simulated photographs.** `check_live.py` is the test that can
  actually fail; the held-out set cannot.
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
