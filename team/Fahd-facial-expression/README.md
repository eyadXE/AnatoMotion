# Fahd — Facial expression detection

Read [the shared page](../README.md) first for how the app fits together.

The camera reads the student's expression while they study, shows them what it
read, and changes the screen when that helps.

## Where the code is

| File | What it does |
|---|---|
| [`perception/face/landmarks.py`](../../backend/anatomotion_vision/perception/face/landmarks.py) | runs MediaPipe and returns 52 facial measurements |
| [`interpretation/affect.py`](../../backend/anatomotion_vision/interpretation/affect.py) | turns those numbers into one of six states |
| [`config/default.yaml`](../../backend/config/default.yaml) | every threshold, under `face: affect:` |
| [`core/context.ts`](../../frontend/src/core/context.ts) | the rules: which state changes what |
| [`ExpressionBadge.tsx`](../../frontend/src/ui/ExpressionBadge.tsx) | shows the student what was read |
| [`FocusGlow.tsx`](../../frontend/src/ui/FocusGlow.tsx) | the colourful animation for staying focused |

## The model

**MediaPipe Face Landmarker**, by Google, used as it comes
(`backend/models/face_landmarker.task`, 3.8 MB). We did not train it. For each
frame it gives 478 points on the face and 52 **blendshapes**: numbers from 0 to
1 such as `browDownLeft` or `mouthSmileRight`.

What we wrote is the step after it: from 52 numbers to a state, and from a state
to a change on the screen.

## The pipeline

```mermaid
flowchart LR
  A[Camera frame<br/>10 per second] --> B[MediaPipe<br/>52 numbers]
  B --> C[Smooth<br/>half a second]
  C --> D[Compare with this<br/>person's resting face]
  D --> E[Thresholds<br/>pick a state]
  E --> F[Hold<br/>1 to 4 seconds]
  F --> G[face message]
  G --> H[Context rules]
  H --> I[The screen changes,<br/>and says why]
```

### The six states

| State | Read from | What the app does |
|---|---|---|
| **engaged** | none of the others | after 10 seconds, the screen comes alive with colour |
| **happy** | mouth corners up | counts as focused |
| **sad** | mouth corners down **and** inner brows up | shown; ends the focus count |
| **confused** | brows down with a squint, or brows very low | offers a hint |
| **frustrated** | brows down **and** lips pressed | selecting takes 30 % longer, so it misfires less |
| **tired** | a held yawn, or eyes closed over a quarter of the time | suggests a break |

They are checked in this order: tired, frustrated, confused, sad, happy. So a
nervous smile on a confused face still reads as confused.

### Why only "happy" and "engaged" used to appear

Three reasons, each with its fix:

1. **The numbers have different sizes.** A grin reaches almost 1.0. A clear
   frown moves `mouthFrown` by only a few tenths. Now each has its own
   threshold.
2. **Faces rest differently.** Someone with low brows looks "confused" all day.
   Now every number is compared with that person's own resting face, taken from
   the last minute:

   ```python
   rest = np.percentile(history, 20, axis=0)
   value = max(0.0, value - min(cap, rest))   # the cap keeps a long frown a frown
   ```
3. **One bad frame restarted the clock.** A state has to last a moment before it
   counts, and a single noisy frame reset that. Now the numbers are smoothed
   first, and the hold for confused and frustrated is 2.5 seconds instead of 5.

### Tired: PERCLOS

The share of the last 20 seconds with the eyes mostly closed. It is the standard
measure in research on drowsy drivers, and steadier than counting blinks.

```python
closed = sum(1 for _, v in eye_history if v >= 0.60)
perclos = closed / len(eye_history)                # 0.25 or more means tired
```

## Ten seconds of focus

The brief asks for an interface that adapts to the emotion. After 10 seconds of
*engaged* or *happy*, while studying:

* coloured light moves around the edges of the screen;
* stars, hearts and balloons float up the sides, more of them after 30 and 60
  seconds;
* kind words appear, and a banner says why.

It lasts as long as the focus does. Two seconds of looking confused, or of being
out of view, end it.

```ts
{ id: 'deep-focus',
  when: (c) => c.activity === 'studying' && c.focusStreakS >= 10,
  effect: { celebrate: true } }
```

Losing the face for less than two seconds does not restart the count. A blink or
a passing hand does that all the time, and the ten seconds would never arrive.

The first version faded the menus after a minute. It worked, and nobody noticed,
so it was replaced. The middle of the screen stays clear for the organ, and it
never runs in a quiz or a lecture.

## How it plugs in

* It shares the face thread with [Eyad's gaze tracking](../Eyad-gaze-and-dollar/README.md).
  One MediaPipe run gives both.
* It sends `expression` and `confidence` in the `face` message.
* The rules live in the same table as [Amr's context rules](../Amr-crud-context-anova/README.md).
  Every rule announces itself and can be switched off in Settings.
* In a quiz, a question the student looked confused on is marked, and the
  teacher sees "stuck on q3". That is one mark per question, not a recording.

## Test it

```bash
cd backend  && uv run pytest tests/test_affect.py
cd frontend && npx vitest run context
cd frontend && npx playwright test attention -g concentration
```

By hand: [scenario 7, focus and expressions](../../deliverables/01-user-scenarios/07-focus-and-expressions.md).

**If an expression will not show on your face**, change its threshold in
`backend/config/default.yaml` under `affect:` and restart. The tests use typical
numbers; the only real check is a real face in front of a camera.

## Limits to say out loud

* These are **expressions, not emotions**. The same face can mean different
  things in different people (Barrett et al., 2019). That is why the badge says
  "from facial movement".
* Glasses, a beard, or poor light make the small movements harder to read.
* No picture of the face is kept.

## Questions you may be asked

**Did you train a model?** Not for the app. MediaPipe gives the measurements,
and rules we can explain turn them into states.

**Then what about the FER paper?** That was our Pattern Recognition work, which
trained and compared classifiers on photographs. Here we need to know about
small changes over time on one face, on a laptop, next to hand tracking.

**Why wait before reacting?** An interface that jumps at every flicker is worse
than one that never changes.

**Why 10 frames a second?** Expressions are slow, and the hands need the
processor more.
