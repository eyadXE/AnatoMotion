# AnatoMotion — Implementation Spec (v1 / Phase I MVP)

> **For Claude Code.** This file is the single source of truth. Read it fully before writing code.
> Build milestone by milestone (§12). Don't start a milestone until the previous one meets its
> acceptance criteria. If something here is ambiguous, follow the **principle** behind it (§9) and
> log the decision in `docs/DECISIONS.md`. Don't silently change the interaction vocabulary (§4).
> It is part of a graded HCI design.

> *"AnatoMotion" is a working name. Rename it in one place, `app.config.ts → APP_NAME`.*

> **Visual reference:** Figma file *AnatoMotion — Phase I UI*, https://www.figma.com/design/jnsa9WCPBuooYWRlRKIb43
> - Page **Screens** has S1–S7, Pause and Exit confirm at 1920×1080, plus an annotated principles sheet.
> - Page **Design System** has the tokens as variables, text styles and components (GestureButton, TrackingChip, LegendItem, DwellCursor, SegmentOption, OrganCard, organ illustrations).
> - Page **Flow & Notes** has the application flow.
>
> Match its layout, tokens and component states. Where Figma and this spec disagree on **behavior**, this spec wins.

---

## 0. TL;DR

A desktop study tool for **medical students** to explore 3D organs and muscles **without keyboard, mouse or touch**.

- **Dominant hand** holds a **pen**. The camera detects and tracks it, and the pen tip is the pointer.
- **Non-dominant hand** makes **gestures** (MediaPipe) to select, zoom, rotate, go back and open the menu.
- A **Python vision service** turns camera frames into semantic input events. It streams them over **WebSocket** to a **React + Three.js** front-end.
- Everything is **layered and plugin-based**, so later phases can add features without touching the input stack: AI chatbot, quizzes, dissection and so on.

v1 scope: **Start menu → Calibration → Organ Library → Organ Viewer (zoom, rotate, point at parts) → Info Panel**, plus **Settings**, **Tutorial**, **Pause overlay** and **About/Credits**.

---

## 1. Goals, non-goals, constraints

### 1.1 Goals (v1)
1. Pick an organ from a library and inspect it in 3D: rotate, zoom, reset.
2. Point the pen at a sub-structure (e.g. *left ventricle*) to highlight and name it, then select it to read structured info.
3. Make every primary action reachable with **pen + hand gestures only**.
4. Give continuous, unambiguous **feedback** about tracking state and gesture recognition.
5. Use an architecture that adds features as **modules** (§6.4), with the chatbot as the first planned one.
6. Log interactions so Phase III/IV can **compare two interaction techniques** (§10). The course project requires this.

### 1.2 Non-goals (v1)
- No chatbot, quizzes, dissection, multi-user, VR/AR, Arabic UI, or cloud deployment. **Leave the extension points (§6.4) in place.**
- No mobile build.

### 1.3 Hard constraints
| Constraint | Value |
|---|---|
| Primary input | Hand gestures + object (pen) detection & tracking. **No keyboard/mouse/touch as primary input.** |
| Dev-only fallbacks | A mouse simulator adapter and `Esc` = emergency quit. Enable them only with `--dev`/`VITE_DEV_INPUT=1`. They must never appear in the UI or the tutorial. |
| Target machine | Laptop, **GTX 1050 Ti (4 GB, Pascal sm_61)**, 16 GB RAM, **Ubuntu 22.04/24.04**, built-in or USB 720p webcam |
| Display | Design at **1920×1080**. Layout must also work at **1366×768** (fluid layout, no fixed px canvases). |
| Viewing distance | ~50–80 cm from a 15.6" laptop screen |
| Runs offline | Yes. All models and assets are local. |

---

## 2. Users & context (drives requirements)

The full PACT analysis, scenario and survey go in the Phase I PDF. This section keeps only what changes implementation.

- **People:** 1st–3rd-year medical students, roughly 18–25. They know a lot about anatomy but vary in tech skill, and most have never used gesture UIs. → Gestures must be **few, learnable and always shown on screen** (recognition over recall). A **tutorial** is required.
- **Activities:** self-study sessions of 15–60 min, often in bursts like "look up the heart's valves before the lab". → Getting from **launch to organ** has to be fast. The **resume last organ** shortcut exists for this.
- **Context:** bedroom, library or study room. Lighting varies (warm lamps, backlight from windows) and the desk may be cluttered. Libraries are quiet, so **no voice in v1** and **sound cues are optional**. → Calibration checks lighting. The tracking-lost UI must never block the user. Use a dark UI to cut glare in evening study.
- **Technology:** a mid-range laptop and webcam (§1.3). → There is a performance budget (§7.4). The pen detector needs a **color-only fallback mode**.

---

## 3. Screens & application flow

### 3.1 Flow

```mermaid
flowchart LR
  Boot[S0 Boot / Camera check] --> Cal[S1 Calibration]
  Cal --> Home[S2 Start Menu]
  Home -->|Start studying| Lib[S3 Organ Library]
  Home -->|Continue: last organ| View
  Home --> Tut[S6 Tutorial]
  Home --> Set[S7 Settings]
  Home --> About[S8 About & Credits]
  Home -->|Exit + confirm| Quit((Quit))
  Lib -->|select organ| View[S4 Organ Viewer]
  View -->|select part| Info[S5 Info Panel - inside S4]
  View -->|Back| Lib
  Tut --> Home
  Set --> Home
  View -. open palm hold .-> Pause[Pause overlay]
  Lib -. open palm hold .-> Pause
  Pause --> Home
  Pause --> Set
```

The first run goes `S0 → S1 → S6 (tutorial, skippable) → S2`. Later runs go `S0 → S2`, and calibration is reused if tracking passes the check in S0.

### 3.2 Global layout (every screen except S0)

```
┌───────────────────────────────────────────────────────────────────────────┐
│ [◀ Back]   Breadcrumb: Library › Cardiovascular › Heart    [● PEN][● HAND]│ ← top bar (128px)
│                                                            [cam preview] │
│                                                                           │
│                         SCREEN CONTENT                                    │
│                                                                           │
├───────────────────────────────────────────────────────────────────────────┤
│  Gesture legend (only gestures valid HERE):  ✋ hold = Menu  🤏 tap = Select │ ← legend bar (96px)
└───────────────────────────────────────────────────────────────────────────┘
```

- **Back** (220×128) sits **flush in the top-left corner**, with only its bottom-right corner rounded. The pointer is clamped to screen edges, so the corner acts as an "infinite edge" target (Fitts's law, Lec 4). On the Start Menu and Calibration screens the AnatoMotion wordmark takes its place.
- **Tracking chips** (PEN, HAND) are always visible, top-right. Each is green when tracked, amber when low confidence, and grey when lost, with a text label so color isn't the only signal.
- **Camera preview** (176×99) sits right of the chips and shows the hand skeleton and pen box overlays. It can be toggled in Settings and is on by default.
- **Dwell progress is shown only on the cursor ring** (DwellCursor), never duplicated inside buttons or cards. Targets show hover through their border and glow.
- **Gesture legend** is **generated from the active screen's gesture bindings** (§6.3), so it can't drift from real behavior.
- **Breadcrumb** shows the current location (Navigation rule).

### 3.3 Screen specs

**S0 Boot / Camera check.** Shows a full-screen loader while the backend starts, the camera opens and models load, with a step list: ✓ Camera ✓ Hand model ✓ Pen detector. If the camera is missing, show a clear error with a fix: "No camera found. Plug in a webcam and the app will retry automatically." It retries every 2 s. **Keyboard isn't needed here.**

**S1 Calibration** is a three-step wizard with progress dots. It uses progressive disclosure (Hick's law).
1. *Show your pen.* Hold the pen in view. A live preview outlines the pen when detected and the step auto-advances after 1 s of stable detection.
2. *Raise your other hand.* Detects the NDH (non-dominant hand) and confirms handedness: "We think you hold the pen in your **right** hand." Hold **thumbs-up** to confirm, or dwell on "Switch hands".
3. *Reach the corners.* Two targets appear, top-left then bottom-right. Point the pen at each and dwell 1 s. This defines the **interaction box** (§7.3).
- A **lighting check** runs throughout. If the mean luminance or pen-color contrast is too low, show "It's a bit dark: turn on a light facing you", but don't block.
- A **"Skip, use defaults"** button is always available.

**S2 Start Menu.** App mark, title and tagline ("Learn anatomy with your hands: point with the pen, gesture with the other hand."). It has 4 large vertical buttons, each **600×104 px** with 20 px gaps:
1. **Start studying** (primary, accent color)
2. **Continue: ‹last organ›** (only shown if history exists)
3. **Tutorial**
4. **Settings**

**About & credits** (300×96) and **Exit** (220×96, destructive style) are secondary, in the bottom-left and bottom-right corners. Exit opens a confirm dialog (§3.4).

**S3 Organ Library** is a grid of **6 organ cards** (3×2), each 400×340 px with 32 px gaps. Each card shows a thumbnail, the name, and a body-system tag with a color dot and a text label. The thumbnail uses the flat illustrations from Figma `organ/*` for now. Later it becomes a pre-rendered turntable PNG of the GLB, or a live mini-canvas if fast enough. v1 content:

| Organ | System |
|---|---|
| Heart | Cardiovascular |
| Brain | Nervous |
| Lungs | Respiratory |
| Liver | Digestive |
| Kidney | Urinary |
| Arm muscles (biceps, triceps, brachialis, deltoid) | Musculoskeletal |

- **Filter chips** for each body system sit above the grid. Selecting one filters the grid, and an "All" chip is the default. Chips appear only when there are more than 6 organs, behind a feature flag. In v1, show them only if `organs.length > 6`.
- Hovering a card enlarges it slightly (1.04×) and adds an accent border and glow, while the cursor ring fills. Selecting it opens S4.
- The library is data-driven from `content/organs.json` (§8), with no hard-coded organs.

**S4 Organ Viewer** is the core screen.
```
┌ top bar ───────────────────────────────────────────────────────────────┐
│ ◀ Back   Library › Cardiovascular › Heart                  ●PEN ●HAND │
├──────────────────────────────────────────────┬─────────────────────────┤
│                                              │  INFO PANEL (S5)        │
│                3D CANVAS                     │  (collapsible, 560px)   │
│        organ centred, soft rim light         │                         │
│     hovered part: outline + floating label   │                         │
│                                              │                         │
│  ┌ view tools (right edge of canvas) ┐       │                         │
│  │  [+]  zoom-in                     │       │                         │
│  │  [–]  zoom-out                    │       │                         │
│  │  [⟲]  reset view                  │       │                         │
│  │  [⇆]  auto-rotate toggle          │       │                         │
│  │  zoom: 1.6× ▮▮▮▯▯                 │       │                         │
│  └───────────────────────────────────┘       │                         │
├──────────────────────────────────────────────┴─────────────────────────┤
│ legend: ✊ grab+move = Rotate · 🤏 hold+push/pull = Zoom · 🤏 tap = Select · ✋ hold = Menu │
└────────────────────────────────────────────────────────────────────────┘
```
- **Pointing at a part:** raycast from the pen pointer. The part under it gets an **outline (accent) and a floating label** with its name. Hover is debounced with 120 ms hysteresis so labels don't flicker.
- **Selecting a part** (dwell or pinch-tap) does three things: the part stays highlighted, other parts **fade to 35 % opacity**, and the Info Panel fills in.
- **Selecting empty space** clears the part selection.
- **View tools** are dwell-able buttons, duplicated so users without a free second hand can still act (Flexibility; accessibility).
- **Zoom** is clamped to **0.6× – 4.0×**. At a limit, the zoom bar flashes and the "+" or "–" button becomes disabled (Error prevention plus Feedback).
- **Rotation:** free orbit with damping. Vertical rotation is clamped to ±80° so the user can't flip the model upside-down.
- **Reset view** animates back to the default camera over 400 ms.

**S5 Info Panel** is 560 px wide, inside S4 on the right. A "» Hide" button collapses it to a 64 px rail.
- Header: "SELECTED STRUCTURE" overline, part name (H1), Latin/TA (*Terminologia Anatomica*) name in italic, and a system tag.
- **Tabs** (big, adjacent, 118×72 px, no nested menus — Steering law): **Overview · Structure · Function · Clinical**.
- The body ends with **Related structures** as buttons, e.g. *Mitral valve*. Selecting one selects that part in 3D.
- **View tool buttons** in S4 are 112×112 px.
- The body is scrollable. Scroll with **pen dwell on ▲/▼ scroll zones** at the panel's top and bottom (64 px tall), or by **NDH pinch-hold + vertical move** while the pointer is over the panel. That's the same gesture as zoom, routed by what the pointer is over. Document this in the legend.
- With no part selected, it shows the organ overview and the hint "Point at a structure with your pen to learn about it".
- **Extension slot:** the tabs come from a registry, so the future **"Ask AI"** tab is just another registered tab (§6.4).

**S6 Tutorial** has 6 short interactive lessons, one per input. Each shows an animated illustration of the gesture, a live camera preview, and a success check. The user must perform the gesture to advance, or dwell "Skip".
1. Point with the pen (move the cursor onto 3 targets)
2. Dwell select
3. Pinch-tap select
4. Grab and rotate a cube
5. Pinch, push and pull to zoom a cube
6. Open palm hold to open the menu, then swipe to go back

It ends with "You're ready!" and a dwell "Start studying" button. Progress shows as "Lesson 3 / 6".

**S7 Settings** uses **only constrained controls**: segmented buttons and toggles, never free-text fields (Error prevention). It has two columns of large rows:
- Dominant hand: **Left / Right**
- Interaction mode: **Pen + Hand** (default) / **Hand only**. See §10; this is the comparison condition.
- Dwell time: **Fast 0.6 s / Normal 0.8 s / Slow 1.2 s**
- Pointer smoothing: **Low / Medium / High**
- Pen detector: **Auto / Color only / AI (YOLO)**
- Camera preview: **On / Off**
- Sound cues: **On / Off**
- Text size: **Normal / Large**
- High-contrast mode: **On / Off**
- **Recalibrate** (button → S1)
- **Reset to defaults** (button → confirm dialog)

Changes apply instantly and show a brief "Saved" toast.

**S8 About & Credits** covers the app purpose, team names and IDs, and 3D model attributions. The license requires attribution (§8.2).

### 3.4 Overlays

- **Pause overlay** is triggered by an **open palm held 1.0 s** on any screen except S0 and S1. It dims the background and offers **Resume · Library · Main menu · Settings**. It closes on Resume or on a swipe back.
- **Confirm dialog** is used for Exit and Reset to defaults. It shows two big buttons, **[Cancel]** (left, neutral, focused by default) and **[Exit]** (right, red). Confirm with dwell, or with **thumbs-up** on the hovered button. The destructive button needs a dwell of 1.5× the normal time.
- **Tracking-lost banner** is a non-blocking strip at the top: "Pen not visible: move it back into the camera view". It appears after 500 ms lost. Dwell timers pause while tracking is lost, and nothing is selected by accident.
- **Toasts** (bottom-center, 2 s) confirm actions such as "Selected: Left ventricle" or "Settings saved".

---

## 4. Interaction vocabulary (authoritative)

> DH = dominant hand (holds the pen). NDH = non-dominant hand (gestures).
> The design follows **Guiard's kinematic chain** (Lec 4). The NDH sets the frame and does coarse actions like menu, zoom and rotate. The DH does fine, frequent pointing with the pen.

| ID | Input | Hand | Recognition rule | Action | Active on |
|---|---|---|---|---|---|
| **P1** | **Pen pointer** | DH (object) | Pen tip position → screen via interaction box + One-Euro filter | Moves the cursor; hover feedback | all (except S0) |
| **P2** | **Dwell select** | DH | Cursor on the same target for `dwellMs` (default 800 ms) with < 18 px drift | Select hovered target | all targets |
| **G1** | **Pinch-tap** | NDH | Thumb–index distance < `pinchOn` for 60–350 ms, then > `pinchOff`, with < 3 % hand movement | **Instant select** of hovered target (expert shortcut) | all targets |
| **G2** | **Pinch-hold + push/pull** | NDH | Pinch held > 350 ms; Δ hand scale (palm size) maps to zoom | Zoom in (toward camera) / out (away) | S4 canvas; also scroll in S5 via vertical Δ |
| **G3** | **Grab (fist) + move** | NDH | All 4 fingertips curled (tip-to-MCP distance below threshold) for > 150 ms; Δ wrist position | Rotate model (yaw ← x, pitch ← y) | S4 canvas |
| **G4** | **Open palm hold** | NDH | 5 fingers extended, palm facing camera, still for 1.0 s (radial progress shown) | Open Pause overlay | S2–S7 |
| **G5** | **Swipe right** | NDH | Open palm, x-velocity > `swipeV`, travel > 25 % of frame width within 400 ms | **Back** | S3–S8, overlays |
| **G6** | **Thumbs-up** | NDH | Thumb extended up, other fingers curled, for 400 ms | **Confirm** hovered option in dialogs and calibration | S1, dialogs |
| **F1** | Finger pointer | DH | Index fingertip (landmark 8) used as pointer | Replaces P1 in **Hand only** mode, or when no pen is seen for 3 s (auto-fallback, toast explains) | all |

**Disambiguation rules**
- G1 and G2 share the pinch gesture. Duration splits them: ≤ 350 ms with no motion is a tap, longer is a hold. Never fire both.
- G3 needs a steady fist for 150 ms so a passing fist doesn't trigger it. Rotation stops as soon as the hand opens.
- After any select (P2 or G1), apply a **400 ms cooldown** and require the cursor to **leave the target** before it can dwell-select the same target again. This prevents the "Midas touch" double-select.
- A gesture outside the current screen's bindings is **ignored**. Its preview chip may show "not available here", but no action fires.
- Each gesture shows **live progress** while forming: dwell ring, palm-hold ring, and a pinch indicator in the camera preview. Show it on **gesture start**, not only on completion.

**Pointer niceties** (Fitts's law)
- **Target magnetism:** within 24 px of a target edge, the cursor eases toward the target center at 30 % strength. This raises the effective width W.
- **Edge clamping:** the cursor is clamped to the viewport, so corner and edge buttons are "infinite" targets.
- The **cursor** (Figma `DwellCursor`) is a 40 px ring with an 8 px center dot. The dwell progress fills the ring clockwise. States: idle (white), over target (teal), dwelling (teal ring filling), disabled (grey with a strike).

---

## 5. Repository layout

```
anatomotion/
├─ SPEC.md                      ← this file
├─ docs/DECISIONS.md            ← running log of implementation decisions
├─ backend/                     ← Python vision service
│  ├─ pyproject.toml
│  ├─ config/default.yaml
│  ├─ anatomotion_vision/
│  │  ├─ main.py                ← entry: starts threads + WS server
│  │  ├─ capture/camera.py      ← L0: capture thread, ring buffer of latest frame
│  │  ├─ perception/            ← L1: raw observations
│  │  │  ├─ hands.py            ← MediaPipe Tasks HandLandmarker wrapper
│  │  │  ├─ pen/
│  │  │  │  ├─ base.py          ← PenDetector protocol
│  │  │  │  ├─ color_tip.py     ← HSV tip detector
│  │  │  │  ├─ yolo_pen.py      ← Ultralytics YOLO detector
│  │  │  │  └─ hybrid.py        ← YOLO ROI + color tip + tracker (default)
│  │  │  └─ filters.py          ← One-Euro filter, Kalman (optional)
│  │  ├─ interpretation/        ← L2: semantic input
│  │  │  ├─ gestures/           ← one state machine per gesture (G1..G6)
│  │  │  ├─ pointer.py          ← interaction box mapping, clamping, mode (pen/finger)
│  │  │  ├─ handedness.py       ← DH/NDH assignment
│  │  │  └─ calibration.py
│  │  ├─ transport/ws_server.py ← L3: WebSocket + /preview MJPEG + /health
│  │  ├─ services/              ← future: assistant/, analytics/ (empty stubs in v1)
│  │  └─ logging/session_log.py
│  ├─ tools/
│  │  ├─ record_session.py      ← save raw landmarks + pen obs to .jsonl for replay
│  │  ├─ replay_session.py      ← feed a recording through L2 (used in tests)
│  │  ├─ capture_pen_dataset.py ← grab webcam frames for labelling
│  │  └─ train_pen.py           ← YOLO fine-tune script (§7.2)
│  ├─ models/                   ← hand_landmarker.task, pen_yolo.pt (git-lfs or downloaded)
│  └─ tests/
├─ frontend/                    ← React + Three.js app
│  ├─ package.json
│  ├─ src/
│  │  ├─ app.config.ts
│  │  ├─ input/                 ← L4: InputAdapter(s), InteractionManager
│  │  │  ├─ adapters/WsVisionAdapter.ts
│  │  │  ├─ adapters/DevMouseAdapter.ts   ← DEV ONLY
│  │  │  ├─ InteractionManager.ts         ← hit-testing, dwell, cooldown, magnetism
│  │  │  ├─ useGestureTarget.ts
│  │  │  └─ bindings.ts
│  │  ├─ core/                  ← L5: store, router, feature registry, settings, logger
│  │  ├─ features/              ← L6: one folder per feature module
│  │  │  ├─ home/  calibration/  library/  viewer/  info/  tutorial/  settings/  about/  pause/
│  │  ├─ ui/                    ← design-system components (§9.1)
│  │  └─ styles/tokens.css
│  └─ public/
│     └─ content/               ← L7: organs.json, parts/*.json, models/*.glb, thumbs/*.png
└─ scripts/
   ├─ dev.sh                    ← starts backend + frontend
   └─ setup_ubuntu.sh           ← system deps, venv, CUDA check
```

---

## 6. Architecture

### 6.1 Layers

| Layer | Where | Responsibility | Knows about |
|---|---|---|---|
| **L0 Capture** | backend | Webcam → latest frame (thread) | nothing |
| **L1 Perception** | backend | Frame → raw observations (hand landmarks, pen tip/bbox, confidences) | L0 |
| **L2 Interpretation** | backend | Observations → **semantic input events** (pointer, gestures with phases) | L1 |
| **L3 Transport** | backend↔frontend | Versioned JSON over WebSocket (§6.2) | L2 events only |
| **L4 Input** | frontend | Adapter → `InteractionManager` (hit-test, dwell, cooldown) → target callbacks | L3 messages |
| **L5 Core** | frontend | Store, router, feature registry, settings, session logger | L4 API |
| **L6 Features** | frontend | Screens and panels as modules | L5 API, `ui/` |
| **L7 Content** | static files | Organ manifests, part info, GLB models | — |

**Rules:**
- Each layer depends only on the layer below it.
- **Features never read raw landmarks.** They only get semantic events through bindings or `useGestureTarget`.
- Swapping the renderer (e.g. Unity later) should only need a new L4–L6. Swapping the camera or ML model should only touch L0–L1.

### 6.2 Protocol (v1)

The WebSocket is `ws://127.0.0.1:8765/ws`, carrying JSON with `"v": 1` on every message.

**Backend → frontend**
```jsonc
// ~30 Hz state frame
{ "v":1, "type":"frame", "ts": 1739.512,
  "pointer": { "x":0.42, "y":0.31, "src":"pen", "conf":0.93 } | null,   // normalized 0..1, already mirrored + boxed
  "ndh":     { "present":true, "pose":"open|fist|pinch|thumbs_up|other", "conf":0.88 },
  "tracking":{ "pen":"ok|low|lost", "hand":"ok|low|lost", "fps":29.7, "latencyMs":46 },
  "zoomDelta": 0.0, "rotateDelta": { "dx":0.0, "dy":0.0 }, "scrollDelta": 0.0 }   // continuous gesture outputs

// discrete gesture event (phases let the UI show progress BEFORE completion)
{ "v":1, "type":"gesture", "ts":1739.52, "name":"pinch_tap|pinch_hold|grab|palm_hold|swipe_right|thumbs_up",
  "phase":"start|progress|end|cancel", "progress":0.0..1.0 }

{ "v":1, "type":"calibration", "step":"pen|hand|corners", "status":"waiting|ok|fail", "detail":"..." }
{ "v":1, "type":"status", "camera":"ok|missing", "models":{ "hands":"ok", "pen":"yolo|color|missing" }, "lighting":"ok|dark" }
```
**Frontend → backend**
```jsonc
{ "v":1, "type":"settings", "dominantHand":"right", "mode":"pen_hand|hand_only", "smoothing":"medium", "penDetector":"auto" }
{ "v":1, "type":"calibrate", "action":"start|corner", "corner":"tl|br" }
{ "v":1, "type":"context", "screen":"viewer", "activeBindings":["grab","pinch_hold","pinch_tap","palm_hold","swipe_right"] }
```
The backend only emits gestures listed in `activeBindings`, which saves CPU and prevents false positives.

The camera preview is served by HTTP MJPEG at `/preview` (320×180, 10 fps, with overlays drawn backend-side). `/health` returns JSON status.

### 6.3 Frontend input model

```ts
type InputEvent =
  | { kind: 'pointer'; x: number; y: number; src: 'pen'|'finger'; conf: number }
  | { kind: 'pointerLost' }
  | { kind: 'gesture'; name: GestureName; phase: 'start'|'progress'|'end'|'cancel'; progress?: number }
  | { kind: 'continuous'; zoomDelta: number; rotate: {dx:number; dy:number}; scroll: number };

interface InputAdapter { connect(): void; disconnect(): void; on(cb: (e: InputEvent) => void): () => void; }

// Screens declare bindings; the legend bar renders from these (single source of truth)
interface GestureBinding { gesture: GestureName; label: string; icon: string; handler: () => void; when?: () => boolean }

// Any clickable thing registers as a target
useGestureTarget(ref, { id, onSelect, disabled?, dwellMs?, destructive?, magnetism? })
```
`InteractionManager` owns hit-testing (DOM rects plus 3D raycast targets), hover state, dwell timers, cooldown, magnetism and select dispatch. It also emits a log event for every select, recording `method: 'dwell'|'pinch_tap'|'thumbs_up'`.

### 6.4 Feature module contract (extension point)

```ts
interface FeatureModule {
  id: string;                         // 'viewer', 'library', later 'assistant'
  routes?: RouteDef[];                // screens it owns
  panels?: PanelDef[];                // e.g. info-panel tabs: { slot:'viewer.info.tabs', id:'ask', label:'Ask AI', component }
  bindings?: Record<string, GestureBinding[]>; // per route
  settings?: SettingDef[];            // appear automatically in Settings under a section
  init?(ctx: AppContext): void | Promise<void>;
}
```
- `core/registry.ts` collects modules from `features/*/index.ts`. Adding a feature means adding a folder and one import line.
- **Slots** in v1: `viewer.info.tabs`, `viewer.toolbar`, `home.menu`, `pause.menu`, `settings.sections`.
- **Planned chatbot (not v1):** the `assistant` module registers an "Ask AI" tab in `viewer.info.tabs`. The tab gets `ctx.selection` (the current organ and part) as context. The backend gains `services/assistant/` (RAG over `content/`), exposed through a new `type:"assistant"` message. **No changes to L0–L4.**
- Keep `AppContext` minimal: `{ store, navigate, log, content, settings }`.

---

## 7. Vision service details

### 7.1 Hands
- Use **MediaPipe Tasks `HandLandmarker`** (`mediapipe>=0.10.30`). **Don't use the legacy `mp.solutions` API, which has been removed.** Download `hand_landmarker.task` to `backend/models/`.
- Settings: `num_hands=2`, `running_mode=VIDEO`, input frame downscaled to **640×360**, running on CPU.
- **DH/NDH assignment:** the hand nearest the pen bbox is the DH. Otherwise use MediaPipe handedness, corrected for the mirrored image, against the user's setting. Smooth the assignment over 10 frames so it doesn't swap.
- **Pose features:** normalized landmark distances (scale-invariant using the wrist→middle-MCP length), finger extension booleans, and palm-facing (from z-ordering). Gestures are **rule-based state machines** in `interpretation/gestures/`, each with tunable thresholds in `config/default.yaml`.
- *Optional, nice for the report:* recognize the swipe (G5) with a **$1 unistroke recognizer** (DollarPy, taught in week 5) on the wrist trajectory instead of a velocity rule. Put it behind a config flag.

### 7.2 Pen detection & tracking — decision for the GTX 1050 Ti

**Decision: hybrid detector = YOLO (object detection) + colored-tip refinement + tracking.** This is the default.

The pen should have a **bright, saturated colored cap or tape on the tip**, such as a neon-green or magenta highlighter cap. That gives the pointer pixel accuracy. YOLO provides the "object detection" the rubric asks for and stops other same-colored things in the room from hijacking the pointer.

Pipeline per frame:
1. **YOLO (detect)** runs on the GPU: Ultralytics **YOLO11n** (fallback YOLOv8n), with **1 custom class `pen`**, `imgsz=416`, **FP32**. Pascal has very slow FP16, so **don't use `half=True`**.
   - When the pen is tracked, run YOLO **every 3rd frame**. When lost, run it every frame.
2. **Track** between detections: expand the last bbox by 25 %, then search for the tip color only inside that ROI. If no tip is found in the ROI for 5 frames, mark the pen lost and fall back to full-frame YOLO.
3. **Tip localization:** HSV threshold inside the ROI, then morphological open, then the largest contour's centroid. If no color blob is found, use the bbox endpoint farthest from the DH wrist.
4. **Filter:** One-Euro filter on the tip (`min_cutoff`, `beta` from the smoothing setting).
5. Emit the tip position in camera coordinates to L2.

**Fallback modes** (Settings → Pen detector):
- `color`: full-frame HSV with the color picked in calibration. Use it before the YOLO model is trained, or when the GPU or CUDA is unavailable.
- `yolo`: YOLO bbox-tip only. Shakier.
- `auto` (default): hybrid if `models/pen_yolo.pt` exists and CUDA works. Otherwise use color, and the S0 status says so.

**Training the pen model** (`tools/train_pen.py`, documented in `backend/README.md`):
- Dataset: **300–600 frames** from `capture_pen_dataset.py`, covering 2–3 pens, different hands, lighting (lamp and daylight), distances of 40–100 cm, and clutter. Label with CVAT or Roboflow and export in YOLO format. Split 80/10/10.
- Train: `yolo detect train model=yolo11n.pt data=pen.yaml imgsz=640 epochs=80 batch=8 workers=4 device=0`. This fits in 4 GB VRAM. If you hit OOM, drop to `batch=4`.
- Target: **mAP50 ≥ 0.85** on the validation set. Inference at 416 should run in **≤ 15 ms** on the 1050 Ti.

**CUDA / PyTorch on Pascal (important):**
- Recent PyTorch CUDA 12.8+ builds **dropped Pascal (sm_61)**. Install a **cu126 wheel**. PyTorch 2.14 is the last release with CUDA 12.x wheels:
  `pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu126`
- `scripts/setup_ubuntu.sh` must run a check: `torch.cuda.is_available()` and `torch.cuda.get_device_capability() == (6, 1)`. If the check fails, print a clear message and set `penDetector=color`.
- NVIDIA driver ≥ 535 recommended. Install Ultralytics **after** torch so it doesn't pull an incompatible build.

### 7.3 Pointer mapping
- Mirror x so moving right moves the cursor right.
- The **interaction box** is a sub-rectangle of the camera frame, by default the central **60 % × 60 %**, with the calibration corners overriding it. It's mapped linearly to the viewport, then clamped. A smaller box means less arm travel and less fatigue.
- Output a normalized `(x, y)`. The frontend multiplies by the viewport size.

### 7.4 Performance budget (target machine)
| Stage | Budget |
|---|---|
| Capture 1280×720 @ 30 fps | — |
| HandLandmarker (CPU, 640×360) | ≤ 25 ms |
| YOLO11n @416 (GPU, every 3rd frame) | ≤ 15 ms |
| Tip + filters + gestures | ≤ 5 ms |
| **Camera-to-event latency** | **≤ 80 ms p95** |
| Frontend render | 60 fps with a ≤ 150 k-triangle organ |
| Backend RAM | ≤ 2 GB; frontend tab ≤ 1 GB |

Run hands (CPU) and YOLO (GPU) in **separate threads** against the latest frame. Always process the newest frame and drop stale ones; never queue them. Report `fps` and `latencyMs` in every `frame` message, and show them in a dev overlay (`?debug=1`).

---

## 8. Content layer

### 8.1 Schemas
`public/content/organs.json`
```jsonc
[{ "id":"heart", "name":"Heart", "system":"cardiovascular", "model":"models/heart.glb",
   "thumb":"thumbs/heart.png", "defaultCamera":{ "distance":2.2, "yaw":20, "pitch":10 },
   "overview":"parts/heart/_overview.json" }]
```
`public/content/parts/heart/left_ventricle.json`
```jsonc
{ "id":"left_ventricle", "meshNames":["VH_M_heart_left_ventricle"],   // GLB node names (from the HRA heart file) that belong to this part
  "name":"Left ventricle", "latin":"Ventriculus sinister", "system":"cardiovascular",
  "overview":"2–3 sentence plain summary.",
  "structure":["Thickest myocardial wall (≈8–12 mm)", "..."],
  "function":["Pumps oxygenated blood into the aorta", "..."],
  "clinical":["Left ventricular hypertrophy in chronic hypertension", "..."],
  "related":["mitral_valve","aortic_valve"],
  "sources":["Gray's Anatomy for Students, 4th ed."], "reviewedBy": null }
```
- The 3D picking key is `meshNames`. A mesh with no part entry is non-interactive. It shows no hover, because a missing hover is better than a misleading one.
- The **v1 content minimum** is the organ overview plus **4–6 parts per organ**. Text is written or checked by the team's medical-student collaborator, who fills in `reviewedBy`.

### 8.2 3D assets (verified 2026-10-16)

**Primary: Human Reference Atlas (HRA / HuBMAP) 3D reference organs.**
- Repo: `github.com/hubmapconsortium/ccf-3d-reference-object-library`. License: **CC BY 4.0** (attribution only, no share-alike).
- These are ready-made **GLB** files. Each anatomical sub-part is its **own named mesh**, so `meshNames` map straight onto them.
- Geometry is realistic. Files are **untextured**, with one material per organ, so the app assigns per-part colors and materials.

| Organ | File (latest checked) | Parts | Triangles | Size |
|---|---|---|---|---|
| Heart | `VH_Male/v1.2/VH_M_Heart.glb` | 14 (4 chambers, 4 valves, septum, papillary muscles) | 164 k | 4.1 MB |
| Lungs | `VH_Male/v1.4/3d-vh-m-lung.glb` | 58 (bronchopulmonary segments, bronchi, hila) | 225 k | 10.9 MB |
| Brain | `VH_Male/v1.2/Allen_M_Brain.glb` | 283 (Allen atlas structures) | 656 k | 12 MB |
| Liver | `VH_Male/v1.2/VH_M_Liver.glb` | 26 (Couinaud segments, lobes, ligaments) | 60 k | 1.1 MB |
| Kidney | `VH_Male/v1.2/VH_M_Kidney_L.glb` | 22 (capsule, cortex, pyramids, papillae) | 84 k | 1.5 MB |

Notes on the HRA files:
- The heart file has **no great vessels**. Aorta and pulmonary trunk are in the separate `*_Blood_Vasculature_Heart.glb`. Merge them in Blender, or load both.
- **Lungs and brain exceed the 150 k budget.** Decimate them with `gltf-transform simplify`. For the brain, also **group** the 283 structures into ~10–15 teachable regions (lobes, cerebellum, brainstem, thalamus, ventricles…) in the part manifest. Map several `meshNames` to one part; don't expose 283 targets (Hick's law).
- The atlas has **no arm muscles**.

**Arm muscles: Z-Anatomy** (CC BY-SA 4.0, derived from BodyParts3D, CC BY-SA 2.1 JP).
- Repo: `github.com/Z-Anatomy/Models-of-human-anatomy`.
- It ships as a **Blender template** (`Z-Anatomy.zip`), not as GLB. Open it in Blender, select deltoid, biceps brachii, brachialis, triceps brachii (plus humerus for context), and export **GLB with object names kept**.
- Share-alike applies: the exported arm GLB must stay CC BY-SA 4.0.
- *Fallback:* BodyParts3D raw OBJ files (one file per FMA-ID part) from the DBCLS archive.

**Pipeline for all assets:**
- Optimize with `gltf-transform` (meshopt + simplify). Budget per organ: **≤ 150 k triangles, ≤ 8 MB**.
- Keep a `scripts/assets/` README with the exact source file, version and commands used.
- **Attribution is mandatory for both sources.** Put it on the About screen and in `public/content/CREDITS.md`, which lists the model, author/project, license and changes made.
- **Placeholder mode:** if a GLB is missing, render labelled procedural primitives, with sub-meshes named to match `meshNames`. This lets UI and interaction work go ahead without final assets.

---

## 9. Design system & HCI rationale

### 9.1 Tokens (`styles/tokens.css`) and components

```css
:root {
  /* dark, low-glare base — 3D organs read better on dark; evening study */
  --bg:#0B1220; --surface:#121B2E; --surface-2:#1A2540; --border:#2A3757;
  --text:#E8EEF9; --text-muted:#9AA8C4; --text-disabled:#5B6785;
  --accent:#2DD4BF; --accent-strong:#14B8A6; --accent-ink:#04201C;   /* teal = primary/selection */
  --cursor:#FFFFFF; --cursor-active:#2DD4BF;
  --success:#22C55E; --warning:#F59E0B; --danger:#F43F5E;
  /* body-system tag colors (always paired with a text label) */
  --sys-cardio:#F87171; --sys-nervous:#A78BFA; --sys-resp:#60A5FA;
  --sys-digest:#FBBF24; --sys-urinary:#34D399; --sys-musculo:#FB923C;
  --radius-sm:10px; --radius-md:16px; --radius-lg:24px;
  --space-1:8px; --space-2:16px; --space-3:24px; --space-4:32px; --space-6:48px;
  --font: "Inter", system-ui, sans-serif;
  --fs-display:48px; --fs-h1:36px; --fs-h2:28px; --fs-body-lg:22px; --fs-body:20px; --fs-caption:16px;
  --target-min:120px;   /* minimum interactive dimension (pointing with a pen in the air) */
  --dwell-ms:800;
}
```
- **Minimum text size is 16 px**, and body text is 20 px for reading at 50–80 cm. High-contrast mode raises the muted text to `--text` and borders to 2 px.
- Every color-coded state also carries an **icon or text**, so meaning doesn't rely on color alone.
- **Components** (`ui/`): `GestureButton` (states: idle, hover, dwell-progress, selected, disabled), `Card`, `SegmentedControl`, `Toggle`, `Tabs`, `TrackingChip`, `CameraPreview`, `GestureLegend`, `DwellCursor`, `Toast`, `ConfirmDialog`, `Breadcrumb`, `ProgressDots`, `ZoomMeter`.
- **The same button style means the same behavior everywhere.** Primary buttons are teal-filled, secondary buttons are outlined, and destructive buttons are red-outlined and need a longer dwell.

### 9.2 Lab 2 usability rules → where applied → why
| Rule (Lab 2) | Where in the design | Why |
|---|---|---|
| **Navigation** | Pinned Back (top-left) on every screen; breadcrumb; swipe-right = Back everywhere; Pause overlay reachable from anywhere | The user always knows where they are and how to return; nobody gets lost in a camera-driven UI |
| **Familiarity** | Pen = pointing stick (what lecturers use on anatomy charts); pinch ≈ phone pinch-zoom; grab-to-rotate like turning a real model; standard icons (◀, ⚙, ⟲, +/–) | Transfers existing mental models, so new gestures feel predictable |
| **Consistency** | One select method everywhere (dwell or pinch-tap); identical button styles; the legend is generated from bindings; tag colors fixed per body system | Same action → same result, so users learn it once |
| **Error prevention** | Dwell + cooldown (no Midas touch); destructive actions need confirm + longer dwell; zoom and pitch clamped; Settings use segmented controls only; context-limited gestures; dwell pauses when tracking is lost | Accidental air gestures are the main error source, so the design blocks them before they happen |
| **Feedback** | Dwell ring; gesture progress rings; tracking chips; camera preview with skeleton; hover outline + label; toasts; optional sound cues | Air input has no physical click, so the system has to show what it "saw" right away (Lec 2: multiple sensory channels) |
| **Visual clarity** | Dark low-glare theme; one primary action per screen; ≥ 20 px body text; selected part highlighted with the rest faded; ≤ 6 cards per view | Cuts extrinsic cognitive load (Sweller, Lec 2) and leaves attention for learning anatomy (germane load) |
| **Flexibility & efficiency** | Dwell (beginner) vs pinch-tap (expert); on-screen zoom/rotate buttons vs NDH gestures; "Continue: last organ"; Hand-only mode; adjustable dwell time | Beginners get simple, slower controls; experienced users go faster; one-handed users are still supported |

### 9.3 Supporting theory (cite in the report)
- **Norman's principles (Lec 5):** *discoverability* (the legend shows all actions); *signifiers* (hover outline and the cursor-over-target state); *affordance* (raised cards and buttons); *mapping* (push toward the camera = bigger, grab-move = rotate the same way); *constraints* (clamps, segmented controls, context-limited gestures); *feedback*; *conceptual model* ("the pen is your pointer, your other hand is your tool hand").
- **Fitts's law (Lec 4):** large targets (≥ 120 px), Back in the corner with edge clamping, target magnetism, and the interaction box shortening arm travel.
- **Hick's law:** at most 4 main menu items, 6 library cards, a 3-step calibration wizard and 4 info tabs.
- **Steering law:** no cascading or hover menus; tabs are adjacent big targets; scroll uses zones, not thin scrollbars.
- **Guiard's bimanual model:** the NDH sets the frame (rotate, zoom, menu) and the DH does fine pointing with the pen.
- **Cognitive load (Lec 2):** the vocabulary is capped at **2 pen inputs + 6 NDH gestures**, always visible, so users don't have to recall them.

---

## 10. Interaction logging (for Phase III/IV evaluation)

The course project compares **two interaction techniques**. v1 ships both:
- **Technique A — Hand only:** a finger pointer plus NDH gestures.
- **Technique B — Pen + Hand:** the object pointer plus NDH gestures. This is the default.

Logging works like this:
- `core/logger.ts` streams events to the backend, which appends them to `backend/logs/session-<ISO>.jsonl`. Each event has `ts`, `sessionId`, `participantId` (optional, set in a hidden study panel on About, opened by holding a palm on the logo for 3 s), `mode`, `screen` and `event`.
- Events: `screen_enter`, `target_hover`, `select{targetId, method, dwellMs}`, `gesture{name, phase}`, `cancel`, `tracking_lost{pen|hand, durationMs}`, `zoom`, `rotate`, `part_select{organ, part}`, `error{kind}`.
- `tools/export_logs.py` produces a CSV of per-task times, select counts by method, error and cancel counts, and tracking-loss time. These feed the Phase III usability and engagement analysis alongside the surveys.

---

## 11. Quality bar

- **Tests:**
  - Backend: unit tests for every gesture state machine using **recorded landmark fixtures** (`tools/record_session.py`), and replay tests through L2.
  - Frontend: Vitest for `InteractionManager` (dwell, cooldown, magnetism, disabled) and a Playwright smoke test using `DevMouseAdapter` that walks Home → Library → Viewer → select part → Back.
- **No raw landmarks in features** (enforced by lint rule or code review).
- **Accessibility:** WCAG AA contrast for text. Never rely on color alone. Large text mode.
- **Resilience:** the frontend reconnects to the WS with backoff and shows "Reconnecting to camera service…". The backend survives camera unplug and replug.
- **Config over constants:** all thresholds live in `config/default.yaml` or the settings store.
- **Docs:** `README.md` (setup on Ubuntu, run, train pen), `docs/DECISIONS.md`, `docs/GESTURES.md` (auto-generated from the bindings table, if possible).

---

## 12. Milestones & acceptance criteria

| # | Milestone | Acceptance criteria |
|---|---|---|
| **M0** | Scaffold | Repo layout per §5; `scripts/dev.sh` starts both sides; WS connects; `/health` OK; DevMouseAdapter (dev flag) moves a cursor; tokens.css and Inter loaded |
| **M1** | Hands → events | HandLandmarker runs at ≥ 25 fps on the target laptop; G1–G6 state machines fire correctly on recorded fixtures (tests green); `frame` and `gesture` messages match §6.2; MJPEG preview with skeleton |
| **M2** | Pen (color mode) | Color-tip pointer works at 40–100 cm; One-Euro smoothing; interaction-box mapping; tracking chips reflect state; F1 finger fallback after 3 s without a pen |
| **M3** | UI shell | Router, feature registry, global top bar and legend; S2 Start Menu, S7 Settings, Pause overlay and Confirm dialog, all operable with dwell + pinch-tap; cooldown and magnetism working; legend generated from bindings |
| **M4** | Library + Viewer | S3 grid from `organs.json`; S4 loads GLB (or placeholder); grab-rotate, pinch push/pull zoom, view tool buttons; clamps; part hover outline + label via raycast; 60 fps |
| **M5** | Info panel | S5 tabs from registry slot `viewer.info.tabs`; part select fills the panel; fade others; scroll zones and pinch-scroll; content for ≥ 4 parts in at least 2 organs |
| **M6** | Calibration + Tutorial + About | S0 status, S1 3-step wizard with lighting check and skip, S6 six lessons with success checks, S8 credits |
| **M7** | YOLO pen | `capture_pen_dataset.py` and `train_pen.py` work; hybrid detector reaches the §7.4 budget on the 1050 Ti; `auto` mode picks correctly; setup script checks CUDA capability |
| **M8** | Logging + polish | §10 logging and CSV export; sound cues; high-contrast and large text; reconnect handling; all tests green; README complete |

**Definition of done (every milestone):** criteria met, tests pass, no console errors, `docs/DECISIONS.md` updated, and a short demo note added to `docs/CHANGELOG.md`.

---

## 13. Tech stack (pin versions in lockfiles)

- **Backend:** Python 3.11 · `opencv-python` · `mediapipe>=0.10.30` (Tasks API) · `ultralytics` · `torch==2.14.0`/`torchvision==0.29.0` **cu126** · `websockets` (asyncio) · `numpy` · `pyyaml` · `pytest`
- **Frontend:** Vite · React 18 · TypeScript (strict) · `three` · `@react-three/fiber` · `@react-three/drei` (GLTF loader, `Outlines`, `Html` labels) · `zustand` · CSS variables + CSS Modules · `vitest` · `@playwright/test`
- **Assets:** Blender (export) · `@gltf-transform/cli`

---

## 14. Open questions (resolve before or while building)
1. Final app name, and the team member names and IDs for the About screen.
2. Pen and tip color, once the team picks one physical pen (default: neon-green cap).
3. Which 4–6 parts per organ get written first, chosen by the medical-student collaborator.
4. Does the course require Unity in later phases? If so, L4–L6 get a Unity port that reuses the same WS protocol (§6.2). No backend change is needed.
