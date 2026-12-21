# Item 8 — Gaze tracking heatmap + adaptive interface (2 marks)

> **What the brief asks:** *"Gaze Tracking Heatmap & Adaptive interface."*

**Status: built.** 17 backend tests, 11 frontend tests, plus the shared
rule-table tests.

---

> **Updated: the calibration is nine dots over the whole screen**, not five in a
> panel. The old one could not work, because the dots were drawn in a box and
> fitted as fractions of the screen. Also since then:
>
> * the pen and hands are **not tracked while the dots are up**
>   (`pipeline.calibrating_gaze`), and there is nothing on screen to select;
> * a fit is refused when it misses the dots by over 22 % of the screen, or saw
>   fewer than 7 of the 9;
> * the saved mapping is sent to the service on sign-in and on every reconnect.
>   It used to be sent once, before anybody had signed in;
> * the quiz has **its own heatmap**, starting at the first question.

## 1. How the gaze is measured

Same face pipeline as items 6 and 7, so **no extra cost per frame**. MediaPipe's
refined mesh includes the **irises** (landmarks 468–477).

For each eye, how far the iris sits between the two corners says where that eye
points, as a number that does not depend on how large the face is in the image:

```python
u = (landmarks[iris][0] - landmarks[inner][0]) / span_x
```

Eyes alone are not enough — you can look at the same point with your eyes
centred and your head turned — so the feature vector also carries a cheap head
pose and a bias term:

```
[u_left, v_left, u_right, v_right, head_x, head_y, 1]
```

*Tested: moving the iris moves the first four numbers; turning the head moves
only the head terms; and the features are identical whether the face fills the
frame or half of it.*

---

## 2. Calibration, and why it is not optional

Those seven numbers are mapped to a point on screen by **ridge regression**,
fitted per person:

```python
penalty = ridge * np.eye(x.shape[1])
penalty[-1, -1] = 0.0          # never penalise the bias term
return np.linalg.solve(x.T @ x + penalty, x.T @ y)
```

Ridge rather than plain least squares because **five calibration points is
barely more than the seven unknowns**, so the plain solution is unstable — λ
keeps the weights small and the fit sane. A dozen lines of numpy, no training,
no dependency.

The wizard gains a fourth step: five dots, about twenty seconds, **once per
person**. The samples are taken in the vision service (the features come from
the face mesh) and only the fitted weights come back, to be stored in that
user's profile — so a returning student never does it again, and two people
sharing a laptop each get their own.

Without it the estimate is far enough out to be useless: where a pupil sits in
an eye means different things on different faces and at different seating
positions.

---

## 3. The honest limit, and the design that follows from it

**Webcam gaze is good to roughly a hand's width on screen.** Enough to know you
are looking at *the model* versus *the info panel* versus *the legend*; nowhere
near enough to know which pixel.

So everything is built on **regions**, never points:

```python
REGIONS = {
    "topbar": (0.0, 0.0, 1.0, 0.12),
    "legend": (0.0, 0.88, 1.0, 1.0),
    "panel":  (0.62, 0.12, 1.0, 0.88),
    "model":  (0.0, 0.12, 0.62, 0.88),
}
```

and the heatmap grid is deliberately coarse (64 × 36). A 1920-wide heatmap would
imply an accuracy that does not exist.

**One hard invariant: gaze never selects anything.** Gaze-triggered selection is
the textbook Midas-touch failure and would wreck the interaction design Phase I
was graded on. Gaze informs; the pen and the gestures commit. A test checks that
no rule can introduce a selecting effect.

Raw gaze is also **smoothed** before use, because gaze is saccadic — it hops —
and what the adaptations and the heatmap want is where attention *rests*.

---

## 4. The heatmap

Points accumulate into the grid; blurring and colour-mapping give the familiar
red-yellow overlay. The blur is a **separable Gaussian** — rows then columns,
which is identical to a 2D blur at a fraction of the cost.

Two levels, because they answer different questions:

**Screen heatmap** — where attention went on the *interface*. This is the
classic usability artefact and the one the report needs:

> *"Students spent 62 % of their attention on the 3D model, 24 % on the info
> panel and 3 % on the gesture legend."*

That is direct evidence about your design, and item 11's heuristic evaluation
can cite it.

**Per-part attention** — which structures were looked at and for how long.
Nearly free: the viewer already ray-casts from the pointer to decide what is
hovered, so it ray-casts from the gaze point too. It gives Dr. Hani *"the class
never once looked at the posterior wall."*

The picture is drawn by `HeatmapView`, but the **numbers under it** are the
useful part — a picture alone is decoration.

---

## 5. The adaptive half

Gaze joins the same rule table as items 2 and 7:

```ts
{ id: 'reading-the-panel',
  because: 'You are reading, so the panel stays open.',
  optional: true,
  when: (c) => c.gazeRegion === 'panel' && c.activity === 'studying',
  effect: { pinPanel: true } },
```

plus the presence rule from item 2 — looking away for 20 s pauses the session
and freezes the quiz timer.

---

## 6. Where it lands in the scenario

Dr. Hani's class view becomes genuinely useful rather than a gradebook. Per
student he sees **score**, **which question confused them** (item 7) and **where
their attention actually went** (item 8) — three signals, one dashboard, all
from the same face thread.

---

## 7. Code map

| File | What |
|---|---|
| `interpretation/gaze.py` | features, ridge fit, smoothing, regions |
| `pipeline.py` → `_calibrate_gaze()` | the nine-dot protocol and the fit |
| `services/analytics/heatmap.py` | accumulation, separable blur, colour ramp, merging two sessions |
| `features/calibration/GazeStep.tsx` | the nine dots |
| `core/heatmap.ts` | browser-side accumulation and canvas rendering |
| `ui/HeatmapView.tsx` | the picture **and the percentages** |

---

## 8. How to test it

```bash
cd backend  && uv run pytest tests/test_gaze.py tests/test_heatmap.py -v
cd frontend && npm test -- heatmap
```

Gaze: the features behave as intended and are size-invariant; the fit reproduces
the points it was given and generalises to one it never saw; it survives noisy
calibration; predictions are clamped on screen; **ridge keeps the fit finite
with five points for seven unknowns**; an uncalibrated mapping predicts nothing;
smoothing eases towards a new point rather than jumping; and the regions tile
the screen.

Heatmap: time accumulates where the gaze was; off-screen points are ignored; the
corners land inside the grid; region shares are what the report quotes; parts are
ranked; blurring spreads a point without moving its peak; the image is hottest
and most opaque where attention was; it survives being saved and read back;
rubbish stored data gives an empty heatmap; and two sessions can be merged for a
class view.

## 9. Demo script

1. Sign in as a new student → the wizard's **fourth step** shows nine dots;
   follow each with your eyes. Twenty seconds, once.
2. Open an organ and read the info panel → *"You are reading, so the panel stays
   open."*
3. Look away from the screen for twenty seconds → the session pauses.
4. Take an assigned quiz, then look at the result: **your attention map**, with
   the percentages underneath.
5. Sign in as `hani` → **Class progress** shows each student's heatmap beside
   their score and the question that confused them.
