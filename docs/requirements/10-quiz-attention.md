# Items 7 and 8 in the scenario: watching the student, and saying so

The brief asks for facial-expression monitoring with an adaptive interface, and
gaze tracking with a heatmap and an adaptive interface. The scenario says what
they are *for*:

> when he open the module two things start — first if he is studying, face
> emotion recognition captures his face and a message gets displayed up there to
> post his confidence; and when he starts the quiz, gaze tracking starts, which
> captures if he lost attention to the exam or if he is cheating, and displays a
> voice alert to make him look back.

So the two features have two different jobs. While **studying**, the app reports
what it reads and otherwise keeps out of the way. During the **quiz**, it
invigilates.

## Studying: the expression badge

[`frontend/src/ui/ExpressionBadge.tsx`](../../frontend/src/ui/ExpressionBadge.tsx)

```tsx
const { icon, word } = FACE[expression];
const pct = Math.round(confidence * 100);
// ...
<b>{word}</b>
<small>{pct}% · from facial movement</small>
```

Six states, read from MediaPipe's 52 facial-muscle measurements with no training
and no emotion classifier: `engaged`, `happy`, `sad`, `confused`, `frustrated`,
`tired`. `happy` and `sad` were added because the scenario names them.

Three things about this badge are deliberate.

**It is always there while the camera is watching.** A camera that reads a face
and says nothing about what it sees is the thing people object to; one that shows
its reading back can be argued with. When no face is in view it says *that*,
rather than quietly leaving the last state on screen.

**It says where the reading comes from.** "From facial movement" is the honest
description. Calling these emotions would be a claim the method cannot support
(Barrett et al., 2019: the same expression means different things in different
people and settings).

**`happy` and `sad` change nothing about the interface.** They are reported and
recorded, and that is all. An interface that rearranged itself because somebody
smiled would be worse than one that does not watch at all. The states that *do*
adapt — confused, frustrated, tired — each do one small, announced, reversible
thing, listed in [`core/context.ts`](../../frontend/src/core/context.ts).

The confidence is re-read every frame even though the state itself is debounced
over seconds. A badge whose number only moves when the state changes looks
frozen, and the student cannot tell it is still watching.

## The quiz: the focus monitor

[`frontend/src/core/focusMonitor.ts`](../../frontend/src/core/focusMonitor.ts)

### The fix that made this possible

The gaze estimate used to be clamped to the screen:

```python
return float(np.clip(point[0], 0.0, 1.0)), float(np.clip(point[1], 0.0, 1.0))
```

which made "looking at the edge of the model" and "looking at the wall" the same
reading — exactly the signal an invigilated quiz needs. It is now allowed one
screen-width outside, and `on_screen()` says plainly which side of the edge it
fell. It is still capped, because a linear fit extrapolating to x = 40 is noise,
not a measurement.

### What counts as away

```ts
const away: FocusReason | null = !msg.present
  ? 'no_face'
  : msg.gaze && !msg.gaze.onScreen
    ? 'off_screen'
    : null;
```

The two are reported separately because they fail differently: someone reading
from a phone in their lap disappears from the camera, someone reading a
neighbour's screen does not.

With no gaze calibration there is no gaze estimate, and the face being in view is
the whole test. The report says `calibrated: false` so nobody reads the gaze half
of the figures as if it meant something.

### Why a glance is not a look-away

```ts
export const AWAY_S = 2.5;          // gone this long before it counts at all
export const ALERT_COOLDOWN_S = 8;  // and this long again before it repeats
```

Eyes move constantly. At a shorter threshold the alert fires on a blink or a
glance at the legend bar, and an invigilator that cries wolf gets ignored.

### The second look-away closes the quiz

```ts
if (this.lookAways >= LOOK_AWAYS_BEFORE_CLOSING) this.endedEarly = true;   // 2
```

It counts **look-aways, not reminders**: one long look-away repeats its reminder
every eight seconds but is still one. It is over when attention has been back
for a second (`BACK_S`), so a flicker at the edge of the screen cannot turn one
into two. The quiz then hands itself in with the answers given so far, and the
teacher sees "Closed early".

**The bug behind "no alert".** The service only sent the `face` message when it
changed. Somebody who has left the camera never changes, so one message went out
and the timer here stopped. It is now repeated at least every 0.2 s
(`FACE_HEARTBEAT_S`).

### The alert is spoken

```ts
export function speak(text: string): boolean {
  const synth = window.speechSynthesis;
  if (!synth) return false;
  synth.cancel();                    // never queue: a stale alert is worse than none
  synth.speak(new SpeechSynthesisUtterance(text));
  return true;
}
```

Speech, not a beep and not a banner. A student whose eyes have left the screen
**cannot read a banner** — that is the premise of the whole feature. The banner
goes up as well, for anyone who cannot hear it.

It is deliberately **not** behind the "Sound cues" setting. That setting exists so
a select does not click in a quiet library; an invigilation alert a student can
switch off is not an invigilation alert. It is announced in the quiz's own copy
instead, before the quiz starts.

### What is kept

```ts
{ onScreenPct, facePresentPct, lookAways, longestAwayS, alerts, calibrated, endedEarly }
```

Four figures and two counts. Never a trace of where the eyes went moment by
moment — the heatmap grid is coarse on purpose (64 × 36) and this is coarser
still. The backend clamps every one of them on the way in, because a browser can
send anything and a teacher reading "112 % focused" would rightly stop believing
the whole page.

## What the teacher sees, and how it is framed

`ClassProgressScreen` shows, under each quiz score:

> 👁 74.2% on screen · away 4× (longest 9s) · 2 alerts

and, at the top of the page where a teacher will read it:

> 👁 is how much of the quiz the student spent looking at the screen — a webcam
> estimate good to about a hand's width, so treat it as a reason to ask, not as
> evidence.

That sentence is part of the feature. A webcam gaze estimate is good to roughly a
hand's width on screen; presenting it as proof of anything would be a
misrepresentation of the method, and a page that invites a teacher to accuse a
student on this evidence would be a worse design than one with no gaze tracking
at all.

The same figures are shown to the student on their result screen. Measuring where
somebody looked and telling only their teacher about it is the part people
object to.

## Limitations

* **Calibration is per person and per sitting.** Move the laptop and the mapping
  is stale. `calibrated` is recorded with the result so a stale run is visible.
* **It cannot see a second screen, a person, or a book** — only that the student
  is not looking at the quiz. "Cheating analysis" overstates what this is;
  "attention analysis" is what the figures support, which is why that is the
  word used on the teacher's page.
* **A student who looks away and keeps their face to the camera**, reading
  something just beside the screen, will be caught; one who memorised an answer
  beforehand will not. This measures attention, not honesty.
