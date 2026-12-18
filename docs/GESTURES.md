# Gestures (SPEC §4)

DH = dominant hand (holds the pen). NDH = non-dominant hand.

The gesture hand is whichever hand is *not* holding the pen. With both hands up that is the
NDH. With one hand up and no pen in it, that hand both points and gestures - otherwise
someone who picks up no pen and raises one hand would get a cursor and no gestures at all.

| ID | Input | Hand | How | Action | Where |
|---|---|---|---|---|---|
| P1 | Pen pointer | DH | Coloured pen tip in view | Moves the cursor | everywhere |
| P2 | Dwell | DH | Hold the cursor still on a target, 0.8 s (Settings: 0.6 / 0.8 / 1.2 s) | Select | every target |
| G1 | Pinch tap | NDH | Thumb + index together, release within 0.35 s, hand still | Select now | every target; on empty 3D space clears the selection |
| G2 | Pinch hold + push/pull | NDH | Keep pinching; move toward / away from camera; up/down | Zoom; scroll when pointing at the info panel | Viewer |
| G3 | Grab + move | NDH | Fist held 0.15 s, then move | Rotate the model | Viewer |
| G4 | Palm hold | NDH | Open hand, palm to camera, still 1 s | Pause menu | Start menu, Library, Viewer, Tutorial*, Settings, About |
| G5 | Swipe right | NDH | Open hand, fast sweep right (> 1/4 of the frame in 0.4 s) | Back / close overlay | Library → About, overlays |
| G6 | Thumbs-up | NDH | Thumb up, fingers curled, 0.4 s | Confirm the hovered option | Calibration, dialogs |
| F1 | Finger pointer | DH | Index fingertip | Replaces the pen after 3 s without it, or always in *Hand only* | everywhere |

\* In tutorial lesson 6 the palm hold and swipe are practised and don't navigate.

Rules: after any select there is a 400 ms cooldown and the cursor must leave the target before it
can be dwell-selected again; gestures not listed on the current screen's legend are ignored;
destructive buttons (Exit, Reset) need 1.5× the dwell time.

The legend on each screen is generated from that screen's bindings (`useBindings` in
`frontend/src/input/bindings.ts`), and the same list is sent to the vision service, which only
evaluates those gestures.
