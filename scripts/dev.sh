#!/usr/bin/env bash
#
# Run both halves on your laptop: Flask with no hardware, and Vite in front
# of it.
#
#     ./scripts/dev.sh              # simulated pumps, nothing to wire up
#     ./scripts/dev.sh --hardware   # talk to a real router board on this machine
#
# Open http://localhost:5173. Ctrl-C stops both.

set -euo pipefail
# Job control, so each half gets its own process group and Ctrl-C can take down
# Vite's esbuild child and Flask's reloader with it rather than orphaning them.
set -m

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PORT:-8080}"

# Reloading only without hardware: the reloader runs a second process, which
# would open the serial port twice and grab the tag reader twice.
MODE="--software-only --reload"
case "${1:-}" in
    --hardware) MODE="" ;;
    "")         ;;
    *)          echo "unknown option: $1" >&2; exit 1 ;;
esac

command -v uv  >/dev/null || { echo "uv is not installed"  >&2; exit 1; }
command -v npm >/dev/null || { echo "npm is not installed" >&2; exit 1; }

[ -d "$REPO/frontend/node_modules" ] || ( cd "$REPO/frontend" && npm install )

API_PID=""
UI_PID=""
cleanup() {
    trap - INT TERM EXIT
    [ -n "$API_PID" ] && kill -- "-$API_PID" 2>/dev/null || true
    [ -n "$UI_PID" ]  && kill -- "-$UI_PID"  2>/dev/null || true
}
trap cleanup INT TERM EXIT

( cd "$REPO/ui" && exec uv run python bartendro_server.py --host 127.0.0.1 --port "$PORT" $MODE ) &
API_PID=$!

# Vite proxies to whatever BARTENDRO says; keep the two agreeing on the port.
( cd "$REPO/frontend" && BARTENDRO="http://127.0.0.1:$PORT" exec npm run dev ) &
UI_PID=$!

# Said out loud, and said last, because both halves log on startup and the one
# thing you need is otherwise buried. Flask on $PORT answers the API and
# nothing else -- the whole UI is Vite's.
sleep 2
echo
echo "==> Bartendro is on http://localhost:5173"
echo "    (the API alone is on http://localhost:$PORT -- there is no UI there)"
echo

# Stop as soon as either half dies, rather than leaving a dev server cheerfully
# proxying to a backend that fell over ten minutes ago. `wait -n` would say this
# in one line, but macOS ships bash 3.2, which does not have it.
while kill -0 "$API_PID" 2>/dev/null && kill -0 "$UI_PID" 2>/dev/null; do
    sleep 1
done

echo
echo "==> one half exited; stopping the other"
