# Scenario 3 — Reaching a module two ways

**Who** A student with at least one module.
**Goal** Open a module by gesture, then by card, and compare.
**Time** About six minutes.
**Needs** A camera and the organ cards from `training/cards/`.

> **The point of this scenario.** This is the experiment. The same
> destination, reached two ways: a gesture that reveals the list and then needs
> a second step, and a card that goes straight there. The app times both into
> the session log, so you do not need a stopwatch.

## Steps

1. **Sign in as a student** who has the Heart module.
   *Expect:* "My modules" on the start menu, saying how many you have.

2. **The pointer route (the baseline).** Point at *My modules*, hold still,
   then point at Heart.
   *Expect:* the Heart module opens.

3. **Go back to the start menu.**

4. **The gesture route.** Open your gesture hand, close it to a fist, open it
   again — all within about a second and a half.
   *Expect:* the module list appears. Point at Heart to open it.
   *If nothing happens:* the legend at the bottom shows "✊ Open, close, open".
   One hand is enough; you do not need the pen in the other.

5. **Go back to the start menu.**

6. **The object route.** Hold the **heart card** up to the camera, filling a
   good part of the frame.
   *Expect:* the Heart module opens **directly** — no list, one step.

7. **Put the card down, then show it again.**
   *Expect:* it opens again. (It will not fire twice while you keep holding it
   up — it waits to see an empty frame, so you cannot get stuck in a loop.)

8. **Show a card for a module you do not have.**
   *Expect:* a message saying so. It does not open a lesson nobody gave you.

9. **Read the times.**
   ```bash
   grep route_open backend/logs/session-*.jsonl | tail -5
   ```
   *Expect:* lines with `"method":"pointer"`, `"gesture"` and `"object"`, each
   with the elapsed `ms`.

10. **Sweep your open hand quickly to your left.**
    *Expect:* back one screen. Sweep again to go back further.

11. **Sweep your open hand to your right.**
    *Expect:* forward again, to the screen you just left.

## What you should be able to say afterwards

- The card route took one step, the gesture route two.
- The app recorded both without anyone holding a stopwatch.

## Record

| Step | Worked? | Time (ms from the log) |
|---|---|---|
| 2 Pointer route | | |
| 4 Gesture route | | |
| 6 Object route | | |
| 7 Put down, shown again | | |
| 8 Card for a module you lack | | |
| 10 Sweep left: back | | |
| 11 Sweep right: forward | | |
