# Scenario 7 — The app reads your expression and adapts

**Who** A student studying a module.
**Goal** See each expression recognised, and see the screen change because of it.
**Time** About five minutes.
**Needs** A camera, light on your face, and a module open.

> **The point of this scenario.** A camera that reads your face has to do
> something useful with what it reads, and has to tell you. Hold each expression
> as if someone across a table should notice it, and keep it for four seconds.

## Steps

1. **Open a module and look at the screen normally** for about ten seconds.
   *Expect:* a badge over the model reading *Focused*, with a percentage and
   "from facial movement". These seconds also teach the app your resting face.

2. **Smile.** *Expect:* the badge says you look happy, within about two seconds.

3. **Relax, then pull your eyebrows down and narrow your eyes**, as if reading
   small print.
   *Expect:* *confused*, and a banner pointing you to the gestures at the bottom.

4. **Relax, then pull your eyebrows down and press your lips together.**
   *Expect:* *frustrated*, and a banner saying that selecting now takes longer.
   Point at something: the ring fills more slowly.

5. **Relax, then pull the corners of your mouth down and raise the inner ends of
   your eyebrows.** *Expect:* *sad*. Nothing else changes, on purpose.

6. **Relax, then open your mouth wide, like a yawn, and hold it** for six seconds.
   *Expect:* *tired*, and a banner suggesting a break.

7. **Now just study, face in view, for ten seconds.**
   *Expect:* the screen comes alive: coloured light around the edges, stars and
   hearts floating up the sides, kind words, and a banner saying why. The organ
   stays clear, and the pen still works.

8. **Frown again, or leave the camera's view.** *Expect:* it fades away within about
   two seconds.

9. **Settings → Adaptive behaviour → Off**, then try step 3 again.
   *Expect:* the badge still reports, but the screen no longer changes.

## What you should be able to say afterwards

- Every expression that changed the screen said so, and said why.
- Happy and sad were reported but moved nothing.
- Ten seconds of focus was answered with something you could not miss.

## Record

| Step | Worked? | What actually happened |
|---|---|---|
| 1 Focused | | |
| 2 Happy | | |
| 3 Confused, with a hint | | |
| 4 Frustrated, slower selecting | | |
| 5 Sad | | |
| 6 Tired, suggests a break | | |
| 7 Colour after ten seconds | | |
| 8 It ends | | |
| 9 Off means off | | |

**If one never shows:** write down which, and what you did with your face. Each
has its own threshold in `backend/config/default.yaml` under `affect:`; lower it
a little and restart.
