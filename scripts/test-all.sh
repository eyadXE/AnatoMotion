#!/usr/bin/env bash
# Every unit and integration test, in independent groups that run side by side.
#
#   scripts/test-all.sh          backend + frontend (about 15 seconds)
#   scripts/test-all.sh --e2e    ...and then the browser tests (a few minutes)
#
# The browser tests run afterwards, in two halves with a test service and a set
# of accounts each (E2E_SLOT), so neither half can disturb the other.
set -u
cd "$(dirname "$0")/.."
out=$(mktemp -d)
names=()
pids=()

run() { # name, directory, command...
  local name=$1 dir=$2
  shift 2
  (cd "$dir" && "$@") >"$out/$name" 2>&1 &
  names+=("$name")
  pids+=($!)
}

mapfile -t files < <(cd backend && ls tests/test_*.py)
a=() b=() c=()
for f in "${files[@]}"; do
  case $f in
    *test_accounts.py | *test_api_accounts.py | *test_calibration_logging.py) a+=("$f") ;;
    *test_cards.py | *test_context.py | *test_transport.py | *test_anchor.py | *test_heatmap.py) b+=("$f") ;;
    *) c+=("$f") ;; # everything else, including any test file added later
  esac
done
run backend-accounts backend uv run pytest -q "${a[@]}"
run backend-cards-ar-context backend uv run pytest -q "${b[@]}"
run backend-pen-gestures-face-gaze backend uv run pytest -q "${c[@]}"
run frontend-unit frontend npx vitest run
run frontend-types frontend npx tsc --noEmit -p .

failed=0
for i in "${!pids[@]}"; do
  if wait "${pids[$i]}"; then mark=PASS; else mark=FAIL; failed=1; fi
  summary=$(grep -E "passed|failed|error" "$out/${names[$i]}" | tail -1)
  printf '%-4s  %-32s %s\n' "$mark" "${names[$i]}" "$summary"
  [ "$mark" = FAIL ] && tail -40 "$out/${names[$i]}"
done

if [ "${1:-}" = --e2e ] && [ "$failed" = 0 ]; then
  cd frontend
  E2E_SLOT=1 npx playwright test attention ar context >"$out/e2e-1" 2>&1 &
  half=$!
  npx playwright test accounts smoke strokes screenshots >"$out/e2e-0" 2>&1 || failed=1
  wait $half || failed=1
  for half in "$out/e2e-0" "$out/e2e-1"; do grep -v '^\[WebServer\]' "$half"; done
  cd ..
fi
rm -rf "$out"
exit $failed
