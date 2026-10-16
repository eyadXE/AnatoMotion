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
