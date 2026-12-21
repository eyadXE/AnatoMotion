# Mohamed — AR display, and the heuristic evaluation

Read [the shared page](../README.md) first for how the app fits together.

1. **AR.** Hold an organ card up to the camera and the organ stands on it, at
   its real size. Turn the card and it turns.
2. **Heuristic evaluation.** The app scored against the eight VR/AR heuristics
   from the course.

---

# Part 1 — AR

## Where the code is

| File | What it does |
|---|---|
| [`perception/cards/quad.py`](../../backend/anatomotion_vision/perception/cards/quad.py) | finds the card's corners and works out where it is |
| [`perception/cards/anchor.py`](../../backend/anatomotion_vision/perception/cards/anchor.py) | keeps the organ steady |
| [`pipeline.py`](../../backend/anatomotion_vision/pipeline.py) | `_update_ar` runs it for each frame |
| [`useAnchor.ts`](../../frontend/src/features/viewer/useAnchor.ts) | converts the pose for three.js |
| [`OrganScene.tsx`](../../frontend/src/features/viewer/OrganScene.tsx) | draws the organ, pinned or following |
| [`ArBackground.tsx`](../../frontend/src/features/viewer/ArBackground.tsx) | the camera picture behind it |
| [`ViewTools.tsx`](../../frontend/src/features/viewer/ViewTools.tsx) | the AR, Pin, ⊕, ⊖ and Flip buttons |
| [`ArHint.tsx`](../../frontend/src/features/viewer/ArHint.tsx) | says what the organ is standing on |

## The pipeline

```mermaid
flowchart LR
  A[Camera frame] --> B[Which card?<br/>Zeyad's CNN]
  B --> C[Four corners<br/>by colour]
  C --> D[Position and angle<br/>solvePnP]
  D --> E[Smoothing]
  E --> F[frame message<br/>with the anchor]
  F --> G[three.js draws<br/>the organ]
  A --> H[Camera picture] --> G
```

### 1. The corners

The network says which card it is, so we know which colour to look for. We keep
only that colour, take its outline, and fit a shape with exactly four corners.
No four corners means no card, and no organ. That is why the organ appears
**only** when a card is really there.

### 2. Where the card is

Four corners in the picture, and the card's real height (12 cm), are enough to
work out its position and angle:

```python
ok, rvec, tvec = cv2.solvePnP(object_points, quad, intrinsics.matrix,
                              intrinsics.distortion, flags=cv2.SOLVEPNP_IPPE)
```

`SOLVEPNP_IPPE` is made for flat things, and a card is flat. The answer is in
metres, which is what makes real size possible.

### 3. Keeping it steady

Corners move by a pixel between frames, which would make the organ shake.

* A **small** change is noise, so it is smoothed.
* A **big** change is a real movement, so the organ follows at once.
* A **missing** frame is ignored for a moment, so the organ does not blink.

### 4. Drawing it

OpenCV and three.js do not agree on which way is up. OpenCV says +Y is down and
+Z is away from you; three.js says the opposite of both. One matrix fixes it, in
one place:

```ts
export const CV_TO_THREE = new THREE.Matrix4().makeScale(1, -1, -1);
```

Each organ's real size is in
[`organs.json`](../../frontend/public/content/organs.json) (the heart is 0.12 m).

## The buttons

| Button | What it does |
|---|---|
| ◳ AR | camera picture on or off |
| 📌 Pin | keeps the organ where it is, so you can put the card down |
| ⊕ ⊖ | bigger and smaller, from ¼ to 4 times real size, pinned or not |
| ⇋ Flip | for webcams that show the organ mirrored |

## How it plugs in

* The card is recognised by [Zeyad's detector](../Zeyad-object-detection/README.md).
  The same card opens a module on the start menu and holds the organ in AR.
* The card decides the organ: with the heart lesson open, a brain card shows a
  brain.
* The pose travels in the `frame` message as `anchor`. The picture comes from
  `/camera`. Both are switched off unless the AR view is open.

---

# Part 2 — The heuristic evaluation

| | |
|---|---|
| The document | [`deliverables/03-heuristic-evaluation/`](../../deliverables/03-heuristic-evaluation/) |
| What builds it | [`tools/build_heuristics_pdf.py`](../../tools/build_heuristics_pdf.py) |
| Where the method comes from | `Phase_2/Lec12-vr-heuristics.pdf` |

## How the score is calculated

1. For each of the eight heuristics, write down findings.
2. Give each a severity: 0 none, 1 cosmetic, 2 minor, 3 major, 4 critical.
3. Turn the average into a score from 0 to 100: `(4 − average) ÷ 4 × 100`.
4. Weight the eight scores by how much each matters here, and add them up:

$$\text{VR-HWI} = \sum_{i=1}^{8} w_i \cdot s_i$$

## Our result

| Heuristic | Findings | Average severity | Weight | Score |
|---|---|---|---|---|
| Perceptual consistency | 4 | 1.00 | 0.14 | 75.0 |
| Spatial orientation and navigation | 4 | 0.25 | 0.10 | 93.8 |
| Interaction naturalness | 5 | 0.60 | 0.16 | 85.0 |
| Embodiment and agency | 6 | 0.83 | 0.14 | 79.2 |
| Comfort and safety | 4 | 0.75 | 0.11 | 81.2 |
| Cognitive load | 5 | 0.60 | 0.13 | 85.0 |
| System transparency and feedback | 6 | 0.17 | 0.12 | 95.8 |
| Learning and adaptation support | 6 | 0.50 | 0.10 | 87.5 |
| **VR-HWI** | **40** | | **1.00** | **84.8** |

The weakest area is perceptual consistency, because which way round the organ sits
still depends on the webcam. The single most serious finding is tired arms
(severity 3), which comes with any mid-air interface.

**Before you hand it in:** the severities are a draft, made from the code, the
tests and our own use. Open the app, go through the list, and change any number
you disagree with in `HEURISTICS` at the top of the script. Running it again
recalculates everything. The method asks for several evaluators, so ask two
teammates to do the same.

---

## Test it

```bash
cd backend  && uv run pytest tests/test_anchor.py tests/test_cards.py
cd frontend && npx vitest run useAnchor
cd frontend && npx playwright test ar
```

By hand: [scenario 4, studying with AR](../../deliverables/01-user-scenarios/04-studying-with-ar.md).

## Limits to say out loud

* A hand in front of the organ does not hide it.
* Real size is only right if the card is really 12 cm tall. If you print it at
  another size, change `card_height_m` in the config.
* The camera picture arrives slightly later than the pose, so on a fast movement
  the organ can lead the card.

## Questions you may be asked

**Is it real AR without a headset?** Yes: a virtual object fixed to a real one,
in 3D, live. The screen is the window.

**Why a card and not a black and white marker?** The card means something. It is
also what opens the lesson, so there is one object to carry, not two.

**Why these heuristics and not Nielsen's ten?** Nielsen's are for screens. This
app puts an object in the room and is worked with the body.
