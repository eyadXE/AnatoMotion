#!/usr/bin/env bash
# Start the vision service and the frontend together. Ctrl+C stops both.
#   scripts/dev.sh          normal run
#   scripts/dev.sh --dev    also enables the dev mouse adapter (VITE_DEV_INPUT=1)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_ARGS=()
if [[ "${1:-}" == "--dev" ]]; then
  export VITE_DEV_INPUT=1
  BACKEND_ARGS+=(--dev)
fi

# Each side runs in its own process group so cleanup also stops grandchildren
# (npm -> vite, uv -> python).
pids=()
cleanup() {
  trap - INT TERM EXIT
  for pid in "${pids[@]}"; do kill -- "-$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup INT TERM EXIT

setsid bash -c 'cd "$1/backend" && shift && exec uv run anatomotion-vision "$@"' _ "$ROOT" "${BACKEND_ARGS[@]}" &
pids+=($!)
setsid bash -c 'cd "$1/frontend" && exec npm run dev --silent' _ "$ROOT" &
pids+=($!)

echo "Vision service: http://127.0.0.1:8765/health"
echo "Frontend:       http://127.0.0.1:5173"
# Exit (and stop the other side) as soon as either process dies.
wait -n
