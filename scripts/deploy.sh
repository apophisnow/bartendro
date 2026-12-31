#!/usr/bin/env bash
#
# Push the current working tree to the robot and restart it.
#
#     ./scripts/deploy.sh                      # backend + frontend
#     ./scripts/deploy.sh --ui                 # frontend only (the fast loop)
#     ./scripts/deploy.sh --api                # backend only
#     PI=someone@1.2.3.4 ./scripts/deploy.sh   # somewhere other than the default
#
# Assumes provision.sh has already run on the Pi and that you can ssh in
# without a password (ssh-copy-id).

set -euo pipefail

PI="${PI:-bartendro@bartendro.local}"
REMOTE="${REMOTE:-/opt/bartendro}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# The frontend lives in this repo. Kept as a variable so a checkout
# elsewhere can still be built with UI_REPO=...
UI_REPO="${UI_REPO:-$REPO/frontend}"

DO_API=1
DO_UI=1
case "${1:-}" in
    --ui)  DO_API=0 ;;
    --api) DO_UI=0 ;;
    "")    ;;
    *)     echo "unknown option: $1" >&2; exit 1 ;;
esac

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { printf '\033[31merror: %s\033[0m\n' "$*" >&2; exit 1; }

ssh -o BatchMode=yes -o ConnectTimeout=8 "$PI" true 2>/dev/null \
    || die "cannot ssh to $PI without a password -- run: ssh-copy-id $PI"

if [ "$DO_API" = 1 ]; then
    # The robot gets no .git, so stamp the revision into a file the server
    # reads instead of shelling out to git on a tree that has no history.
    ( cd "$REPO" && git describe --always --dirty 2>/dev/null || git rev-parse --short HEAD 2>/dev/null || echo "[unknown]" ) > "$REPO/ui/version.txt"

    say "Syncing the backend to $PI:$REMOTE"
    # .venv is built for the Pi's architecture and must never be overwritten
    # from a laptop. frontend/ is excluded too: the Pi has no Node and never
    # builds it -- only the output goes over, into www/, in the --ui half below.
    #
    # --delete, so a file removed from the repo goes from the robot too. Without
    # it a deleted migration lingers and alembic tries to replay a chain that no
    # longer exists. Everything the robot owns rather than receives is excluded,
    # and uploaded pictures most of all: those exist nowhere else.
    rsync -az --delete \
        --exclude '.git/' \
        --exclude '.venv/' \
        --exclude 'dist-image/' \
        --exclude '.image-cache/' \
        --exclude 'frontend/' \
        --exclude '__pycache__/' \
        --exclude '.mypy_cache/' \
        --exclude 'ui/bartendro.db' \
        --exclude 'ui/dispensers.json' \
        --exclude 'ui/bartendro.db.backup-*' \
        --exclude 'ui/.db-backups/' \
        --exclude 'ui/content/static/images/' \
        --exclude 'ui/content/static/sounds/' \
        --exclude 'ui/instance/' \
        --exclude 'ui/logs/' \
        --exclude 'www/' \
        "$REPO/" "$PI:$REMOTE/"

    # The same choice provision.sh makes, asked of the board every time: the
    # two extras install one module name between them, so syncing the wrong
    # one swaps a Pi 5's rpi-lgpio back to an RPi.GPIO that cannot drive it.
    MODEL="$(ssh "$PI" "tr -d '\\0' < /proc/device-tree/model 2>/dev/null" || true)"
    case "$MODEL" in
        *"Raspberry Pi 5"*) GPIO_EXTRA="hardware-pi5" ;;
        *)                  GPIO_EXTRA="hardware" ;;
    esac

    say "Updating dependencies and schema"
    ssh "$PI" "cd $REMOTE && uv sync --no-dev --extra $GPIO_EXTRA && cd ui && uv run --no-sync alembic upgrade head"

    say "Restarting the service"
    ssh "$PI" "sudo systemctl restart bartendro"
fi

if [ "$DO_UI" = 1 ]; then
    [ -d "$UI_REPO" ] || die "no frontend at $UI_REPO"

    say "Building the frontend in $UI_REPO"
    ( cd "$UI_REPO" && npm run build )

    say "Syncing the frontend to $PI:$REMOTE/www"
    # --delete is right here: www holds nothing but build output, and stale
    # hashed asset bundles would otherwise accumulate forever.
    ssh "$PI" "mkdir -p $REMOTE/www"
    rsync -az --delete "$UI_REPO/dist/" "$PI:$REMOTE/www/"
    # Caddy serves these straight off disk, so there is nothing to reload.
fi

say "Checking the robot is answering"
# Flask takes a few seconds to come up after a restart, so poll rather than
# asking once and crying 502 at a server that is merely still starting.
CODE=""
for _ in 1 2 3 4 5 6 7 8 9 10; do
    CODE="$(ssh "$PI" "curl -fsS -o /dev/null -w '%{http_code}' http://127.0.0.1/ws/status 2>/dev/null" 2>/dev/null || true)"
    [ "$CODE" = "200" ] && break
    sleep 3
done
if [ "$CODE" = "200" ]; then
    echo "  /ws/status -> 200"
else
    echo "  /ws/status -> ${CODE:-no response} after 30s"
    echo "  try: ssh $PI journalctl -u bartendro -n 40"
fi

printf '\n\033[1mDeployed.\033[0m  http://%s/\n\n' "${PI#*@}"
