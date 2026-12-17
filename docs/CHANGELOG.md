# Changelog

## v1 app: M3 UI shell, M4 Library + Viewer, M5 Info panel, M6 Calibration + Tutorial + About, M8 logging (2026-10-16)

**Demo:** `scripts/dev.sh`, open http://127.0.0.1:5173. First run: boot → calibration → tutorial →
start menu. Start studying → pick Heart → point at a chamber (name label appears) → hold still or
pinch-tap to select it (others fade, info panel fills) → fist to rotate, pinch-hold to zoom →
open palm for the pause menu → swipe right to go back. Without a camera: `scripts/dev.sh --dev`
and use the mouse (see README).

- **M3:** router + feature registry (`features/*/index.ts`), global top bar (corner Back,
  breadcrumb, PEN/HAND chips, camera preview), legend generated from bindings, DwellCursor states,
  InteractionManager (dwell, drift, cooldown, leave-to-reselect, magnetism, modal layers, pick
  targets with 120 ms hysteresis), S2 Start menu, S7 Settings (constrained controls, instant,
  "Saved" toast), Pause overlay, Confirm dialog (1.5× dwell on destructive), tracking-lost and
  reconnect banners, palm-hold progress ring.
- **M4:** S3 Library from `organs.json` (Figma illustrations); S4 Viewer with the HRA heart,
  brain, lungs, liver and kidney (optimized to ≤ 133 k triangles each) and an arm placeholder;
  grab-rotate, pinch push/pull zoom, view tools, 0.6–4× and ±80° clamps, reset animation,
  auto-rotate, hover label via raycast, "Show inside".
- **M5:** S5 Info panel with tabs from the `viewer.info.tabs` slot, fade-others selection,
  related structures, dwell scroll zones and pinch-scroll; 52 parts across 6 organs (draft text).
- **M6:** S0 Boot status, S1 calibration wizard (pen, hand + thumbs-up / switch hands, corners →
  interaction box saved on disk), lighting check, skip; S6 six lessons with success checks;
  S8 About with credits and the hidden study participant panel.
- **M8 (partial):** session logging to `backend/logs/`, `tools/export_logs.py` CSV, sound cues,
  large text, high contrast.
- Tests: backend 60, frontend 24 unit + 2 Playwright e2e, all green. Layout checked at 1920×1080
  and 1366×768 in headless Chrome.
- **Not verified with real hands/pen yet:** the gesture-driven flows (calibration, tutorial,
  viewer) were tested with the mouse simulator and with the camera running, but not performed by a
  person.


## M2 Pen (color mode) (2026-10-16)

**Demo:** run `scripts/dev.sh`, hold a pen with a neon-green cap in your dominant hand. The
cursor ring follows the cap; the preview shows a teal circle on it and the interaction box
outline. The PEN chip turns green. Hide the pen: the cursor holds for 100 ms, then disappears.
After 3 s your index fingertip takes over (toast, PEN chip "Fingertip"). Show the pen again
and it takes back over.

- Color-tip detector: HSV presets, size limits, full-res sub-pixel refinement.
- Pen selection by track continuity and nearness to a hand (distractor rejection).
- Pen hand = DH in the handedness vote.
- Interaction box (central 60 % × 60 %) → viewport, clamped; One-Euro smoothing (3 levels).
- F1 finger fallback after 3 s without a pen; Hand-only mode; `settings` message applies
  `mode`, `smoothing`, `penDetector`, `dominantHand` live.
- `TrackingChip` (PEN, HAND) and `Toast` components.
- Recordings now include pen candidates.
- **Measured:** 30.5 fps (min 28.5), latency 16 ms median / 20 ms p95 with pen detection on;
  no false pen detections in the room over 10 s.
- Tests: backend 54, frontend 10, all green.
- **Not yet verified with a real pen** at 40–100 cm (synthetic images cover 1.5 cm caps at
  those distances).


## M1 Hands → events (2026-10-16)

**Demo:** run `scripts/dev.sh`, open http://127.0.0.1:5173. The right card shows the camera
preview with your hand skeletons (gesture hand in teal, pen hand in white) and the current pose.
Raise your non-dominant hand (left, by default) and try each gesture. The **Gestures** log shows
each one firing, and palm hold / thumbs-up show a progress bar while you hold them.

- Camera thread (L0) keeps only the newest frame and survives unplug/replug (retries every 2 s).
- MediaPipe Tasks HandLandmarker (L1), 2 hands, 640×360, CPU.
- DH/NDH assignment with 10-frame handedness voting (L2).
- G1–G6 state machines with start/progress/end/cancel phases, mutual exclusion, active-bindings
  filter; continuous zoom/rotate/scroll deltas.
- `frame` + `gesture` + `status` messages per §6.2, pushed as soon as state is ready; status is
  re-sent when it changes (camera lost, lighting dark).
- `/preview` MJPEG, 320×180 at 10 fps, with skeleton overlays.
- Lighting check (mean luminance with hysteresis), shown as a banner.
- `tools/record_session.py` and `tools/replay_session.py`; 19 synthetic fixtures.
- **Measured on the target laptop (i7-8750H, built-in 720p webcam), no hands in view:**
  pipeline 30.6 fps (min 29.4), capture-to-publish latency 17 ms median / 22 ms p95.
- Tests: backend 37, frontend 10, all green.
- **Not yet verified with real hands:** gesture thresholds are tuned on synthetic data. See
  "Testing gestures" in the README.


## M0 Scaffold (2026-10-16)

**Demo:** run `scripts/dev.sh --dev`, open http://127.0.0.1:5173. The page shows the wordmark and
four checks: *Vision service ✓ Connected*, */health ✓ OK*, *Camera – Not yet (M1)*, and
*Pointer*, which turns ✓ with live coordinates as you move the mouse (the white DwellCursor ring
follows it). To see reconnect, run the two sides separately (`uv run anatomotion-vision` in
`backend/`, `npm run dev` in `frontend/`) and stop the backend: the page shows "Reconnecting to
camera service…" and reconnects on its own when the backend comes back.

- Repo layout per SPEC §5.
- Backend: aiohttp server with `/ws` (protocol v1: `status` on connect, `frame` at 30 Hz,
  accepts `settings`/`context`/`calibrate`), `/health`, `/preview` placeholder (503).
  Config in `backend/config/default.yaml`.
- Frontend: Vite + React 18 + TS strict; `app.config.ts` (`APP_NAME`); `tokens.css`;
  Inter bundled offline; `WsVisionAdapter` with reconnect backoff; dev-only `DevMouseAdapter`;
  `DwellCursor` (idle state).
- `scripts/dev.sh` (starts and stops both sides) and `scripts/setup_ubuntu.sh`.
- Tests: backend 9 (pytest), frontend 8 (Vitest), all green.

## Phase IV item 1: accounts, roles, assignments and quizzes (2026-12-17)

**Demo:** `scripts/dev.sh --dev`, open http://127.0.0.1:5173. Sign in as `hani` / `teach123` → the
teacher console opens. *Students* → add, rename, remove a student. *Assignments* → organ Heart →
tick *mitral valve* + *aortic valve* → the quiz preview writes itself → *Assign to class*.
*Class progress* → scores, time taken, who handed in. Sign out, sign in as `nour` / `study123` →
the assignment is the first thing on her start menu, "due tomorrow", and the camera has now opened.
Press any key → "The keyboard is off here."

- **Two stages:** desk (sign in / sign up / console — keyboard, camera closed) and study (pen and
  gestures, camera open). `POST /api/session/{start,stop}` opens and releases the device;
  `Camera` and `LivePipeline` are now restartable.
- **Backend `accounts/`:** users with scrypt-hashed passwords and lockout, per-user profiles,
  assignments with pointing-answerable quizzes and submissions, in-memory bearer tokens, and demo
  seeding (1 teacher + 5 students + a ready assignment).
- **`/api/*`:** auth, user CRUD, profiles, assignments, submissions, class view — role-gated
  server-side, local origins only, CORS and preflight handled.
- **Frontend:** `core/{api,auth,session,profileSync,quiz,teaching}.ts`; sign-in, sign-up and the
  three-tab teacher console; identity chip in the top bar; Home now depends on role and due date.
- **Docs:** `docs/CODE_GUIDE.md` (how to read the codebase) and
  `docs/requirements/01-crud-accounts.md` (what the item does, how it works, the algorithms, how to
  test and demo it).
- Tests: backend 130, frontend 52 unit + 7 Playwright e2e, all green. The e2e suite walks the whole
  teacher → student loop and checks that a student is refused the console with a 403 even when the
  API is called directly.

## Phase IV items 3-8: AR, YOLO, $1 strokes, face ID, expression, gaze (2026-12-17)

**Demo:** `scripts/dev.sh`. Sign in (`nour` / `study123`, or by face once enrolled). Open an organ:
press **◳** for the AR view and hold [`docs/ar-marker.png`](ar-marker.png) up on a phone — the heart
sits on the card at life size and turns with it. Press **✎** for air commands and draw a **◯** to
reset the view or a **?** to list them. Frown at the screen for five seconds and the app offers
help. Take an assigned quiz: the names vanish, and afterwards you see where you looked. Sign in as
`hani` → **Class progress**: scores, the question that confused each student, and their attention map.

- **Item 3 — AR object.** `perception/anchor/`: ArUco marker (`solvePnP` with `IPPE_SQUARE`,
  detector tuned for a phone screen) with an open-palm fallback. The service streams clean video on
  `/camera` and an anchor pose on the frame message; the browser composites with the three.js canvas
  it already had. Life size comes from `realSizeM` in `organs.json`. Both idle until the view is on.
- **Item 4 — YOLO pen.** `perception/pen/yolo.py`: detects **any** pen, not a coloured cap.
  Inference on `cv2.dnn` reading an exported ONNX, so the app needs no PyTorch or CUDA. IoU tracking
  that coasts through missed frames; the tip is the end of the box away from the nearest wrist.
  `tools/capture_pen_dataset.py` and `tools/train_pen.py`. **The trained model is still to come.**
- **Item 5 — $1 strokes.** `interpretation/actions/`: the recognizer implemented from the UIST 2007
  paper, with per-template rotation invariance and uniform scaling for thin strokes. Six strokes,
  four with the pen (object) and two with the wrist (skeleton), bound per screen like every gesture.
- **Items 6-8 — one face pipeline** at ~10 fps: YuNet + SFace identification with a blink check
  (item 6), four expression states from MediaPipe's blendshapes with PERCLOS for tiredness (item 7),
  and gaze from the iris landmarks with a five-dot calibration, regions rather than pixels, and an
  attention heatmap (item 8). Expression and gaze join item 2's rule table.
- **Found by running it live:** a page joining a session in progress never learned the face state,
  because both `awareness` and `face` are change-only messages.
- Tests: backend 320, frontend 105, Playwright 16. Measured live on the target machine with the
  camera: 30.8 fps, 15 ms latency, with hands, pen, face and the AR anchor search all running.
