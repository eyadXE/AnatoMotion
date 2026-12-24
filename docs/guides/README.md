# Guides

How each part of AnatoMotion works, from the beginning: what it does, where the code is, the model
and its pipeline, how it plugs into the rest, how to test it, and its limits.

| Guide | Covers |
|---|---|
| [Object detection](object-detection.md) | the organ-card CNN trained from scratch, and the pen tracker |
| [Gaze and strokes](gaze-and-strokes.md) | webcam gaze by ridge regression, and the $1 stroke recogniser |
| [Facial expression](facial-expression.md) | six states from blendshapes, relative to each person's resting face |
| [Face identification](face-identification.md) | sign-in by face embedding |
| [AR and heuristics](ar-and-heuristics.md) | pose from the card's corners, and the heuristic evaluation |
| [Accounts, context, experiment](accounts-context-experiment.md) | roles and storage, the context rules, the ANOVA |

## The app in one paragraph

AnatoMotion teaches anatomy without a keyboard or a mouse. A webcam watches the
student. A tracked pen moves the cursor, holding still selects, and the free
hand makes gestures. The face signs you in. A card with an organ on it opens
that organ's lesson, and in the AR view the organ stands on the card. During a
quiz the app watches where the student is looking.

## Two programs

```mermaid
flowchart LR
  cam([Webcam]) --> B
  subgraph B[Vision service - Python]
    direction TB
    main[Main loop, about 30 per second<br/>hands, pen, organ card, AR pose]
    face[Face thread, about 10 per second<br/>expression, gaze]
    api[Accounts, modules, results<br/>stored as JSON files]
  end
  subgraph F[App in the browser - React and three.js]
    direction TB
    input[Input layer<br/>cursor, dwell, gestures]
    ctx[Context rules<br/>what should change on screen]
    screens[Screens<br/>viewer, quiz, teacher pages]
    input --> screens
    ctx --> screens
  end
  main -- WebSocket /ws --> input
  face -- WebSocket /ws --> ctx
  api -- HTTP /api --> screens
```

* The **vision service** ([`backend/`](../../backend/)) owns the camera and does
  all the seeing. It never decides what the screen should do.
* The **app** ([`frontend/`](../../frontend/)) owns the screen and does all the
  deciding. It never sees a camera frame, except as a picture behind the AR
  view.

They talk in small JSON messages, written down in one file on each side:
[`protocol.py`](../../backend/anatomotion_vision/transport/protocol.py) and
[`protocol.ts`](../../frontend/src/input/protocol.ts).

| Message | Says | Guide |
|---|---|---|
| `frame` | where the pen is, what the hand is doing, where the AR card is | [detection](object-detection.md), [AR](ar-and-heuristics.md) |
| `gesture` | a gesture finished | [gestures](../GESTURES.md) |
| `action` | a stroke was drawn in the air | [strokes](gaze-and-strokes.md) |
| `card` | an organ card was held up | [detection](object-detection.md) |
| `face` | the expression, and where the eyes are | [expression](facial-expression.md), [gaze](gaze-and-strokes.md) |
| `awareness` | the light, whether anyone is there, how long the session has been | [context](accounts-context-experiment.md) |

Signing in and everything about modules goes over HTTP instead.

## The central files

| File | What happens there |
|---|---|
| [`pipeline.py`](../../backend/anatomotion_vision/pipeline.py) | the two loops: every camera frame passes through here |
| [`config/default.yaml`](../../backend/config/default.yaml) | every threshold in the service, with a comment on each |
| [`ws_server.py`](../../backend/anatomotion_vision/transport/ws_server.py) | sends the messages above |
| [`App.tsx`](../../frontend/src/App.tsx) | connects the messages to the rest of the app |
| [`InteractionManager.ts`](../../frontend/src/input/InteractionManager.ts) | turns a cursor into a selection |

## Run it and test it

```bash
scripts/dev.sh               # then open http://127.0.0.1:5173
scripts/test-all.sh          # unit and integration tests, about 15 seconds
scripts/test-all.sh --e2e    # and the browser tests, a few minutes
```

To try the app as a user would, follow the
[user scenarios](../../deliverables/01-user-scenarios/README.md).
