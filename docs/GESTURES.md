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
| G6 | Thumbs-up | NDH | Thumb clearly out and up, fingers curled, held still 0.7 s | **Menu** everywhere; **Confirm** inside a dialog | every screen; dialogs |
| G8 | Count 1–4 | NDH | That many fingers up, **thumb folded in**, 0.6 s | Pick that option | Quiz (choice questions) |
| G7 | Hand pump | NDH | Open, close to a fist, open again, within 1.6 s | Open my modules | Start menu |
| F1 | Finger pointer | DH | Index fingertip | Replaces the pen after 3 s without it, or always in *Hand only* | everywhere |

**One gesture, two meanings — and why that is safe.** A dialog is a *modal*
binding scope: it replaces every binding beneath it while it is open, so inside
one the thumbs-up means Confirm and the Menu binding does not exist. The legend
at the bottom of the screen is generated from whichever scope is active, so it
always says which of the two is in force.

## Two gestures were retired after testing with the real camera

| Was | Why it is gone | What to do instead |
|---|---|---|
| **G4 Palm hold → menu** | An open palm is also the resting shape of a hand that simply happens to be in frame, so the menu opened on its own. | **Thumbs-up.** A shape nobody makes by accident, and it is held for 0.4 s rather than 1 s. |
| **G5 Swipe right → Back** | The one gesture fast enough to blur the hand, and the least reliable of the six in practice. | The **Back button** in the top-left corner, which was always there. Inside a dialog, a drawn **✗** cancels. |

**The thumbs-up had to be made deliberate.** At 0.4 s with a looser thumb test
it kept opening during a hand pump: the fist in the middle of a pump is "all
four fingers curled", which is most of a thumbs-up, and nobody tucks their
thumb in to make a quick fist. It now needs a *longer* thumb than "extended"
does (`thumb_up_extend`), a 0.7 s still hold, and it stands down entirely while
a pump is under way.

The `sweep_right` $1 *stroke* still exists — it is one of the six templates the
recognizer knows (item 5) — but it no longer means Back. In the viewer's air
commands it steps to the previous structure, the mirror of the left sweep.

Rules: after any select there is a 400 ms cooldown and the cursor must leave the target before it
can be dwell-selected again; gestures not listed on the current screen's legend are ignored;
destructive buttons (Exit, Reset) need 1.5× the dwell time.

The legend on each screen is generated from that screen's bindings (`useBindings` in
`frontend/src/input/bindings.ts`), and the same list is sent to the vision service, which only
evaluates those gestures.
