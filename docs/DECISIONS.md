# Implementation decisions

Running log of choices the spec leaves open or that deviate from it (SPEC header). Newest last.

## M0 (2026-10-16)

1. **Repo root is the project folder, not a new `anatomotion/` subfolder.** `SPEC.md` already lives
   here; a subfolder would mean a second copy of the spec. The course files (PDFs, `Lab 2.pptx`)
   stay at the root and are listed in the README as non-app material.
2. **aiohttp instead of `websockets` for L3.** The spec wants `/ws`, `/health` and an MJPEG
   `/preview` stream on one port. `websockets` can only answer plain HTTP with a single response,
   so it can't stream MJPEG. aiohttp serves all three from one asyncio server. The protocol (§6.2)
   is unchanged.
3. **WS and `/health` only accept local origins** (`localhost`, `127.0.0.1`, `::1`, or no Origin
   header). Without this, any website open in the browser could connect to `127.0.0.1:8765` and
   read the camera-derived stream.
4. **L2 → L3 boundary is a `FrameSource` with `snapshot()` / `status()` returning dataclasses.**
   The transport turns them into protocol dicts, so L2 never imports from L3. M0 ships
   `IdleFrameSource` (nothing tracked, camera/models `missing`); M1/M2 replace it.
5. **`status.models.hands` may be `"missing"`.** §6.2 only shows `"ok"`, but the backend must be
   able to report a hand model that failed to load (S0 step list).
6. **`WsVisionAdapter` exposes service state (`connection`, `status`, `tracking`) on a separate
   `onService()` channel**, not as `InputEvent`s. The §6.3 `InputEvent` union stays exactly as
   specified; tracking chips and the reconnect banner read the service channel.
7. **`continuous` input events are emitted only when a delta is non-zero**, to avoid 30 Hz no-op
   events through the input stack.
8. **Inter is bundled locally via `@fontsource-variable/inter`** (the app must run offline, §1.3).
   Its family name is `"Inter Variable"`, so `--font` lists it first, then `"Inter"`.
9. **Dev mouse simulator:** mouse position → pen pointer, left click → `pinch_tap` start+end. The
   OS cursor is hidden (`cursor: none`) so dev sessions show the same DwellCursor as real ones.
10. **`Esc` = emergency quit is deferred.** A browser tab can't quit itself; it lands when the app
    gets a kiosk/desktop shell. Until then, Ctrl+C in the `dev.sh` terminal stops everything.
11. **M0 placeholder screen (`src/ScaffoldCheck.tsx`)** shows WS, `/health`, camera and pointer
    status. It is removed in M3 when S2 Start Menu arrives.
12. **Toolchain:** Node 24 LTS, Vite 8, TypeScript 7, Vitest 5, React 18.3 (pinned by the spec).
    `typecheck` uses `tsc --noEmit` with a single tsconfig (no project references).
13. **Backend dependencies are added per milestone** (MediaPipe/OpenCV in M1, torch/ultralytics in
    M7) so M0 installs in seconds and doesn't pull a CUDA build before the Pascal check exists.
14. **Folders from §5 exist as empty packages/dirs**; their modules are written in the milestone
    that needs them rather than as empty stubs.

## M1 (2026-10-16)

15. **MediaPipe 1.1.1** is what `mediapipe>=0.10.30` resolves to. Its Tasks API
    (`mediapipe.tasks.python.vision.HandLandmarker`, VIDEO mode) is unchanged; `mp.solutions` is
    not used anywhere.
16. **Frames are mirrored once, in L0** (`camera.mirror: true`). Everything downstream works in
    selfie coordinates, which is also what MediaPipe assumes when it labels handedness, so labels
    need no correction.
17. **No `CAP_PROP_BUFFERSIZE=1`.** On this webcam it halves the frame rate (30 → 15 fps). The
    capture thread reads continuously, so the driver queue stays empty and frames are still fresh.
18. **`camera.fixed_framerate: true` sets V4L2 `exposure_auto_priority=0`** (via ioctl; OpenCV
    doesn't expose it). Auto exposure otherwise lowers the frame rate in dim rooms (measured 8–17
    fps). The image gets darker instead, which the lighting check reports. The original value is
    restored when the camera is released, so other apps aren't affected.
19. **Frames are pushed when the pipeline has new state**, not on a fixed 30 Hz timer, so a
    gesture isn't delayed by up to one tick. The 30 Hz timer remains as the idle rate.
20. **Palm facing is computed from the 2D winding** of wrist → index MCP → pinky MCP plus the
    handedness label, not from MediaPipe's z values, which are noisy. *Needs a live check: if
    palm hold never fires with the palm toward the camera, the sign is flipped for this camera.*
21. **G1 and G2 are one state machine** (`gestures/pinch.py`). The spec says one machine per
    gesture, but they share the pinch pose and the rule "never fire both" is only guaranteed if
    one machine decides by duration. Phases: `pinch_tap start` on every pinch; then either
    `pinch_tap end` (tap) or `pinch_tap cancel` + `pinch_hold start … end`.
22. **A fist shape (all four fingers curled) can never be a pinch.** In a fist the thumb tip rests
    next to the folded index tip, so the thumb–index distance alone read fists as pinches (caught
    by the grab fixtures). Curling into a fist also ends a pinch.
23. **Fist vs thumbs-up:** both have four curled fingers; the thumb pointing up (within ~37° of
    vertical) makes it a thumbs-up, otherwise a fist.
24. **Exclusive gestures:** pinch, grab, palm hold and thumbs-up can't start while another of them
    is active. Swipe is instantaneous and independent.
25. **Scroll sign:** `scrollDelta > 0` means scroll forward (content moves up), produced by moving
    the pinched hand **up**, like dragging a page on a phone.
26. **Before the frontend sends a `context` message, all gestures are active.** Once a context
    arrives, only its `activeBindings` are evaluated and emitted.
27. **Gesture fixtures are synthetic for now** (`tests/synth.py`, a 2D hand model; 19 scenarios).
    They pin the state-machine logic. Real recordings from `tools/record_session.py` go in
    `tests/fixtures/recorded/` and run in the same test, to pin the thresholds against real
    MediaPipe output. Fixture headers can filter by `phases` and `gestures`.
28. **`/preview` is served by the backend only to local origins**, like `/ws`, and returns 503
    while the camera is missing.

## M2 (2026-10-16)

29. **Color detection runs on a 640-wide copy, then each blob's centroid is refined on the
    full-resolution frame** inside its own bounding box plus 6 px. Sub-pixel accuracy at 40–100 cm
    for ~1 ms. (A fixed-size refinement window clipped close-up tips and biased the centroid;
    caught by the tests.)
30. **L1 returns every color candidate; L2 picks the pen.** The pick is the candidate that
    continues the current track (≤ 12 % of frame width per frame), else the largest one within
    2.5 hand scales of a hand. A green mug on the desk can't start a pen track. With no hands in
    view, the largest candidate is used.
31. **The hand nearest the pen tip votes "dominant"** in the 10-frame handedness vote (§7.1),
    overriding MediaPipe's label for that frame. The pen hand is the DH by definition, so this
    fixes mislabelled hands.
32. **Pointer timeline in Pen + Hand mode:** pen seen → pen pointer; misses ≤ 100 ms → keep the
    last position (`pen: low`); then no pointer (`pen: lost`) until 3 s, when the DH index
    fingertip takes over (`src: finger`). The pen takes back over after 3 consecutive detections.
    The 3 s count starts at startup. The filter resets on every pen ↔ finger switch so the cursor
    doesn't glide between them.
33. **One-Euro runs in normalized screen space**, after the interaction-box mapping and clamp.
    Presets: low 3.0 Hz / β 20, medium 1.5 / 10, high 0.7 / 5 (β is larger than the paper's
    pixel-space values because units are 0..1).
34. **`penDetector: yolo` and `auto` both use color until M7.** The status reports `pen: color`,
    and choosing `yolo` logs a warning.
35. **The frontend shows a toast whenever the fingertip takes over** (including at startup with no
    pen ever seen) and when the pen comes back. The PEN chip then reads "Fingertip" in amber.
36. **Pen color presets** (OpenCV HSV): green (default, neon highlighter cap), magenta, orange,
    blue, or explicit `hsv_low`/`hsv_high`. The picker in calibration (M6) will write these.

## v1 app: M3–M6 + logging (2026-10-16)

37. **3D models are committed** (≈11 MB, CC BY 4.0) so the app runs after a clone without network
    or Blender. `scripts/assets/fetch_models.sh` rebuilds them; the README there has the exact
    sources and commands.
38. **Arm muscles use placeholder mode** (procedural capsules named `arm_*`): the Z-Anatomy source
    needs Blender, which isn't installed. The overview text says it's a placeholder.
39. **Brain: 283 atlas structures → 14 regions** (lobes, insula, limbic cortex, hippocampus +
    amygdala, olfactory, basal ganglia, diencephalon, brainstem, cerebellum, ventricles, white
    matter). Lungs: 20 segments → 5 lobes + bronchial tree + hila. Liver: 26 meshes → 10 parts
    (Couinaud sections, lobes, ligaments, surface). Every mesh of every model maps to a part.
40. **"Show inside" view tool** (an extra view-tool button, not a gesture). Parts flagged
    `shell: true` (cortex lobes, white matter, heart chambers, kidney capsule and cortex, liver
    surface, lung lobes) go see-through and stop catching the pointer, so inner parts can be
    pointed at. Without it, deep structures (valves, thalamus, pyramids) are unreachable. The
    interaction vocabulary (§4) is unchanged.
41. **Anatomy text is an AI-drafted placeholder**, written from general anatomy knowledge, with
    `sources: []` and `reviewedBy: null`. The info panel says "Draft text: not yet reviewed".
    The JSON files are the source of truth; the medical-student collaborator edits them directly.
42. **Hover highlight is an emissive teal tint, not a geometric outline.** Outlines need a
    post-processing pass (or drei's `Outlines`, whose React-18 line predates three 0.186). The
    floating label still names the part.
43. **No `@react-three/drei`**: GLTF loading uses three's `GLTFLoader` directly; labels are a DOM
    element positioned from the projected part centre.
44. **Hit-testing order:** plain targets (buttons) always win over pick targets (the 3D canvas),
    whatever order React registered them in.
45. **Tracking loss resets dwell** rather than pausing it (safer reading of "dwell timers pause
    while tracking is lost; nothing is selected by accident").
46. **Empty 3D space clears the selection only by pinch-tap**, never by dwell (otherwise resting
    the pen on the background would keep clearing it).
47. **Calibration corners solve the box exactly:** the frontend sends each target's screen
    position with the corner; the backend pairs it with the raw camera position, so targets don't
    have to sit in the screen corners. A degenerate result (hand barely moved) is rejected and the
    default box is kept. Saved to `backend/config/calibration.json` and reloaded at start-up.
    Protocol addition: `calibrate.screen {x, y}`, `calibration.corner`, `calibrate.action: reset`.
48. **New `log` message** (frontend → backend, batched each second) carries §10 events; the backend
    appends them to `logs/session-<id>.jsonl` (file names sanitized).
49. **Exit** can't close a browser tab reliably, so after the confirm the app shows a "you can close
    this window" screen and tries `window.close()`.
50. **In dev mode (`--dev`) the boot screen continues after 2.5 s without a camera**, so the UI can
    be tested with the mouse simulator. Normal runs wait for the camera.
51. **Fluid layout:** top bar, legend, buttons and targets scale with `clamp()` between 1366×768 and
    1920×1080; the legend wraps to two rows below 1600 px wide instead of shrinking text under
    16 px.
52. **Settings and app state persist in `localStorage`** (settings, calibrated, tutorial done,
    last organ). Interaction logs never use it.
53. **Library filter chips** are implemented but hidden while there are ≤ 6 organs (§3.3).

## Phase IV — item 1: accounts, roles and CRUD (2026-12-17)

54. **Two input stages, instead of an on-screen keyboard.** SPEC §1.3 forbids keyboard, mouse and
    touch as the primary input, but accounts need typed names and passwords. The rule: **the
    keyboard belongs to the desk stage** (sign in, sign up, teacher console) **and the camera to the
    study stage** (everything a student does with the anatomy). The camera does not open until a
    study session starts, and is released on sign-out, so the §4 gesture vocabulary stays exactly as
    Phase I was graded. An earlier draft built a dwell-operated on-screen keyboard and PIN pad; it
    was dropped as needless complexity once the stage rule made it unnecessary.
55. **Roles are `student` and `teacher`; there is no admin.** A teacher manages *students* only and
    can never edit or remove another teacher. That one restriction removes the "who deletes the last
    admin?" edge case entirely. `UserStore._may_manage` is the single predicate every rule derives
    from.
56. **A teacher access code (`accounts.teacher_code`) gates the teacher role at sign-up.** Without
    it, any student could grant themselves the class roster, and with no admin role nobody could
    take it back.
57. **Passwords are scrypt-hashed with a per-user 16-byte salt** (`hashlib`, no new dependency),
    verified with `hmac.compare_digest`. scrypt is memory-hard (16 MiB per guess at
    `n=2**14, r=8`), so a copied `users.json` is not a password list. Because that deliberately
    takes 60–100 ms, **every store call runs in `asyncio.to_thread`** — on the event loop it would
    stall the 30 Hz frame broadcast.
58. **An unknown username and a wrong password return the identical error**, so the sign-in form
    cannot be used to enumerate accounts. Five failures lock an account for 60 s, counted on the
    user record so a restart does not reset it.
59. **JSON files, not a database** (the brief allows it). Writes are atomic (`tmp` file + `fsync` +
    `os.replace`) under a per-path lock registry, so a crash mid-write leaves the previous file
    intact rather than a truncated one.
60. **`UserStore.public()` is the only shape allowed to reach a browser**, and a test asserts its
    exact key set — so a field added later cannot leak a hash by accident. Students also receive a
    *trimmed* assignment: never the list of other students, never anyone else's submission.
61. **Profiles are per user and server-side** (`data/profiles/<id>.json`): settings, calibration box,
    progress and notebook. Calibration in particular is inherently personal — the interaction box
    depends on arm reach — so the old single `config/calibration.json` was a bug for shared laptops.
    `localStorage` remains a cache; the profile is authoritative on sign-in.
62. **`Camera` and `LivePipeline` build their threads in `start()`, not `__init__`.** A Python
    `Thread` cannot be restarted, and the camera is now opened and released once per study session.
    `stop()` keeps the MediaPipe hand model alive (landmarkers cannot be reopened); the new
    `close()` disposes of it at process exit.
63. **The service starts with the camera deferred** (`VisionServer(defer_source=True)`) and waits for
    `POST /api/session/start`. Running the backend alone therefore reports `camera: missing` until a
    session begins — intended, not a fault.
64. **Quizzes are generated, not authored.** `buildQuiz` turns each ticked part into a "point at it"
    question plus a description-matching question, shuffled with a *mulberry32* PRNG seeded from the
    organ id and the sorted part ids. Same inputs → identical quiz everywhere, which the Phase IV
    experiments require. Only two question types exist, both answerable by pointing, so no keyboard
    is ever needed in the study stage.
65. **The study stage swallows key presses and shows a toast saying so.** "The keyboard is not an
    input here" should be demonstrable, not merely true. The dev mouse simulator is also
    *disconnected* in the desk stage — it listens for key presses globally, so leaving it connected
    would turn typing a username into gestures.
66. **Home's four items now depend on who signed in:** a student with work due sees that assignment
    first (and "Continue: last organ" drops away), a teacher sees the route back to the console.
    Hick's law still holds at four items for either role.

## Phase IV — item 2: context awareness (2026-12-17)

67. **The backend publishes context *signals*; the frontend owns the *rules*.** What to do about
    "the room is dim" is a question about the interface, so the rule table lives in
    `core/context.ts`. The table the report prints and the code that runs are then the same thing.
68. **The server→client message is called `awareness`, not `context`.** `context` is already the
    client→server message carrying the active screen and its gesture bindings; reusing the name
    would have made the protocol ambiguous.
69. **Every signal is debounced, with direction-dependent hold times.** Going *to* "away" takes
    20 s (putting the pen down to think is not leaving); coming back takes 0.2 s. Lighting also
    gets Schmitt-trigger hysteresis so a reading on a threshold cannot oscillate. An interface
    that reacts to flicker is worse than one that never adapts.
70. **Session length is published in whole minutes.** A continuously changing value would
    otherwise turn the change-detecting broadcast into a 30 Hz stream.
71. **Activity rules are not optional; environment rules are.** Settings → *Adaptive behaviour:
    Off* disables the dim-room hint, the dwell stretch, auto-pause and the break suggestion, but
    not the lecture and quiz layouts — hiding the answers is what a quiz *is*, not a comfort
    feature. It also gives item 10 a second experimental factor for free.
72. **Three invariants, each pinned by a test:** every adaptation announces itself; every optional
    adaptation can be switched off; no adaptation may touch the §4 gesture vocabulary (the test
    checks each rule's effect keys against an allow-list).
73. **Quizzes ship as part of item 2, not item 1.** SPEC §1.2 listed them as a v1 non-goal, but the
    agreed scenario needs one, and "quiz mode hides the names" is the clearest demonstration of
    context changing the interface. Only two question types exist, both answerable by pointing.
74. **Applying a stored profile no longer writes it back.** `withoutSync()` suppresses the
    profile-sync subscriber while `hydrateFromProfile` runs. Found by a flaky end-to-end test: on
    sign-in the half-applied store was being mirrored to the server, overwriting real progress.

## Phase IV — item 5: $1 action recognition (2026-12-17)

75. **$1 is implemented here rather than pulled in as a library.** It is ~120 lines with no
    dependencies, it is the algorithm the rubric names, and writing it means every step can be
    unit-tested (and described in the report) instead of trusted.
76. **Rotation invariance is per template.** $1 normalises rotation, which is exactly wrong for a
    gesture whose direction *is* its meaning: a sweep right and a sweep left are the same shape.
    Templates carry `rotation_invariant`; with it off, only the ±45° search applies. The paper
    raises this case itself.
77. **One-dimensional gestures are scaled uniformly, not to the square.** Stretching a nearly
    straight stroke to fill a square magnifies tremor across its thin axis — measured: a realistic
    wobbly sweep scored 0.71 and was rejected. Below a 0.30 aspect ratio the aspect is preserved.
78. **The closing pause is cut before classification.** `_settle_start()` returns the index where
    stillness began; classifying the pause as part of the shape piled a third of the resampled
    points on one spot and stopped a sweep looking like a line.
79. **Strokes are ordinary bindings.** A screen declares them with `B.stroke(...)`, the legend
    renders them, and `activeStrokes` goes to the backend, which only looks for those. On a screen
    with no stroke bindings nothing is buffered at all — so there is nothing to misfire, and the
    legend still cannot drift from behaviour.
80. **In the viewer, strokes are off until the ✎ tool is pressed.** Pinch and fist already mean
    zoom and rotate there. Everywhere else they are always on, because nothing can be confused
    with them.
81. **New `action` server message and a new `kind: 'action'` input event.** Strokes are not
    gestures: they have a source (`pen` = object, `hand` = skeleton) and a score. Keeping them out
    of `GestureName` leaves the SPEC §4 vocabulary untouched.
82. **Dev keys 1–6 emit the six strokes**, so the wiring is testable in a browser with no camera.
83. **The Playwright suite now runs with `workers: 1`.** Every test talks to the same vision
    service and the same accounts; in parallel they raced over shared state (two tests signing in
    as the teacher, one overwriting the other's profile).

## Phase IV — item 4: YOLO pen detection (2026-12-17)

84. **The detector finds any pen, not a coloured cap.** Better for the user (no tape, no special
    equipment) and it makes the item real object detection. Colour mode stays in Settings, so the
    M2 work is kept and the report can compare the two detectors on the same task.
85. **Inference runs on `cv2.dnn`, not PyTorch or ONNX Runtime.** OpenCV is already a dependency
    and reads an exported ONNX model directly, so the *app* needs no CUDA install at all — the
    step most likely to cost a day. Training still uses Ultralytics on the GPU; only the `.onnx`
    ships. If the OpenCV build has a CUDA backend it is used, else CPU, and the choice is logged.
    Pascal is slow at FP16, so everything stays FP32.
86. **The tip is derived from the box, not detected separately.** A box covers the whole pen; the
    tip is where a ray from the box centre, pointing away from the *nearest* wrist, leaves the box.
    The hands are already computed earlier in the same frame, so this costs nothing, and no
    keypoint labelling is needed. A few pixels coarser than a colour centroid, which One-Euro and
    target magnetism absorb.
87. **Tracking is greedy IoU association plus velocity coasting.** With one or two pens in view the
    Hungarian algorithm buys nothing and costs a dependency. Coasting matters: without it one
    missed detection blinks the pointer out, resetting a dwell the user was halfway through.
88. **`PenDetector.detect()` gained an optional `wrists` argument.** The colour detector ignores it
    (a coloured tip is already the tip); YOLO needs it. Keeping one interface means `auto` can
    swap between them with nothing else changing.
89. **A missing model is not an error.** `auto` falls back to colour with one log line; `yolo`
    warns. The failure message names `tools/train_pen.py`, so a fresh clone explains itself.

## Phase IV — item 3: AR object (2026-12-17)

90. **The browser composites, the backend streams.** Rendering the organ into the frame in Python
    would mean a second 3D renderer and the GLB models loaded twice; `getUserMedia` in the browser
    cannot share the V4L2 device with OpenCV and would cost us hand and pen tracking. So the
    service adds a clean MJPEG endpoint (`/camera`, no debug overlays, unlike `/preview`) and an
    `anchor` field on the frame message, and the existing three.js canvas draws over it.
91. **Both are idle until the AR view is on.** The ArUco sweep and the second JPEG encode are real
    work; `settings.ar` turns them on when the view opens and off when it closes, including on the
    way out of the viewer.
92. **Marker first, palm as fallback.** A marker of known size gives a true 6-DoF pose *in metres*,
    which is what makes life size possible; the palm needs no printout but its depth rests on an
    assumed hand size, so its confidence is fixed lower.
93. **`SOLVEPNP_IPPE_SQUARE`,** the solver made for four coplanar points on a square: faster and
    better conditioned than the general iterative one.
94. **Detector parameters are tuned for a phone screen**, which is how a demo will show the
    marker: a wider adaptive-threshold sweep and sub-pixel corner refinement, because screens are
    glossy and backlit.
95. **The OpenCV → three.js flip is one matrix premultiply**, not hand-flipped quaternion
    components: `p_three = diag(1,-1,-1) · p_cv`. Five unit tests pin it, including that the
    determinant stays positive — a negative one would mirror the organ, putting the left ventricle
    on the right.
96. **The marker frame's 180° flip about X is expected, not a bug.** Its +Y is up while the
    camera's is down. There is a test asserting it so nobody later "fixes" it.
97. **Life size comes from `realSizeM` in `organs.json`** (heart 0.12 m, lungs 0.26 m, …). Models
    are normalised to span 2 units, so the scale is `realSizeM / 2`.
98. **Camera intrinsics are assumed from the field of view, not calibrated.** For an object
    floating on a marker the error is far below what anyone can see, and asking a student to
    calibrate their webcam before a lecture is not a design. `ar.fov_deg` and the frontend's
    `CAMERA_FOV_DEG` must match.
99. **The MJPEG stream lags the WebSocket poses**, so the organ can float slightly ahead of the
    card. Mitigated by keeping the stream small; stated in the docs rather than hidden.
100. **Playwright tests that assert "this is the first thing on the home screen" now reset the
     assignments first.** The home screen shows the soonest-due unfinished work, so a leftover
     assignment from an earlier run outranked the one the test had just created.

## Phase IV — items 6, 7 and 8: one face pipeline (2026-12-17)

101. **Items 6, 7 and 8 share one face thread.** Identification, the blink check, expression and
     gaze all read the same frames. Built separately they would cost three face passes; built once
     they cost one, which is why they are in a single commit.
102. **The face thread runs at ~10 fps, not 30.** Hands already cost ~25 ms a frame; a face model
     at the same rate on the same core would cost the pointer its responsiveness, and expressions
     and attention change far more slowly than a pointer does.
103. **Face identification uses OpenCV's own YuNet + SFace.** Both ship inside the OpenCV already
     installed, so no new Python dependency and nothing goes online. Threshold 0.363, OpenCV's
     published same-person cosine figure for SFace.
104. **Cosine similarity, not Euclidean distance:** it compares direction, so it is unaffected by
     the embedding magnitude, which varies with lighting.
105. **Enrolment averages several frames** into one unit-length template; a single frame can catch
     a blink or an odd angle.
106. **Face sign-in is never the only way in.** A dark room or a camera that will not open must not
     lock anybody out, so the password form stays on the same screen.
107. **The blink liveness check is honest about its limits.** It blocks a photograph; a short video
     would pass. It reuses the eye measurements item 7 already computes, so it is nearly free, and
     the docs say plainly that it is not biometric-grade.
108. **`faceTemplate` has no key in `UserStore.public()`**, and a test asserts the exact key set, so
     a later change cannot leak a credential by accident. Avatars live in `backend/data/avatars/`
     and are deleted with the face or the account.
109. **Expression is read from blendshapes, not a trained classifier.** MediaPipe already reports
     52 muscle measurements; a FER model would need training, a dataset and would be less reliable
     on webcam images. The docs call them *expression states*, not emotions (Barrett et al. 2019).
110. **"Tired" uses PERCLOS**, the fraction of a window with the eyes closed - the standard
     drowsiness measure - rather than blink counting, which varies hugely between people. A yawn
     must also be *held*, or speech would read as yawning.
111. **Expression and gaze are extra signals on item 2's context bus**, not a parallel mechanism.
     They inherit the three invariants, including that no adaptation may change what a gesture
     means.
112. **Gaze needs a per-user calibration, so the wizard gained a fourth step.** Five dots, ~20 s,
     stored in the profile so it is done once per person. Ridge regression, because five points for
     seven unknowns is unstable without it; the bias term is never penalised.
113. **Everything gaze-driven works in regions, never points**, and the heatmap grid is coarse
     (64x36). Webcam gaze is good to about a hand's width; a finer grid would imply accuracy that
     does not exist.
114. **Gaze never selects anything.** Gaze-triggered selection is the textbook Midas-touch failure.
     A test checks no rule can introduce a selecting effect.
115. **The heatmap stores a grid, not a recording.** What is saved at the end of a session is the
     accumulated grid plus per-region and per-part totals - much smaller, and much less intrusive,
     than where someone looked moment by moment.
116. **What reaches the teacher is one confusion flag per question**, not a face recording.

## Phase IV — quiz banks, face at sign-up, test isolation (2026-12-17)

117. **Face enrolment moved into sign-up**, as a second step after the account exists. It was only
     reachable from Settings, which meant nobody set it up. The step shows a **live preview**:
     asking someone to "look at the camera" without showing them what it sees gives them no way to
     tell whether they are framed or lit. `ui/FaceEnrol.tsx` is shared with Settings.
118. **Quizzes come from three sources, not one.** A ready-made bank shipped with the content
     (`public/content/quizzes/<organ>.json`, 49 questions over six organs), questions the teacher
     writes (`backend/data/questions.json`, so they survive to next term), and "point at it"
     questions generated from the structures ticked for study. A teacher can set a quiz without
     writing anything, which is the difference between a feature that gets used and one that does
     not.
119. **Questions are copied into an assignment, never referenced.** Editing or deleting a question
     afterwards must not change a quiz a student has already sat, or their score means nothing.
     There is a test for exactly that.
120. **One validator for a question** (`questions.validate_question`), shared by the bank and by
     assignment creation, so a question cannot enter the system one way that the other would reject.
121. **The end-to-end suite now runs its own vision service on port 8766**, with its own account
     data. It previously had `reuseExistingServer: true` on 8765, so when a dev service was running
     the tests edited **real accounts** - two test accounts leaked into live data and a cleanup
     helper deleted the seeded demo assignment. The app's `VISION_HOST` is overridable through
     `VITE_VISION_HOST` to make the separation possible.

## Phase IV — Phase A: the face is the account (2026-12-17)

122. **There is no keyboard anywhere, so there is no password.** Sign-in and sign-up are three
     pointing steps: *Sign in* or *Sign up*, then *Student* or *Teacher*, then look at the camera.
     The face is the whole credential. That is a real weakening compared with a hashed secret, and
     it is the price of a keyboard-free system - said plainly on screen and in the docs rather than
     left to be inferred.
123. **The system issues the name.** Nobody can type one, so a new account gets "Student 07":
     role plus a number that counts up within that role and never reuses a label, because the class
     list is the only place the name is used.
124. **The role is chosen before the face scan.** On sign-up it sets what you can do; on sign-in it
     narrows the search to that group, so there are fewer faces to be confused between.
125. **A face that already has an account cannot make a second one.** Without the check one person
     would quietly accumulate profiles and lose their own progress.
126. **`/api/session/start` is no longer authenticated.** The welcome screen needs a camera preview
     *before* anyone can sign in, because the face is the sign-in. Local origins only, as
     everywhere else; a foreign page still gets 403, and there is a test for it.
127. **No fallback if recognition fails** (by design): you try again. The screen says what
     usually fixes it - light, no hat or sunglasses, arm's length away.
128. **Face controls are gone from Settings.** Enrolment now happens at sign-up, and a "delete my
     face data" button would have deleted the only way that person can get back in.
129. **Demo seeding is off by default.** Everyone signs up by face, so there is nobody to seed. The
     end-to-end suite turns it back on in `config/e2e.yaml`, because a headless browser has no
     camera and cannot sign itself up.
130. **End-to-end tests inject the session token** instead of driving the sign-in screen. The real
     flow needs a camera; what a browser can check is everything that happens after recognition,
     plus that the welcome screen contains no input fields at all.
131. **The teacher console is still a keyboard screen**, and is the only one left. Phase B rebuilds
     it with gestures, at which point `DESK_ROUTES` goes away entirely.

## Phase IV — Phase B: modules, and the last keyboard screen goes (2026-12-17)

132. **A module is an organ with everything that belongs to it** - the model, the material and the
     question bank that ends it. The teacher's whole job is two gestures: dwell on a student to put
     them in, dwell again to take them out. The old builder asked them to tick structures and
     compose a quiz, which needed a keyboard.
133. **The teacher console is gone.** Three keyboard tabs became three pointing screens: Teaching,
     Modules, Class progress. `DESK_ROUTES` is now empty - there is no keyboard screen left
     anywhere in the app.
134. **Module ids are opaque to the backend.** They are the organ ids the content layer already
     uses; a second list of organs on the server would be a second thing to keep in step.
135. **Taking a module away takes the result with it.** A score for a module nobody is in is a
     number no one can explain.
136. **Giving the same module twice is harmless.** A dwell fires twice easily, so `add` is
     idempotent and keeps the original enrolment time.
137. **A result is clamped to the questions asked**, so a bad client cannot write 99/5.
138. **The quiz comes from the shipped bank**, keyed by organ - nothing to author, which is what
     makes it work without a keyboard. The teacher's own-question form went with the console.
139. **The assignment store, its API and its builder are deleted**, not left dormant. Dead code
     that still answers HTTP is a second way into the system.
140. **Teachers land on their own screen** after the camera check, students on the start menu; the
     boot, calibration and tutorial screens all route by role.

## Phase IV — Phase C (gesture half): the hand pump (2026-12-18)

141. **G7 is a *sequence*, not a pose: open, fist, open.** Every simple hand shape is already
     spoken for - a fist rotates, an open palm opens the menu, a pinch selects or zooms - so a new
     pose would have collided with one. No single frame of a sequence means anything on its own,
     and "open, close, open" is easy to say and easy to do.
142. **Where a fist already means rotate, the pump stands down.** Bound together there is no way to
     tell them apart, and rotation is the older and far more frequent gesture. In practice they are
     never bound together: the pump belongs to the start menu, grab to the viewer. The engine
     enforces it rather than leaving it to a convention.
143. **The pump is only bound when there is something to open.** A legend that advertises a gesture
     which would do nothing is worse than no legend.
144. **A slow movement is cancelled, not accepted.** Someone resting with a closed hand must never
     have it read as the start of a pump, so the whole thing has to finish inside 1.6 s.
145. **`core/routeTiming.ts` times both routes to a module** and writes `route_start` and
     `route_open` with the elapsed milliseconds. The comparison the experiment wants can then be
     read out of the session log rather than timed with a stopwatch.
146. **A route nobody started is reported as `pointer` with 0 ms**, never credited to whichever
     route ran last - that would be a quiet lie in the measurement.
147. **Interaction events are flushed with `navigator.sendBeacon` on page hide.** They were batched
     once a second over the WebSocket, so the final batch died with the tab - and the event most
     likely to be lost was the one saying the route had finished. Found by checking the log after
     an end-to-end run rather than trusting the code. New `POST /api/logs`, local origins only,
     `text/plain` so a closing page is not held up by a CORS preflight.
148. **One hand up and no pen: that hand gestures as well as points.** The gesture hand was defined
     strictly as the non-dominant one, so with `dominant: right` a lone right hand was claimed as
     the pen hand and the gesture engine was handed `None` every frame. The palm-hold menu, the
     swipe back and the new pump all looked broken for the same reason, and no test caught it
     because every fixture raises a `left` hand. The rule is now "the gesture hand is the hand that
     is not holding the pen", which is the same thing with two hands up and the only sensible
     reading with one.
149. **In one-hand mode the skeleton stroke watcher stands down.** Both $1 trajectories would come
     from the same hand, so a single sweep would be recognised twice and the handler would run
     twice - a "Back" sweep would pop two screens. The pointer trajectory wins: it is mapped,
     smoothed, and taken from the fingertip rather than the wrist.
150. **A student has no library.** "Start studying" opened the whole organ list, so anyone could open
     any organ whether or not a teacher had given it to them - and an organ opened that way arrived
     without its quiz, because the quiz belongs to the module and not to the model. Both complaints
     had the same cause: two doors into the viewer. There is one now, and the library is the
     teacher's lecture chooser. `LibraryScreen` sends a student to their modules anyway, so the rule
     holds wherever navigation comes from rather than only where a button was removed.
151. **A module and its quiz are two separate grants.** `quizAssigned` per enrolment, ticked by the
     teacher on the student's card. A teacher hands out the reading first and opens the quiz when
     the class is ready for it, which is how the actual thing works. The backend refuses a result
     for a quiz that was never set, so the checkbox is a rule and not a decoration.
152. **Unticking a quiz that has already been sat keeps the result.** The score is a record of
     something that happened, and deleting it would hide it from the student as well as the teacher.
153. **The gaze estimate is no longer clamped to the screen.** The clamp made "looking at the edge of
     the model" and "looking at the wall" the same reading, which is exactly the signal an
     invigilated quiz needs. It is still capped at one screen-width outside, because a linear fit
     extrapolating to x = 40 is noise, not a measurement.
154. **The attention alert is spoken, not shown.** A student whose eyes have left the screen cannot
     read a banner - that is the premise of the whole feature. `speechSynthesis` needs no asset and
     ships everywhere. The banner goes up as well, for anyone who cannot hear it.
155. **The alert is not behind the "Sound cues" setting.** That setting exists so a select does not
     click in a quiet library. An invigilation alert a student can switch off is not an invigilation
     alert; it is announced in the quiz's own copy instead.
156. **2.5 seconds away before anything counts, 8 seconds before it repeats.** Eyes move constantly.
     At a shorter threshold the alert fires on a glance at the legend bar, and an invigilator that
     cries wolf gets ignored.
157. **A missing face and a wandering gaze are reported separately.** They fail differently: someone
     reading from a phone in their lap disappears from the camera, someone reading a neighbour's
     screen does not.
158. **The attention figures are shown to the student too.** Measuring where somebody looked and
     telling only their teacher about it is the part people object to. The teacher's page also says,
     where a teacher will read it, that a webcam estimate is a reason to ask a question and not
     evidence of anything.
159. **The quiz is handed in deliberately.** It used to post itself the moment the last answer was
     in. Handing in is a decision, and an exam that submits itself behind you gives you no moment to
     see that it is finished.
160. **`happy` and `sad` added to the expression states, and neither changes the interface.** The
     scenario names them, so the app reports them. An interface that rearranged itself because
     somebody smiled would be worse than one that does not watch at all.
161. **The expression confidence is read every frame even though the state is debounced.** A badge
     whose number only moves when the state changes looks frozen, and the student cannot tell it is
     still watching.
162. **The organ cards are designed, not photographed.** Like an ArUco marker: a wide band of one
     saturated colour (the cue that survives blur), a white panel (a hard edge against any wall),
     and the organ picture on that white. The first attempt put the picture straight onto the
     colour, and the red heart on the cardiovascular red band nearly vanished.
163. **The card dataset is synthesised, and the notebook says so at the top.** There is no public
     dataset of photographs of a card invented for this project. The honest consequence is that the
     held-out set is held out from the *generator*, not from reality - so 99.3 % means the model
     learned the generator, and `check_live.py` is the test that can actually fail.
164. **The synthetic backgrounds contain rectangles.** Without them the only straight edges in the
     dataset belong to a card, and the network learns "bright rectangle": perfect on the held-out
     set, and it fires at a laptop lid in the room.
165. **The box loss is applied only to images that contain a card.** Asking the network to predict a
     box for an empty frame teaches it to produce a plausible one - which is precisely what makes a
     detector open a module when nobody held anything up.
166. **Four agreeing frames before a card acts.** The cost of a false positive here is not a wrong
     label; it is walking a student into a lesson nobody asked for, mid-sentence. A third of a
     second buys that.
167. **The card detector only runs where a card could do something**, like the gestures. Elsewhere
     the service is not asked for it at all: a detector running where nothing would happen is CPU
     spent on a false positive waiting to happen.
168. **The object route goes straight into the module, the gesture route to the list.** That is the
     comparison, not an inconsistency: one step against two, both timed into the same log.
169. **Trained on the CPU.** The model is 214 000 parameters and trains in five minutes; the CUDA
     build of PyTorch is ~2.5 GB and this machine had 4.5 GB of disk free. The GPU would have saved
     nothing worth the space.
170. **The classifier is never acted on alone.** Trained only on synthesised photographs, the
     organ-card model called an **empty room "heart" on 81 % of frames** - measured against the
     real webcam, not guessed. Raising the threshold would not have fixed that: it is what a model
     does when the input is unlike anything it was trained on. Two things did.
171. **Real camera frames in the training set.** `training/capture_frames.py` records a few hundred
     frames of the actual room; they are used both as the background class and as backgrounds
     behind a card. With them the false-positive rate on that room went from 81 % to **zero**. The
     folder is gitignored: it is a photograph of whoever was in shot.
172. **A geometric gate: the colour quadrilateral.** A classification only counts when the picture
     contains a convex four-sided shape of the colour that card is supposed to be. A room has no
     such thing in it; a card always does. The gate is cheap because the classifier has already
     said *which* hue to look for, so the search is for that colour rather than for "a rectangle".
173. **The same four corners are the AR pose.** `solvePnP` on the card's corners with its known
     real height gives a true 6-DoF pose, so the verification pays for itself twice. The card is a
     better AR marker than the ArUco pattern for a lecture: it is the object the student is already
     holding, and it carries its own meaning - show the heart card, hold the heart.
174. **After firing, the detector waits to see an empty frame.** Holding a card up used to re-open
     the module every refractory window, which is a loop a student cannot get out of: the card is
     still in shot when the module appears. Put it down, show it again.
175. **The one-hand switch is debounced in both directions.** Pointed at an ordinary room the colour
     pen detector fires on a few per cent of frames. Undebounced, each one flipped the single hand
     from "gesture hand" to "pen hand" for a frame: the HAND chip flickered, every gesture machine
     was handed `None`, and a swipe in progress had its trajectory wiped. That was "the hand is so
     flickery and the swipe never works".
176. **A new pen track must start near a hand, and a hand must be in view at all.** A pen is held in
     a hand. Without the rule, any green thing in the room became the cursor the moment no hand was
     visible - on an ordinary desk, about a quarter of all frames. An established track still
     coasts through a short absence, which covers a dropped hand-tracking frame.
177. **A swipe survives a few blurred frames.** It is the one gesture fast enough to blur the hand,
     and a blurred hand is where the tracker drops a frame. Clearing the whole trajectory on the
     first bad frame threw away exactly the swipes people actually make. The window also grew to
     0.5 s and the travel dropped to 18 % of the frame: the old numbers described a demo swipe, not
     a comfortable one.
178. **The quiz says what it is watching, before it starts and while it runs.** The invigilation was
     invisible, which made it look broken in two ways at once: a student who had skipped the gaze
     calibration had no gaze estimate at all, so only "your face left the camera" could fire, and
     nothing said so. The start gate now says which half is working and offers to fix it in one
     step; a strip above the question says what it currently sees.
179. **The teacher's attention figures show whatever was measured.** Hiding them when the student
     skipped gaze calibration made the whole feature look missing. They are now labelled by what
     was actually measured - "74 % on screen" or "92 % face in view (gaze not calibrated)".
180. **The menu is a thumbs-up, not an open palm.** An open palm is also the resting shape of a hand
     that simply happens to be in frame, so the menu opened on its own. A thumbs-up is a shape
     nobody makes by accident, and it is held for 0.4 s rather than 1 s. G4 is gone; the hold
     machine it used lives on for the thumbs-up.
181. **One gesture, two meanings, and the scope decides.** A thumbs-up opens the menu everywhere and
     *confirms* inside a dialog. That is safe because a dialog is a modal binding scope: it replaces
     every binding beneath it, so only one of the two is ever live, and the legend is generated from
     whichever scope is active. Opening a pause menu from inside a confirmation would be meaningless
     anyway.
182. **Swipe right is gone.** It was the one gesture fast enough to blur the hand - the least
     reliable of the six even after the trajectory was taught to survive dropped frames. Back is the
     button in the top-left corner, which was always there and always worked. Rather than invent a
     replacement nobody asked for, the air gesture simply goes.
183. **A drawn ✗ cancels a dialog.** A dialog has no Back-button chrome, so removing the swipe would
     have left a modal with no gesture escape at all. ✓ confirms and ✗ cancels is the most natural
     pairing available, and it puts two of the six $1 strokes to work.
184. **The right sweep became "previous structure".** It is one of the six templates the $1
     recognizer knows (item 5), so leaving it bound to nothing would have quietly reduced what item
     5 demonstrates. As the mirror of the left sweep it is also what the shape suggests.
185. **The organ card is the only AR anchor.** It used to try an ArUco marker, then the card, then
     the open palm. Three ways to fail is not three ways to succeed: the palm pose is inherently
     rough and wobbled badly, the marker is a second object to carry, and the organ silently
     changing which of the three it followed made a bad pose impossible to diagnose. The marker and
     palm modules are deleted, not left dark.
186. **The AR pose is smoothed, and the smoothing knows the difference between noise and movement.**
     Four corners that shift a pixel or two per frame are a visible wobble on a model held at arm's
     length. A move larger than `jump_m` in one frame resets the filter instead of dragging through
     it, and a missed frame coasts rather than blinking the organ out.
187. **The quaternion hemisphere is fixed before interpolating.** `q` and `-q` are the same
     rotation; smoothing from one towards the other makes the organ tumble through the identity
     between two poses that are nearly equal.
188. **Un-mirroring the corners before `solvePnP` and reflecting the pose afterwards is a round
     trip, and it was measured.** It looks like it ought to matter - the camera image is a
     left-handed view of the world and the solver assumes a right-handed one - but for a planar
     target with consistently ordered corners the two operations cancel. The parameter and the test
     stay to record that, because the next person to see a mirrored organ will reach for the same
     idea.
189. **The AR view has a Flip button.** Which way round the organ should sit depends on the webcam
     and how it is mounted, the maths cannot know that, and the difference is obvious the moment
     you see it. A button beats a guess, and beats me guessing at a screen I cannot see.
190. **The thumbs-up needs a longer thumb than "extended" does.** The menu kept opening during a
     hand pump, because the fist in the middle of a pump is "all four fingers curled" - most of a
     thumbs-up - and nobody tucks their thumb in to make a quick fist. A separate, higher
     `thumb_up_extend` separates them (a fist measures 0.42, an open palm 0.59, a thumbs-up 0.75),
     the hold went from 0.4 s to 0.7 s, and the thumbs-up stands down entirely while a pump is
     under way.
191. **Counting on one hand to answer a quiz was tried and removed.** Holding up 1-4 fingers to
     pick an option tested cleanly - each count matched exactly one option, and an open palm, a
     fist and a thumbs-up answered nothing - but it was a second way to do something the pen
     already does well, and a second thing for a student to learn in the one place where they
     should be thinking about the anatomy. A quiz is answered with the pen: point and hold still,
     or pinch-tap. The gesture is gone rather than left dark.
192. **Being focused is worth saying too.** The expression badge had something to say when a
     student looked confused or tired and nothing at all when they were doing well, which is a
     strange way to watch somebody. Forty-five seconds of engagement sends a few balloons up, and
     then it stays quiet for three minutes - a reward that arrives constantly is wallpaper.
193. **The reward is decoration and nothing else.** Nothing is scored, nothing reaches the teacher,
     and the balloons never take the pointer.
194. **The `face` message has a heartbeat.** It was sent only on change, and somebody who has left
     the camera never changes: one message, then silence. The quiz times an absence from these
     messages, so it never spoke. An unchanged face is now repeated every 0.2 s.
195. **A saved gaze calibration is sent when somebody signs in, and on every reconnect.** It was
     sent once at start-up, before anyone had signed in, so it was never there to send. Signing out
     clears it: one person's eyes must not be read with another's mapping.
196. **Pen and hands stand down while the gaze dots are up.** Hiding the cursor was not enough: an
     invisible one could still dwell on *Skip*. The stand-down expires two seconds after the last
     sample, so a browser that goes away cannot leave tracking off.
197. **The second look-away closes the quiz, not the second reminder.** One long look-away used to
     be enough, because its reminder repeats. Attention has to be back for a second in between.
198. **After a selection, holding still counts again only once the pen has moved 48 px.** Each quiz
     question brings new buttons, which reset the leave-before-reselecting rule, so a resting pen
     answered question after question. The rule is in the interaction manager, for every screen.
199. **The quiz keeps its own heatmap.** One map for the whole session made the teacher's picture of
     the exam mostly a picture of the studying before it.
200. **Expressions are measured from the person's own resting face, each with its own threshold.**
     Only "happy" and "focused" ever appeared: a grin reaches 1.0 and a frown a few tenths, and one
     stray frame restarted a five-second hold. The new numbers are tested with typical values and
     still have to be tried on real faces.
201. **Finishing calibration is remembered with the account.** Only the machine knew, and signing in
     overwrote that with the profile, so the wizard came back every time.
202. **AR opens with the organ standing still.** Following a hand-held card was never steady,
     whatever the smoothing, because the hand is not. It now uses the ordinary view's camera and
     gestures over the live picture, and following the card is a button. Pin is gone with the need
     for it. The cost is said plainly: standing still, the organ is not attached to the room.
203. **Focus is answered after 10 seconds, with colour.** Fading the menus after a minute fired
     correctly in a real session and nobody saw it. A break under two seconds no longer restarts
     the count.
204. **A face in view counts as being there.** The app paused itself four times in ten minutes on a
     student who had put the pen down to read.
205. **The gaze region has to hold for a second.** At the edge of the reading panel it flickered, and
     the banner announced it over forty times in one session.
206. **Focus is answered with one message: after 30 seconds, for 30 seconds, once per stretch.**
     This replaces the colour and floating shapes of 203, which were too much beside the text.
207. **In the still AR view the organ stands left of centre and a little smaller.** The person is in
     the middle of the camera picture and wants to see both. The camera's view is shifted, not the
     organ, so it turns about its own middle and pointing at a structure still works.
208. **A stroke's start is searched for, and short tracking gaps are ridden through.** Taking the
     last few seconds whole included the move to the starting point, and one lost frame discarded
     the stroke; no stroke was ever recognised in use. Every point is now tried as the start.
209. **The pen leaves ink where strokes are listened for, and near misses are explained.** Drawing
     in the air with nothing to see gave no way to learn what the recognizer wanted.
210. **Back and forward are open-hand sweeps again, on every screen but the quiz.** They are $1 strokes now, not the removed swipe gesture: open hand only, quick, level, and
     recognised however the sweep ends. The opposite sweep undoes an accidental one.
211. **The card gate closes the ring on a small copy of the mask.** The elliptical closing grew with
     the card and dominated the cost of the gate. A rectangular kernel was four times faster but
     fitted the card slightly worse, so it was rejected. Closing at 240 px only decides which pixels
     belong together; the corners still come from the full-resolution mask. On simulated 720 px
     frames the 95th percentile fell from 20.7 to 5.4 ms and the mean IoU rose from 0.813 to 0.840.
