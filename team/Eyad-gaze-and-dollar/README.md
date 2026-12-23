# Eyad — Gaze tracking, and the $1 recognizer

Read [the shared page](../README.md) first for how the app fits together.

Two parts:

1. **Gaze tracking.** The app estimates where on the screen the student is
   looking. In a quiz it speaks when they look away, closes the quiz the second
   time, and sends the teacher a heatmap.
2. **The $1 recognizer.** Drawing a circle, a tick, a cross or a question mark
   in the air runs a command.

---

# Part 1 — Gaze tracking

## Where the code is

| File | What it does |
|---|---|
| [`interpretation/gaze.py`](../../backend/anatomotion_vision/interpretation/gaze.py) | eye features, the fitted mapping, smoothing, screen regions |
| [`perception/face/landmarks.py`](../../backend/anatomotion_vision/perception/face/landmarks.py) | MediaPipe face mesh (478 points, including the irises) |
| [`pipeline.py`](../../backend/anatomotion_vision/pipeline.py) | `_run_face` runs it, `_calibrate_gaze` handles the dots |
| [`GazeStep.tsx`](../../frontend/src/features/calibration/GazeStep.tsx) | the nine dots |
| [`focusMonitor.ts`](../../frontend/src/core/focusMonitor.ts) | decides what counts as looking away |
| [`QuizScreen.tsx`](../../frontend/src/features/quiz/QuizScreen.tsx) | speaks, closes the quiz, sends the result |
| [`heatmap.ts`](../../frontend/src/core/heatmap.ts), [`HeatmapView.tsx`](../../frontend/src/ui/HeatmapView.tsx) | collects and draws the heatmap |
| [`ClassProgressScreen.tsx`](../../frontend/src/features/teacher/ClassProgressScreen.tsx) | what the teacher sees |

## The pipeline

```mermaid
flowchart LR
  A[Camera frame<br/>10 per second] --> B[MediaPipe<br/>face mesh]
  B --> C[7 numbers<br/>eyes and head]
  C --> D[Fitted mapping<br/>for this person]
  D --> E[Smoothing]
  E --> F[Point on screen]
  F --> G[Look-away monitor]
  F --> H[Heatmap]
  G --> I[Quiz result<br/>for the teacher]
  H --> I
```

### Step 1: seven numbers

For each eye we measure where the iris sits between the two corners, and
between the two lids. That is a ratio, so it does not change when the face is
nearer or further away.

```python
u = (landmarks[iris][0] - landmarks[inner][0]) / span_x   # 0 = inner corner, 1 = outer
v = (landmarks[iris][1] - landmarks[top][1]) / span_y
```

You can look at the same spot with your head turned, so two numbers describe
the head (where the nose is, compared with the eyes). The last is a constant 1:

```
[u_left, v_left, u_right, v_right, head_x, head_y, 1]
```

### Step 2: the model, and why it needs calibration

There is **no trained neural network for gaze here**. MediaPipe's network finds
the face; the step from eyes to screen is a **ridge regression** fitted to each
person in about thirteen seconds. Nine dots appear one after another, five
samples are taken on each, and we solve for the matrix that turns the seven
numbers into a screen position:

```python
penalty = ridge * np.eye(7)
penalty[-1, -1] = 0.0                            # never penalise the constant
weights = np.linalg.solve(x.T @ x + penalty, x.T @ y)   # 7 x 2
```

*Ridge* means large weights cost something. With so few samples, plain least
squares can give wild weights that fit the dots and nothing else.

The weights are saved in the student's profile, so they only do it once.

### Step 3: is the calibration any good?

A fit always returns *something*. So we measure how far it lands from the dots
the person was really looking at, and refuse it when that is more than 22 % of
the screen, or when fewer than 7 of the 9 dots were captured.

### Step 4: looking away

The estimate may land outside the screen; that is the signal. `FocusMonitor`
turns it into decisions:

| Rule | Value | Why |
|---|---|---|
| Away before it counts | 2.5 s | eyes move all the time; a glance is not looking away |
| Back before it is over | 1 s | the estimate flickers at the edge of the screen |
| First time | a spoken reminder | someone looking away cannot read a banner |
| Second time | the quiz closes and hands itself in | answers already given are kept |

No face in view counts the same as looking off the screen.

### Step 5: the heatmap

While the quiz is open, time is added to a grid of 64 × 36 cells. The grid is
coarse on purpose: a webcam is only good to about a hand's width on the screen.
It starts empty when the quiz starts and is sent with every quiz, finished or
closed. The teacher sees it under **Results**.

## How it plugs in

* It shares the face thread with [Fahd's expression reading](../Fahd-facial-expression/README.md),
  so it costs almost nothing extra.
* It sends the `face` message: `gaze: { x, y, region, onScreen }`.
* The result goes to [Amr's module store](../Amr-crud-context-anova/README.md)
  as `attention` (the grid) and `focus` (the figures).
* While you read the info panel, a context rule keeps the panel open.
* **Gaze never selects anything.** Choosing things by looking at them fires all
  the time by accident. Gaze informs; the pen decides.

## What was wrong, and how it was fixed

Worth knowing, because it is the most interesting part to explain.

| Problem | Cause | Fix |
|---|---|---|
| The gaze never reached the edges | dots were drawn in a small box but fitted as if they filled the screen | the dots cover the whole screen |
| Samples lost during calibration | two threads used one MediaPipe tracker | only the face thread uses it |
| The pen and hands disturbed the eyes | tracking kept running behind the dots | the service stops looking for them while the dots are up |
| "Try again" did nothing | the sequence only ever started once | each try is a complete new run |
| Returning students had no gaze | the saved weights were sent before anyone had signed in | sent on sign-in and on every reconnect |
| Leaving the camera raised no alert | an unchanged "no face" was sent once, then never again | the `face` message repeats at least five times a second |

---

# Part 2 — The $1 recognizer

## Where the code is

| File | What it does |
|---|---|
| [`actions/dollar.py`](../../backend/anatomotion_vision/interpretation/actions/dollar.py) | the algorithm |
| [`actions/templates.py`](../../backend/anatomotion_vision/interpretation/actions/templates.py) | the six shapes |
| [`actions/strokes.py`](../../backend/anatomotion_vision/interpretation/actions/strokes.py) | when a stroke starts and ends |
| [`input/bindings.ts`](../../frontend/src/input/bindings.ts) | what each stroke does on each screen |

We wrote it ourselves from the paper (Wobbrock, Wilson & Li, UIST 2007).
The Python package called `dollarpy` is a different algorithm, **$P**, which
treats a drawing as a cloud of points. The brief asks for **$1**.

## The algorithm

There is no training. A drawn path is made comparable with a stored one:

```mermaid
flowchart LR
  A[Drawn path] --> B[Resample<br/>64 even points]
  B --> C[Rotate<br/>to angle 0]
  C --> D[Scale<br/>to a square]
  D --> E[Move<br/>to the centre]
  E --> F[Average distance<br/>to each template]
  F --> G[Best score<br/>at least 0.80]
```

| Step | What it removes |
|---|---|
| Resample | how fast you drew |
| Rotate | the angle you drew it at |
| Scale | how big you drew it |
| Move | where you drew it |

What is left is only the shape. The last small rotation error is removed by a
**golden-section search**, which finds the best angle in about ten tries instead
of testing every one.

Two changes from the paper:

* **Sweeps keep their direction.** A left and a right sweep are the same line
  once rotation is removed, so those two templates skip that step.
* **Thin strokes are not stretched.** Stretching a nearly straight line into a
  square blows up the shake of the hand.

## Object and skeleton

The brief asks for both. One recognizer reads two paths:

| Path | Comes from | Strokes |
|---|---|---|
| The **object** | the pen tip | circle, tick, cross, question mark |
| The **skeleton** | the wrist of the gesture hand, while it is open | sweep left, sweep right |

| Stroke | Does |
|---|---|
| ◯ circle | resets the view (viewer, ✎ on) |
| ✗ cross | clears the selection (viewer, ✎ on); cancels a dialog |
| ? question mark | what can I do here? (viewer, ✎ on) |
| ✓ tick | confirms a dialog; hands in a quiz |
| ← sweep left, open hand | **back**, on every screen but the quiz, calibration and welcome |
| → sweep right, open hand | **forward**, to the screen Back just left |

## How to sweep

Open your hand, palm to the camera, and move it **quickly and level** across about
a fifth of the camera's view: to your left for back, to your right for forward.
It doesn't matter how the sweep ends; your hand can stop, drop or leave the
picture. With one hand and no pen, the same hand sweeps.

Getting this reliable took the same kind of fixes as the pen. A simulation showed
three causes of failure: the swipe had to cover 30 % of the view, it was lost if
the hand left the camera or dropped at the end, and with one hand up sweeps were
off. Now all twelve simulated cases are recognised 37 to 40 times in 40. To keep
false sweeps down only an open hand is followed (a fist turning the model never
counts), and the sweep must be quick (`min_speed`) and nearly level
(`max_slope`). The numbers are in `actions: hand:` in the config.

## How to draw one

1. **Open a module and press ✎** in the tools. In the viewer strokes wait behind
   this button, because pinch and fist already mean zoom and rotate there. The
   pen now leaves a fading line, so you can see what you draw.
2. **Draw the shape big**, at least a quarter of the screen across, in one go, in
   under three seconds. You don't need to pause before starting.
3. **Hold the pen still** for a moment. That is the end of the stroke.
4. **Look where you drew.** A recognised stroke shows its symbol and what it did,
   in green. A near miss says what it looked like and what to change.

In a confirm dialog, and after handing in a quiz, a tick works without ✎.

## Where a stroke starts and ends

It **ends** when the pen has moved far enough and then stops for a quarter of a
second.

Where it **starts** is harder: nobody pauses before drawing, they move the pen to
the start and carry straight on. So every point in the last three seconds is
tried as the start, and the one whose path matches best wins. A frame where the
camera lost the pen is skipped, unless the pen is gone for more than 0.3 s.

Both were found the hard way. No stroke was recognised in any real session, and
a simulation showed why: with the move to the start included, 0 circles in 40
matched; with 3 % of frames lost, 6 in 40. After the change: 40 in 40 for both,
and no false strokes in a minute of ordinary pointing.

---

## Test it

```bash
cd backend  && uv run pytest tests/test_gaze.py tests/test_gaze_calibration.py tests/test_dollar.py
cd frontend && npx vitest run focusMonitor heatmap
cd frontend && npx playwright test attention strokes
```

By hand: [scenario 5, sitting the quiz](../../deliverables/01-user-scenarios/05-sitting-the-quiz.md).

## Limits to say out loud

* A webcam gives about a hand's width of accuracy. That is enough for "looking
  at the model" or "looking away", not for a word.
* Moving the laptop or your chair spoils the calibration.
* It measures attention, not cheating. The teacher's page says so.

## Questions you may be asked

**Why not a neural network for gaze?** It would need data we do not have, and
would still need calibrating to each person. A small regression is enough for
regions.

**Why do you need calibration at all?** Eyes differ, and so does where people
sit. The same iris position points at different places for different people.

**Why ridge regression?** Forty-five samples from nine places for seven unknowns
is not much. The penalty keeps the weights small, so noise is not magnified.

**Why $1 and not a trained classifier?** One example per shape, no training, and
you can explain every step of a wrong answer.
