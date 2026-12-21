# Zeyad — Object detection

Read [the shared page](../README.md) first for how the app fits together.

The app recognises two real objects:

1. **Organ cards.** Hold one up and its lesson opens. This is **our own network,
   trained from scratch**.
2. **The pen.** Its tip is the cursor.

---

# Part 1 — The organ-card network

## Where the code is

| File | What it does |
|---|---|
| [`training/make_cards.py`](../../training/make_cards.py) | draws the six cards in [`training/cards/`](../../training/cards/) |
| [`training/build_dataset.py`](../../training/build_dataset.py) | makes the training pictures |
| [`training/model.py`](../../training/model.py) | the network |
| [`training/organ_cards.ipynb`](../../training/organ_cards.ipynb) | training, with loss curves, step by step |
| [`perception/cards/detector.py`](../../backend/anatomotion_vision/perception/cards/detector.py) | uses it in the app |
| [`perception/cards/quad.py`](../../backend/anatomotion_vision/perception/cards/quad.py) | checks that a card is really there |
| [`core/cardRoute.ts`](../../frontend/src/core/cardRoute.ts) | opens the lesson |

## The model

One small network with two answers: **which** card, and **where** it is.

```mermaid
flowchart LR
  A[Picture<br/>112 x 112 x 3] --> B[5 blocks<br/>convolution, batch norm,<br/>ReLU, max pool]
  B --> C[128 numbers]
  C --> D[Which card?<br/>6 organs or background]
  C --> E[Where?<br/>centre, width, height]
```

| | |
|---|---|
| Parameters | 214,459 |
| File | 861 KB, ONNX |
| Training | about 5 minutes on a laptop, no graphics card |
| Accuracy on the validation pictures | 99.2 % |
| Overlap of the box with the true one (mean IoU) | 0.66 |

**The loss** adds both answers, but the position only counts when there *is* a
card. Otherwise the network would learn to invent a box for an empty room.

```python
cls = cross_entropy(logits, labels)
box = (l1(boxes, target_boxes) * positive).sum() / (count * 4)   # cards only
loss = cls + box_weight * box
```

![Loss curves](../../training/out/loss_curves.png)

## The training data

Nobody has a dataset of our cards, so we made one: 4,200 pictures to train and
900 to check. Each is a card put through what a webcam does to it: tilt,
rotation, distance, a background, uneven light, glare, blur and noise.

Real frames of an empty room are mixed in as "background". That matters more
than anything else here; see below.

## In the app

```mermaid
flowchart LR
  A[Camera frame] --> B[Network<br/>every 0.08 s]
  B --> C{Sure enough?<br/>0.80}
  C -- yes --> D{Four corners<br/>in that colour?}
  D -- yes --> E{4 times<br/>in a row?}
  E -- yes --> F[card message<br/>the lesson opens]
```

It runs through OpenCV (`cv2.dnn`), so the app does not need PyTorch.

**The story worth telling.** The first version called an *empty room* "heart" on
368 of 452 frames. It opened the heart lesson, the student went back, and it
opened again. Two changes fixed it:

1. Real pictures of the room went into the training data.
2. A card is only believed if its four corners are really there, in its colour.

After that, on the same room: **0 of 452**.

After a card has been used, nothing more happens until the camera has seen a
frame without one. So holding a card up does not open the lesson again and
again.

---

# Part 2 — The pen

| File | What it does |
|---|---|
| [`perception/pen/yolo.py`](../../backend/anatomotion_vision/perception/pen/yolo.py) | YOLO detection and tracking of any pen |
| [`perception/pen/color_tip.py`](../../backend/anatomotion_vision/perception/pen/color_tip.py) | finds a coloured pen cap |
| [`interpretation/pointer.py`](../../backend/anatomotion_vision/interpretation/pointer.py) | tip to cursor, with smoothing |
| [`backend/tools/train_pen.py`](../../backend/tools/train_pen.py) | trains the YOLO pen model |

> **Know this before the discussion.** The YOLO code is written and tested, but
> the pen model **has not been trained yet**: there is no
> `backend/models/pen_yolo.onnx`. Until there is, the app follows a pen by its
> **coloured cap**. To finish it:
>
> ```bash
> cd backend
> uv run python tools/capture_pen_dataset.py --help   # film a pen
> uv run python tools/train_pen.py --help             # then train
> ```
>
> The app picks the model up by itself the next time it starts.

**With YOLO**, each frame goes through three steps:

1. **Detect.** Boxes around pens. Overlapping boxes for the same pen are merged
   (non-maximum suppression).
2. **Track.** A box is matched to the one in the last frame that overlaps it
   most. If a frame is missed, the box carries on at the same speed for up to
   five frames, so the cursor does not blink.
3. **Find the tip.** YOLO gives a box, not a point. You hold a pen near one end,
   so the tip is where a line from the wrist through the box comes out.

**With the coloured cap**: keep only pixels of that colour, take the best blob,
use its centre.

Either way the point is smoothed (One-Euro filter: steady when slow, quick when
fast). A new pen also needs a hand near it, because a green object on the desk
used to grab the cursor.

---

## How it plugs in

* The card sends a `card` message, and
  [`HomeScreen.tsx`](../../frontend/src/features/home/HomeScreen.tsx) opens that
  lesson if the student has it.
* In AR, the same detection tells [Mohamed's part](../Mohamed-ar-and-heuristics/README.md)
  which organ to draw and where.
* The card route is one half of [Amr's experiment](../Amr-crud-context-anova/README.md).
* The pen tip is also what draws [Eyad's strokes](../Eyad-gaze-and-dollar/README.md).
* The card network only runs on screens that can use a card.

## Test it

```bash
cd backend && uv run pytest tests/test_cards.py tests/test_yolo_pen.py tests/test_pen.py
```

By hand: [scenario 3, two routes to a module](../../deliverables/01-user-scenarios/03-two-routes-to-a-module.md).

## Limits to say out loud

* The validation pictures come from the same generator as the training ones. A
  high score shows the network learned our generator; the empty-room test is
  what says something about real life.
* The room pictures are from one room. In another, take new ones with
  [`capture_frames.py`](../../training/capture_frames.py) and train again.
* Liver (amber) and arm (orange) are the closest in colour, so warm light can
  confuse them.

## Questions you may be asked

**Why not use YOLO for the cards too?** Six flat cards we designed ourselves are
an easy problem. A network of 214 thousand numbers does it in a moment on a
laptop. YOLO's smallest models have millions.

**Why is the box score lower than the accuracy?** A straight box around a tilted
card is bigger than the card, so even a good answer does not overlap perfectly.
We only use it to tell where to look for the corners.

**What stops it opening the wrong lesson?** Four checks: 0.80 confidence, four
corners in the right colour, four frames in a row, and a card that is close
enough to have been held up on purpose.
