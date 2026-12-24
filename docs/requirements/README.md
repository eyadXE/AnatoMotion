# Phase IV requirements — index

One document per item on the Phase IV grading sheet. Each explains **what the
item asks for**, **what we built**, **how it works** (with the real code and the
algorithm behind it), **how to test it** and **how to demo it**.

| # | Item | Marks | Document | Status |
|---|---|---|---|---|
| 1 | CRUD content based on the context | 2 | [01-crud-accounts.md](01-crud-accounts.md) | ✅ built — face sign-in, modules |
| 2 | Applying context-awareness service from scenario | 1 | [02-context-awareness.md](02-context-awareness.md) · the object route: [09-organ-cards.md](09-organ-cards.md) | ✅ built |
| 3 | Display AR object | 2 | [03-ar-object.md](03-ar-object.md) | ✅ built |
| 4 | Object detection & tracking using YOLO | 1 | [04-yolo-pen.md](04-yolo-pen.md) | ⚙ code built, model to train |
| 5 | Action recognition using $1 (objects + skeleton) | 1 | [05-dollar-actions.md](05-dollar-actions.md) | ✅ built |
| 6 | Capture user ID using face identification | 1 | [06-face-id.md](06-face-id.md) | ✅ built |
| 7 | Facial expression monitoring + adaptive interface | 1 | [07-expression.md](07-expression.md) · in the scenario: [10-quiz-attention.md](10-quiz-attention.md) | ✅ built |
| 8 | Gaze tracking heatmap + adaptive interface | 2 | [08-gaze-heatmap.md](08-gaze-heatmap.md) · in the scenario: [10-quiz-attention.md](10-quiz-attention.md) | ✅ built |
| 9 | Record experiments for 5 users | 1 | [guide](../guides/accounts-context-experiment.md) | ✅ done |
| 10 | Writing results of the experiments using ANOVA | 2 | [guide](../guides/accounts-context-experiment.md) | ✅ done |
| 11 | Analysis of the heuristic evaluation | 1 | [guide](../guides/ar-and-heuristics.md) | ✅ done |

Two documents cover work that spans more than one item, because the scenario
asks for them together rather than separately:

| | | |
|---|---|---|
| [09-organ-cards.md](09-organ-cards.md) | The CNN we trained from scratch: a card opens its module | items 2, 4 |
| [10-quiz-attention.md](10-quiz-attention.md) | The expression badge while studying, and the spoken attention alert during the quiz | items 7, 8 |

*"Drafted"* means the design is agreed and the decisions are locked (see
[../DECISIONS.md](../DECISIONS.md)), but the code is not written yet.

The working checklist, and the requirements read out of the scenario, are in
[../PHASE4_PLAN.md](../PHASE4_PLAN.md). How to start the app and demonstrate it:
[../HOW_TO_RUN.md](../HOW_TO_RUN.md).

## The scenario everything follows

Items 1–8 serve one scenario:

**1. Dr. Hani — 10:05, lecture hall, projector.** He signs in by face
(**item 6**) and picks *Start teaching → Heart*. The app switches to a lecture
layout: the organ fills the screen, part names are large enough for the back
row, and nothing is written to his personal progress. He switches on the **AR**
view and holds up a marker card; the heart appears in his hand at life size
(**item 3**), and turning the card shows the class its posterior surface. Then he
opens *Modules & students*: he holds still on Nour's card to give her the heart
module, and again on the **Quiz** box under her name to open its quiz
(**item 1**). He signs out; the camera releases.

**2. Nour — 20:40, bedroom.** She signs in by face (**item 6**). Her home screen
is her own modules and nothing else — there is no library to browse. She reaches
them one of two ways: she opens and closes her hand, or she holds the heart card
up on her phone and goes straight in (**item 2**, the object route, which uses
the CNN we trained in **item 4**'s runtime). While she studies, a badge reports
what the camera reads from her face (**item 7**).

She starts the quiz: **hover labels and the info panel disappear**, so she must
find the mitral valve from memory by pointing (**item 2**). Gaze tracking
watches whether she is still looking at it; when she turns away for several
seconds the app **says so out loud** (**item 8**). She answers by pointing and
pinch-tapping, and hands the quiz in deliberately (**item 5**). 4/5.

**3. Dr. Hani — next morning.** His results page shows who finished, their
scores, the questions they looked stuck on (**item 7**), where their attention
went, and how much of the quiz they spent looking at it (**item 8**).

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
