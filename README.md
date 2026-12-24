# AnatoMotion

[![CI](https://github.com/eyadXE/AnatoMotion/actions/workflows/ci.yml/badge.svg)](https://github.com/eyadXE/AnatoMotion/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/python-3.11-blue)
![React 18](https://img.shields.io/badge/React-18-61dafb)

**A 3D anatomy tutor you control without touching anything.** One ordinary webcam tracks a pen, both hands, the face and the eyes in real time. A CNN I trained from scratch recognises printed organ cards. Everything runs locally on a laptop CPU, and no camera frame leaves the machine.

![Exploring the heart: the 3D viewer, tools, and the gestures available on this screen](docs/screenshots/07-module-viewer.png)

## The AI inside

| Capability | Approach | Model |
|---|---|---|
| **Organ-card recognition** | two-headed CNN (which card, and where) plus a geometric check | **trained from scratch**, 214k parameters |
| **AR pose** | card corners, planar PnP, adaptive smoothing | classical vision |
| **Gaze tracking** | ridge regression fitted to each person from 9 calibration dots | **my own**, on MediaPipe landmarks |
| **Facial expression** | 52 blendshapes compared with the person's own resting face; PERCLOS for tiredness | **my own rules**, on MediaPipe |
| **Air-drawn commands** | the $1 recogniser, implemented from the paper | **my own**, no training data |
| **Hand gestures** | state machines over 21 landmarks, One-Euro smoothing | **my own rules**, on MediaPipe |
| **Face sign-in** | 128-d embeddings and cosine similarity | pretrained YuNet and SFace |

### Case study: the model that saw hearts in an empty room

The first card detector scored above 99% on validation. In a real room with no card in view, it answered "heart" on **368 of 452 frames**. The validation set came from the same generator as the training set, so the score had only proved that the network learned the generator.

Two changes fixed it, without touching a threshold:

1. **Real negatives.** Frames of the actual room became the background class, and the backdrop behind the synthetic cards.
2. **A geometric gate.** A prediction only counts if the image contains a four-cornered shape in that card's colour. The same corners then give the AR pose.

| | Before | After |
|---|---|---|
| False positives in the empty room | 368 / 452 | **0 / 452** |

That is one room, and the new negatives came from it, so another room needs its own check. Details: [organ-card write-up](docs/requirements/09-organ-cards.md).

Profiling the gate later showed one morphological step dominating its cost. I moved that step to a small copy of the mask and kept the corners at full resolution:

| Gate, on simulated 720 px frames | Before | After |
|---|---|---|
| 95th-percentile time | 20.7 ms | **5.4 ms** |
| Mean IoU with the true card box | 0.813 | **0.840** |

### Latency

Per 1280x720 frame on a laptop CPU (Intel i7-8750H), including pre- and post-processing. Reproduce with [`benchmark_models.py`](backend/tools/benchmark_models.py).

| Model | Median |
|---|---|
| Organ card, CNN only | 0.8 ms |
| Organ card, CNN and geometric gate | 3.1 ms |
| Hand landmarks (no hand in view, so palm detection only) | 13.2 ms |
| Face landmarks and blendshapes | 9.0 ms |
| Face detection and embedding, at sign-in only | 37.8 ms |

## Architecture

```mermaid
flowchart LR
  cam([Webcam]) --> P
  subgraph S[Vision service: Python]
    P[Perception<br/>hands, pen, face, cards] --> I[Interpretation<br/>gestures, gaze, expression, strokes]
    I --> T[Transport]
    A[(Accounts, modules,<br/>results)]
  end
  subgraph W[App: React and three.js]
    M[Interaction manager<br/>dwell, cooldown, hit-testing] --> U[3D viewer, quiz,<br/>teacher screens]
    C[Context rules] --> U
  end
  T -- WebSocket --> M
  T -- WebSocket --> C
  A -- HTTP --> U
```

- **The service says what happened; the app decides what it means.** They share one small message protocol, and raw landmarks never reach a screen.
- **The newest frame wins.** Stale frames are dropped, never queued, so latency cannot build up.
- **Models run only when a screen needs them.** Expression and gaze share one face pass at 10 fps.
- **PyTorch is not a runtime dependency.** The CNN is exported to ONNX (861 KB) and runs in OpenCV.

## Does it work for people?

In a within-subjects study, five users opened a module both ways. Showing a card took 46.6 s on average, against 70.4 s for the hand gesture, which is **34% less** (repeated-measures ANOVA, F(1, 4) = 13.13, p = 0.022). All five were faster with the card. The sample is small and the order of the two routes was not recorded, so practice may explain part of the gain. [Workbook](deliverables/02-experiment/) · [Analysis](docs/guides/accounts-context-experiment.md)

<p>
  <img src="docs/screenshots/12-air-commands.png" width="49%" alt="Air drawing switched on, with the available commands">
  <img src="docs/screenshots/08-quiz-choice.png" width="49%" alt="A quiz answered by pointing">
</p>

## What it does

- **Study:** rotate, zoom and look inside six organs by hand, or place one in the camera picture with AR.
- **Quiz:** answer by pointing. The app speaks up when your eyes leave the screen, and closes the quiz the second time.
- **Teach:** assign modules, open quizzes, and see scores, confusing questions and attention heatmaps.
- **Adapt:** it responds to dim light, shaky tracking, confusion or tiredness, always says why, and can be switched off.

## Run it

You need Ubuntu 22.04 or later, [`uv`](https://docs.astral.sh/uv/), Node.js 20.19 or later, a webcam, and a pen with a neon-green cap.

```bash
git clone https://github.com/eyadXE/AnatoMotion.git && cd AnatoMotion
scripts/setup_ubuntu.sh      # once: environments and models
scripts/dev.sh               # then open http://127.0.0.1:5173
scripts/dev.sh --dev         # or: no camera needed, the mouse stands in for the pen
```

Without a pen, your index fingertip becomes the pointer after 3 seconds. With no keyboard in the interface, [how to run it](docs/HOW_TO_RUN.md) and [the gestures](docs/GESTURES.md) are worth a look first.

## Tests

```bash
cd backend  && uv run python -m pytest       # 465 tests
cd frontend && npm test                      # 141 tests
cd frontend && npm run test:e2e              # 30 browser tests
```

Gestures are tested by replaying synthetic landmark sequences, so they need no camera.

## Find your way around

| Path | What |
|---|---|
| [`docs/guides/`](docs/guides/README.md) | how each AI component works, with its limits |
| [`docs/CODE_GUIDE.md`](docs/CODE_GUIDE.md) | the codebase in a page, and a reading order |
| [`docs/DECISIONS.md`](docs/DECISIONS.md) | the design decisions, and why |
| [`training/`](training/README.md) | dataset synthesis, the CNN, and its export |
| [`backend/`](backend) · [`frontend/`](frontend) | the vision service · the app |
| [`SPEC.md`](SPEC.md) | the full design specification |

## Limitations

- Detecting **any** pen with YOLO is written and tested, but that model is not trained yet, so the app follows a coloured cap.
- Gaze from a webcam is accurate to about a hand's width: enough for "looking away", not for reading.
- Expressions are not emotions, so the app only offers help and never judges.
- Face sign-in has no liveness check, so a photograph can pass. It is a convenience, not security.
- The anatomy text is a draft that has not been reviewed by a medical expert, and the arm model is a placeholder.

## Credits

3D organs: HRA (HuBMAP) reference organs, CC BY 4.0, see [credits](frontend/public/content/CREDITS.md). Landmarks: MediaPipe. Face models: OpenCV Zoo.

**Author:** Eyad Magdy · [Portfolio](https://eyadXE.github.io) · [GitHub](https://github.com/eyadXE)
