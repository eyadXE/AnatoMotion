# Item 2 — Applying a context-awareness service from the scenario (1 mark)

> **What the brief asks:** *"Applying context awareness service from Scenario."*
> The scenario in the report must not be decoration: the situations written into
> it have to be **sensed at runtime** and **change the interface**.

**Status: built.** Backend 152 tests, frontend 75 unit tests, 10 Playwright
end-to-end tests, all green.

---

## 1. The scenario, and what the app senses in it

| Scenario moment | Context sensed | What the app does |
|---|---|---|
| Dr. Hani signs in | **who** — role = teacher | He gets the teaching screen, not the start menu |
| He presses *Start teaching* | **what** — activity = lecture | Labels scale up for the back row, the reading panel goes, nothing is written to his own progress |
| Nour signs in with a quiz waiting | **when** — a quiz is open and not sat | Her modules button says how many are waiting; the context service reads it as work outstanding |
| She opens her modules | **what** — the route she took | `gesture`, `object` or `pointer` is logged with how long it took, which is the comparison in [09-organ-cards.md](09-organ-cards.md) |
| She starts the quiz | **what** — activity = quiz | Hover names and the info panel disappear: she must find the valve from memory |
| Her room is dim / the pointer is jittery | **where** — lighting, tracking | A hint to turn a light on; dwell time stretches by 40 % so a shaky pointer does not misfire |
| She puts the pen down to answer her phone | **where** — presence | The session auto-pauses and the quiz timer freezes; picking the pen up resumes it |
| She has been at it for half an hour | **when** — session length | A short break is suggested |

That is context as **who + what + when + where** — the same four axes as the
PACT analysis in Phase I, which is how this item ties back to the earlier phase.

Three of the signals (lighting, tracking, presence) are computed from data the
vision pipeline **already produces**, so the whole item costs nothing per frame.

---

## 2. Architecture: one bus, two halves

```
   clock ─┐
 lighting ─┤   ContextService (backend)      ┌─► display rules (label size, panel)
 tracking ─┼─► debounce + fuse ──awareness──►│─► interaction rules (dwell, pause)
 presence ─┤        (WebSocket)              └─► announce ("Lecture mode on")
  role ────┤                                    ▲
 activity ─┤                                    │
 due date ─┘                             the rule table
      ▲   ▲                            core/context.ts
  item 7 emotion   item 8 gaze  ← later items plug in as extra signals
```

**The backend publishes signals, not decisions.** What to do about "the room is
dim" is a question about the interface, so the rule table lives in the browser.
That keeps the table printed in the report and the code that runs **the same
thing** — the report cannot describe behaviour the app does not have.

Items 7 (expression) and 8 (gaze) are two more signals on this same bus, which
is why they are cheaper built on top of this than alone.

---

## 3. The algorithm: debouncing, and why it is the whole trick

Raw signals flicker. A hand wobbles for two frames; a cloud passes the window.
An interface that reacts to flicker is *worse* than one that never adapts,
because the user cannot build a model of it. So no signal is published until its
new value has persisted continuously for a configured time.

[`services/context/service.py`](../../backend/anatomotion_vision/services/context/service.py):

```python
class _Debounced:
    """Holds a value until a different one has persisted long enough."""

    def observe(self, raw: str, now: float) -> bool:
        if raw == self.value:            # nothing new
            self._candidate = None
            return False
        if raw != self._candidate:       # a new candidate starts its clock
            self._candidate = raw
            self._since = now
            return False
        if now - self._since >= self.hold_for(raw):   # it held: publish
            self.value = raw
            self._candidate = None
            return True
        return False
```

The hold time depends on **which way** the signal is moving, which matters:

```python
self._presence = _Debounced(
    "away",
    {"away": 20.0,    # putting the pen down for 15 s is not leaving
     "present": 0.2}, # but coming back must feel instant
    1.0,
)
```

Lighting gets a second mechanism on top — **hysteresis**, so a reading sitting
exactly on a threshold cannot oscillate:

```python
def _light_level(self, luminance: float) -> str:
    current = self._lighting.value
    m = self.light_margin
    if current == "dark":
        # to stop being "dark" the room must get clearly brighter, not just a shade
        return "dark" if luminance < self.dark_below + m else (...)
```

This is the same idea as a Schmitt trigger in electronics: different thresholds
for entering and leaving a state.

Finally, session length is published in **whole minutes only**, so a value that
changes continuously cannot turn into a 30 Hz stream of messages:

```python
minutes = float(int((now - self._started) / 60.0))
if minutes != self._snapshot.sessionMinutes:
    changed = True
```

The message goes out **only when the snapshot changes**, exactly like `status`:

```python
def _awareness_payload(self) -> str | None:
    snapshot = self.source.awareness()
    if snapshot == self._last_awareness:
        return None          # an unchanged context is not re-sent
    self._last_awareness = snapshot
    return json.dumps(protocol.awareness_message(snapshot))
```

---

## 4. The rule table

[`frontend/src/core/context.ts`](../../frontend/src/core/context.ts) — this is
the table the report prints, and it is executable:

```ts
export const RULES: Rule[] = [
  { id: 'lecture',
    because: 'Lecture mode: large labels for the room, and nothing recorded to your own progress.',
    optional: false,
    when: (c) => c.activity === 'lecture',
    effect: { labelScale: 1.6, hideInfoPanel: true, recordProgress: false } },

  { id: 'quiz',
    because: 'Quiz: structure names are hidden, so you find them from memory.',
    optional: false,
    when: (c) => c.activity === 'quiz',
    effect: { hideHoverLabels: true, hideInfoPanel: true } },

  { id: 'dim-room',
    because: 'The room is dim — turn a light towards you so the camera can see the pen.',
    optional: true,
    when: (c) => c.lighting !== 'ok' && c.presence === 'present',
    effect: { hint: 'Turn a light towards you' } },

  { id: 'unsteady-tracking',
    because: 'Tracking is unsteady, so holding still to select takes a little longer.',
    optional: true,
    when: (c) => c.tracking === 'unsteady',
    effect: { dwellScale: 1.4 } },

  { id: 'stepped-away',
    because: 'Paused — you stepped away. Pick the pen back up to carry on.',
    optional: true,
    when: (c) => c.presence === 'away' && c.sessionMinutes > 0,
    effect: { autoPause: true } },

  { id: 'long-session',
    because: 'You have been at this for a while — a short break helps it stick.',
    optional: true,
    when: (c) => c.sessionMinutes >= 25 && c.presence === 'present',
    effect: { hint: 'Time for a short break?' } },
];
```

Effects from every firing rule are merged, so a lecture in a dim room with shaky
tracking produces big labels **and** a lighting hint **and** a longer dwell:

```ts
export function effectsFor(c: ContextState): Effects {
  let out = { ...NO_EFFECTS };
  for (const rule of activeRules(c)) out = { ...out, ...rule.effect };
  return out;
}
```

---

## 5. Three invariants, each one enforced by a test

1. **Every adaptation announces itself.** Each rule carries a `because`
   sentence, shown by [`AdaptiveBanner`](../../frontend/src/ui/AdaptiveBanner.tsx)
   the moment the rule starts applying. An interface that quietly changes its
   own behaviour gives the user nothing to learn from (Norman: feedback, visible
   system state).
   *Test: every rule's `because` is a real sentence.*

2. **Every adaptation is reversible.** Settings → **Adaptive behaviour: Off**
   switches off every rule marked `optional`. Activity rules (lecture, quiz) are
   not optional, because hiding the answers is what a quiz *is*, not a comfort
   feature.
   *Test: with `adaptive: false`, a dark room with shaky tracking and 40 minutes
   elapsed produces exactly no effects — but a quiz still hides the names.*

3. **No adaptation ever changes what a gesture means.** Rules may change timing,
   layout and what is shown. The SPEC §4 vocabulary never moves — which is what
   keeps the interaction design Phase I was graded on intact.
   *Test: every rule's `effect` keys are checked against the allowed set.*

---

## 6. Evidence that it ran

Both halves write to the session log, so the Phase IV analysis can report how
often each adaptation fired:

```ts
log({ event: 'context_change', signal: 'lighting', from: 'ok', to: 'dim' });
log({ event: 'adaptation', rule: 'unsteady-tracking', because: '…' });
```

**A bonus for item 10:** because adaptation can be switched off, the experiment
can run **technique × adaptive** as a 2×2 within-subjects design and report an
interaction effect, instead of a single comparison — at no extra implementation
cost.

---

## 7. How to test it

```bash
cd backend  && uv run pytest tests/test_context.py -v   # 24 tests
cd frontend && npm test -- context                      # the rule table
cd frontend && npx playwright test context              # the browser
```

The backend tests cover the parts that are easy to get wrong: a flickering
signal never changes the published level, a reading on a threshold does not
oscillate, one bad frame does not make tracking "unsteady", 15 seconds with the
pen down is not "away", and session minutes tick once a minute rather than 899
times.

## 8. Demo script (3 minutes)

1. Sign in as the teacher → *Start teaching* → open the Heart.
   **The banner says "Lecture mode", labels are large, the panel is gone.**
2. *End lecture · back to teaching* → sign out.
3. Sign in as the student → **their home is their own modules and nothing
   else** → open one three ways in turn: the button, the open-close-open
   gesture, and an organ card held up to the camera. **The card goes straight
   into that module**; all three are timed into the session log.
4. *Take the quiz* → **the names vanish and the banner explains why**.
5. Put the pen down (or cover the camera) for 20 s → **the session pauses, and
   the quiz timer stops**.
6. Dim the room → **"Turn a light towards you"**, and dwell gets slower.
7. Settings → *Adaptive behaviour: Off* → steps 5 and 6 stop happening; step 4
   still does.

## 9. Screenshots

| | |
|---|---|
| [`07-assigned-work.png`](../screenshots/07-assigned-work.png) | the assignment strip in the viewer |
| [`08-quiz-choice.png`](../screenshots/08-quiz-choice.png) | a quiz question answered by pointing |
| [`09-quiz-point.png`](../screenshots/09-quiz-point.png) | quiz mode: names hidden, with the reason announced |
| [`10-lecture-mode.png`](../screenshots/10-lecture-mode.png) | lecture layout |
