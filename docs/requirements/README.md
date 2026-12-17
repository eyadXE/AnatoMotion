# Phase IV requirements — index

One document per item on the Phase IV grading sheet. Each explains **what the
item asks for**, **what we built**, **how it works** (with the real code and the
algorithm behind it), **how to test it** and **how to demo it**.

| # | Item | Marks | Document | Status |
|---|---|---|---|---|
| 1 | CRUD content based on the context | 2 | [01-crud-accounts.md](01-crud-accounts.md) | ✅ built — face sign-in, modules |
| 2 | Applying context-awareness service from scenario | 1 | [02-context-awareness.md](02-context-awareness.md) | ✅ built |
| 3 | Display AR object | 2 | [03-ar-object.md](03-ar-object.md) | ✅ built |
| 4 | Object detection & tracking using YOLO | 1 | [04-yolo-pen.md](04-yolo-pen.md) | ⚙ code built, model to train |
| 5 | Action recognition using $1 (objects + skeleton) | 1 | [05-dollar-actions.md](05-dollar-actions.md) | ✅ built |
| 6 | Capture user ID using face identification | 1 | [06-face-id.md](06-face-id.md) | ✅ built |
| 7 | Facial expression monitoring + adaptive interface | 1 | [07-expression.md](07-expression.md) | ✅ built |
| 8 | Gaze tracking heatmap + adaptive interface | 2 | [08-gaze-heatmap.md](08-gaze-heatmap.md) | ✅ built |
| 9 | Record experiments for 5 users | 1 | — | **owned by the team** |
| 10 | Writing results of the experiments using ANOVA | 2 | — | **owned by the team** |
| 11 | Analysis of the heuristic evaluation | 1 | — | to be decided |

*"Drafted"* means the design is agreed and the decisions are locked (see
[../DECISIONS.md](../DECISIONS.md)), but the code is not written yet.

## The scenario everything follows

Items 1–8 serve one scenario, agreed with the team:

**1. Dr. Hani — 10:05, lecture hall, projector.** He signs in on the room laptop
and picks *Start lecture → Heart*. The app switches to a lecture layout: the
organ fills the screen, part names are large enough for the back row, and
nothing is written to his personal progress. He holds up a marker card and the
heart appears in his hand at life size (**item 3**); he turns the card and the
class sees the posterior surface. Before leaving he opens *Assign*: ticks
*mitral valve* and *aortic valve*, attaches a five-question quiz, sets it due
tomorrow, assigns it to his class (**item 1**). He signs out; the camera
releases.

**2. Nour — 20:40, bedroom.** She signs in — by face, if she has enrolled
(**item 6**). Her home screen's first action is *"Heart valves — due tomorrow"*,
not "Continue: Liver" (**items 1, 2**). She studies the two valves; the app
marks 2/2 parts viewed. Then she starts the quiz: **hover labels and the info
panel disappear**, so she must find the mitral valve from memory by pointing
(**item 2**). She answers by pointing and pinch-tapping, submits with a drawn
check mark (**item 5**). 4/5.

**3. Dr. Hani — next morning.** His class view shows who finished, their scores,
the question they looked confused on (**item 7**) and where their attention
actually went (**item 8**).

## The three rules every adaptive behaviour obeys

Agreed once, and they apply to items 2, 7 and 8 alike:

1. **Every adaptation announces itself.** A banner names what changed and why.
   Silent adaptation is bad HCI (Norman: feedback) and makes the system feel
   haunted.
2. **Every adaptation is reversible.** Settings → *Adaptive behaviour: Off*, and
   anything adapted can still be set by hand.
3. **No adaptation ever changes what a gesture means.** Timing, layout and what
   is shown may adapt; the SPEC §4 vocabulary never does. This is what keeps the
   design Phase I was graded on intact.
