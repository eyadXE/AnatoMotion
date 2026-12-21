# Scenario 1 — A new student signs up and gets going

**Who** Nour, a first-year medical student who has never opened the app.
**Goal** Have an account and reach the start menu.
**Time** About four minutes.
**Needs** A camera. No account yet.

> **The point of this scenario.** There is no keyboard and no mouse anywhere in
> this app, so signing up has to work by pointing and by face alone. If a new
> student cannot get in, nothing else matters.

## Steps

1. **Open the app.** http://127.0.0.1:5173
   *Expect:* the welcome screen, with a live camera preview and two choices,
   *Sign in* and *Sign up*.

2. **Point at *Sign up* and hold still** for about a second.
   *Expect:* the cursor ring fills as you hold, then the choice is taken.
   *If the cursor is not there:* check the PEN and HAND chips at the top right.

3. **Point at *Student*.**
   *Expect:* the role is chosen and the face scan begins with a countdown.

4. **Look at the camera until the countdown finishes.**
   *Expect:* a name like "Student 03" is given to you, and the app moves on.
   There is no typing: the face is the account.

5. **Work through calibration.** Pen, hand, corners, then gaze.
   *Expect:* the gaze step waits until the camera can see your face. Then
   **nine dots** cover the *whole screen*, with nothing else on it: no cursor,
   no buttons. The app stops looking for the pen and your hands until the dots
   are done, so they cannot disturb it.

6. **Do the gaze step properly.** Put the pen down. Keep your head still and
   move only your eyes. Follow each dot.
   *Expect:* after about 13 seconds, "Gaze calibrated — accurate to about N% of
   the screen".
   *If it says it was too inaccurate:* that is the app refusing a bad fit
   rather than pretending. Point at *Try again*, with more light and your head
   still.

7. **Arrive at the start menu.**
   *Expect:* "Welcome back, Student 03", a **My modules** button, and the
   legend at the bottom showing the gestures this screen listens for.

8. **Sign out, then sign in again.**
   *Expect:* straight to the start menu. You do not calibrate twice.

## What you should be able to say afterwards

- You never touched a keyboard or a mouse.
- You were told what the camera could see at every step.
- The gaze step either worked or said plainly that it had not.

## Record

| Step | Worked? | What actually happened |
|---|---|---|
| 1 Welcome screen | | |
| 2 Point and dwell | | |
| 3 Choose student | | |
| 4 Face scan | | |
| 5 Calibration starts | | |
| 6 Gaze: nine dots, full screen | | |
| 7 Start menu | | |
| 8 Second sign-in skips calibration | | |

**Gaze accuracy reported:** ____ %
