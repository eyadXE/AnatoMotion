# Changelog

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
