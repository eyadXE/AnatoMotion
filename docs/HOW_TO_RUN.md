# Running AnatoMotion yourself

## Start it

```bash
cd /home/pc/Desktop/HCI_project
scripts/dev.sh
```

Then open **http://127.0.0.1:5173**.

`Ctrl+C` in that terminal stops both halves. Nothing else needs starting: the
vision service opens the camera on its own when a session begins, and closes it
again when you sign out.

| | |
|---|---|
| Frontend | http://127.0.0.1:5173 |
| Vision service | http://127.0.0.1:8765/health |
| Camera preview | http://127.0.0.1:8765/preview |

`scripts/dev.sh --dev` adds the keyboard/mouse simulator, which is how the
end-to-end tests drive the app. Useful for checking a screen without standing in
front of the camera; **do not demo with it** — it is the one thing in the project
that lets a keyboard touch the interface.

## The first five minutes

The app has no accounts until you make them, and the face *is* the account.

1. **Sign up as the teacher.** On the welcome screen, point at *Sign up*, then
   *Teacher*, then hold still for the face scan. You are given a name like
   "Teacher 01".
2. **Sign up as a student.** Sign out, sign up again, choose *Student*. Use a
   different face — a photograph on a phone works, since there is no liveness
   check (see `docs/requirements/06-face-id.md`, which says why).
3. **Sign in as the teacher** and open *Modules & students*. Pick a module, hold
   still on the student's card to give it to them, then hold still on the
   **Quiz** box under their name to open its quiz.
4. **Sign in as the student.** Their home shows *My modules*.

## The two routes to a module

This is what the experiment compares, and both are in the same app.

**The gesture route.** On the student's start menu, open your gesture hand, close
it to a fist, open it again — all within about 1.6 seconds. The module list
appears; point at one to open it. Two steps.

**The object route.** Hold an organ card up to the camera. The app recognises
which one it is and opens **that module** directly. One step. Put the card down
before showing it again — the detector waits to see an empty frame, so that
holding it up cannot re-open the module over and over.

The cards are in `training/cards/` — one PNG per organ plus `sheet.png` with all
six. Open one on a phone and hold the phone up, or print the sheet.

Both routes are timed into `backend/logs/session-*.jsonl`:

```json
{"event":"route_start","method":"gesture"}
{"event":"route_open","method":"gesture","module":"heart","ms":505}
```

`method` is `gesture`, `object` or `pointer`. The pointer route (the button) is
the baseline the other two are measured against.

## If a gesture does not seem to work

Run the doctor. It prints exactly what the service sees, frame by frame.

```bash
scripts/dev.sh                                        # one terminal
uv run --project backend python scripts/gesture-doctor.py   # another
```

It arms every gesture and every stroke, then shows:

```
HAND ok    POSE thumbs_up  PEN lost  fps  30.1  conf 0.94
    thumbs-up      -> the menu (hold it still for 0.4 s)
>>> thumbs_up    start
>>> thumbs_up    end  <- THIS ONE FIRED
```

That tells you which link in the chain is missing: no hand at all, the wrong
pose, or a pose the machine saw but did not accept.

Three things worth knowing:

* **One hand is enough.** The gesture hand is whichever hand is not holding the
  pen. Raise one hand with no pen and it both points and gestures.
* **Gestures are per screen.** Each screen only arms the gestures its legend
  shows, so a gesture that works on the start menu is genuinely not listening in
  the viewer. The legend bar is never out of date — it is generated from the same
  list the service is sent.
* **There is no back gesture.** Back is the button in the top-left corner. The
  right swipe that used to do it was the least reliable gesture in the set and
  has been removed; inside a dialog, a drawn **✗** cancels.

## The gestures, in one list

| Gesture | What it does |
|---|---|
| 🖊️ Point with the pen, or your index finger | Moves the cursor |
| ⏱️ Hold the cursor still 0.8 s | Select |
| 🤏 Pinch tap | Select now |
| 🤏 Pinch and hold, push/pull | Zoom, or scroll the reading panel |
| ✊ Fist and move | Rotate the model |
| 👍 **Thumbs-up, held still 0.7 s** | **The menu.** Inside a dialog it confirms instead |
| ✊ **Open, close, open** | Your modules (student start menu) |
| ◯ ✓ ✗ ? ← → drawn in the air | Screen-specific; the legend says which |

## The AR view

Open a module (or *Start teaching → a module*), then **◳ AR** in the view tools,
and hold an **organ card** up to the camera — on your phone, or printed from
`training/cards/`.

The card is the only anchor. It used to try an ArUco marker, then the card,
then your open palm; the palm pose wobbled badly, and the organ silently
switching between the three made a bad pose impossible to diagnose. The card's
four corners and its known real height give a true 6-degree-of-freedom pose, so
the organ is drawn **life-size** and turns when you turn the card.

**If the organ looks mirrored, press ⇋ Flip.** Which way round it should sit
depends on the webcam and how it is mounted, and the maths cannot know that.
The button is only there while the AR view is on.

If the card is small on screen, bring it closer: under about 10 % of the frame
width it is ignored on purpose.

## Retraining the organ-card model

**Do this if the card detection misbehaves in your room.** The model is trained
partly on real frames of *one* room, and another room is another distribution.
Seven minutes, start to finish:

```bash
cd training
uv run python capture_frames.py negatives --seconds 40   # point the camera at your room, NO card in shot
uv run python build_dataset.py                           # the frames become the "no card" class
uv run python train.py --epochs 22
cp out/organ_cards.onnx ../backend/models/
```

`training/negatives/` holds photographs of whatever was in shot. It is
gitignored, it never leaves the machine, and `rm -rf training/negatives` after
training is safe — the model keeps what it learned.

### If you change the cards themselves

```bash
cd training
uv run python make_cards.py        # draw the six cards
uv run python build_dataset.py     # synthesise ~5 100 images
uv run jupyter lab organ_cards.ipynb     # the notebook: training, curves, export
```

The last cell copies `organ_cards.onnx` into `backend/models/`, which is where
the service looks. Without that file the object route is simply off and the rest
of the app is unaffected — which is deliberate, since the gesture route is the
other half of the comparison.

To check the model against a real camera rather than the held-out set:

```bash
cd training && uv run python check_live.py
```

## Tests

```bash
scripts/test-all.sh                     # everything below except the browser, about 15 s
scripts/test-all.sh --e2e               # and the browser tests, a few minutes

cd backend && uv run pytest -q          # the vision service
cd frontend && npm test                  # the browser logic
cd frontend && npx playwright test       # the whole app, end to end
```

The end-to-end suite starts its **own** vision service on port 8766 with its own
data directory, so it never touches the accounts you have been demonstrating
with.
