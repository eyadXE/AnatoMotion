# Changelog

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
