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
