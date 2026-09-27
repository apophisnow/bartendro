#!/usr/bin/env bash
#
# Take a freshly-booted Raspberry Pi OS install to a working Bartendro in one
# command, from your laptop.
#
#     ./scripts/bootstrap.sh                     # bartendro@bartendro.local
#     ./scripts/bootstrap.sh pi@10.42.10.40      # somewhere else
#     SOFTWARE_ONLY=1 ./scripts/bootstrap.sh     # bench, no router board wired
#
# Prerequisites on the Pi: it boots, it is on the network, and SSH is enabled.
# Everything after that is handled here. Safe to re-run.

set -euo pipefail

PI="${1:-${PI:-bartendro@bartendro.local}}"
REMOTE="${REMOTE:-/opt/bartendro}"
SOFTWARE_ONLY="${SOFTWARE_ONLY:-0}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UI_REPO="${UI_REPO:-$REPO/frontend}"

HOST="${PI#*@}"

say()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33m    %s\033[0m\n' "$*"; }
die()  { printf '\033[31merror: %s\033[0m\n' "$*" >&2; exit 1; }

# --- 1. reachability and key auth ------------------------------------------

say "Checking $PI"

# A hostname we have never seen has no host key, and BatchMode cannot stop to
# ask about one -- so record it up front rather than failing cryptically later.
if ! ssh-keygen -F "$HOST" >/dev/null 2>&1; then
    ssh-keyscan -T 8 "$HOST" 2>/dev/null >> ~/.ssh/known_hosts \
        && echo "    recorded host key for $HOST"
fi

if ! ssh -o BatchMode=yes -o ConnectTimeout=10 "$PI" true 2>/dev/null; then
    cat >&2 <<EOF

Cannot log in to $PI without a password. Two things to check:

  1. Is your key on the Pi?        ssh-copy-id $PI
  2. Is your key unlocked here?    ssh-add --apple-use-keychain ~/.ssh/id_rsa

The second one bites when the key has a passphrase: the Pi accepts the key,
but this script cannot type the passphrase, so authentication fails anyway.

EOF
    exit 1
fi
echo "    logged in as $(ssh "$PI" 'whoami')@$(ssh "$PI" 'hostname')"

# --- 2. sudo -----------------------------------------------------------------

say "Checking sudo"
# Clear any cached sudo timestamp first. Without this the probe can succeed
# purely because someone ran sudo in the last few minutes, and the script then
# picks the passwordless path and fails halfway through when that lapses.
ssh "$PI" 'sudo -k' 2>/dev/null || true
if ssh "$PI" 'sudo -n true' 2>/dev/null; then
    echo "    passwordless sudo available"
    SUDO="sudo -n"
else
    # Ask once, here, rather than letting each step prompt separately. -S reads
    # it on stdin so it never lands in the process list or shell history.
    read -r -s -p "  sudo password for $PI: " SUDO_PASS; echo
    [ -n "$SUDO_PASS" ] || die "a sudo password is required"
    ssh "$PI" "printf '%s\n' '$SUDO_PASS' | sudo -S -p '' true" 2>/dev/null \
        || die "that sudo password was not accepted"
    SUDO="sudo -S -p ''"
fi

run_root() {
    if [ "$SUDO" = "sudo -n" ]; then
        ssh "$PI" "sudo -n $*"
    else
        ssh "$PI" "printf '%s\n' '$SUDO_PASS' | sudo -S -p '' $*"
    fi
}

# --- 3. stage the code -------------------------------------------------------

say "Creating $REMOTE"
run_root "mkdir -p $REMOTE"
run_root "chown \$(id -un):\$(id -gn) $REMOTE"

say "Copying the source"
# --info=stats1 is deliberately absent: macOS ships openrsync, which rejects it.
#
# The machine's own data is excluded exactly as deploy.sh excludes it. This
# script is safe to re-run, and without these a re-run copied the laptop's
# database, session key and pump map over the robot's -- and a first run
# landed the laptop's bartendro.db before provision.sh looked for one, so a
# fresh robot came up with the developer's users and passwords in it.
rsync -az \
    --exclude '.git/' --exclude '.venv/' --exclude '__pycache__/' \
    --exclude 'frontend/' \
    --exclude '.mypy_cache/' --exclude '.DS_Store' --exclude 'ui/logs/' \
    --exclude 'ui/.db-backups/' --exclude 'www/' \
    --exclude 'ui/bartendro.db' --exclude 'ui/bartendro.db.backup-*' \
    --exclude 'ui/dispensers.json' --exclude 'ui/instance/' \
    --exclude 'ui/content/static/images/' --exclude 'ui/content/static/sounds/' \
    "$REPO/" "$PI:$REMOTE/"

# A power cut mid-copy leaves ext4 with the filenames but none of the contents,
# which surfaces much later as an inscrutable "Exec format error". Force the
# data out to disk and confirm the script we are about to run is really there.
ssh "$PI" "sync"
ssh "$PI" "test -s $REMOTE/scripts/provision.sh" \
    || die "provision.sh arrived empty -- rerun; if it persists, check the card"

# --- 4. provision ------------------------------------------------------------

say "Provisioning (installs packages, enables I2C and the UART; several minutes)"
# As a transient unit, so a dropped connection cannot kill it half-installed.
run_root "systemctl reset-failed bartendro-provision 2>/dev/null; true"
run_root "systemd-run --unit=bartendro-provision --collect --working-directory=$REMOTE $REMOTE/scripts/provision.sh" >/dev/null 2>&1

printf '    '
while ssh "$PI" 'systemctl is-active bartendro-provision' 2>/dev/null | grep -q active; do
    printf '.'
    sleep 10
done
echo

RESULT="$(ssh "$PI" 'systemctl show bartendro-provision -p ExecMainStatus --value' 2>/dev/null || echo "?")"
if [ "$RESULT" != "0" ]; then
    warn "provisioning exited with status $RESULT -- last lines:"
    ssh "$PI" 'journalctl -u bartendro-provision --no-pager -o cat | tail -20'
    die "provisioning failed"
fi
echo "    provisioned"

# --- 5. hardware mode --------------------------------------------------------
#
# Nothing to do, which is the fix. This wrote /etc/default/bartendro with `>`,
# from both branches of a test whose two halves set the identical value -- so
# the choice did nothing, and the write undid two things that were not its to
# undo. `provision.sh` creates that file once and then leaves it alone, on
# purpose, so a redeploy cannot silently flip a bench machine back into
# hardware mode. And README tells operators to put BARTENDRO_SCANNER_NAME in
# it, which every run of this script then deleted.
#
# Simulation is a setting on the machine now, and the server falls back to it
# on its own when no router board answers -- so a bench needs nothing said
# here. SOFTWARE_ONLY is kept as an argument because it is what somebody
# reaches for, and it says so rather than pretending to act.

if [ "$SOFTWARE_ONLY" = "1" ]; then
    say "Bench machine"
    echo "    nothing to set: with no router board answering, the server"
    echo "    simulates the pumps on its own. Turn it off for good under"
    echo "    Admin -> Settings once a board is wired up."
fi

# --- 6. frontend -------------------------------------------------------------

if [ -d "$UI_REPO" ]; then
    say "Building and copying the frontend"
    ( cd "$UI_REPO" && npm run build >/dev/null 2>&1 ) || die "frontend build failed -- run 'npm run build' in $UI_REPO to see why"
    ssh "$PI" "mkdir -p $REMOTE/www"
    rsync -az --delete "$UI_REPO/dist/" "$PI:$REMOTE/www/"
    echo "    copied"
else
    warn "no frontend at $UI_REPO; set UI_REPO=... and rerun, or use deploy.sh --ui"
fi

# --- 7. reboot ---------------------------------------------------------------

say "Rebooting (the I2C and UART changes need it)"
run_root "systemctl reboot" >/dev/null 2>&1 || true

printf '    waiting'
sleep 15
for _ in $(seq 1 40); do
    if ssh -o BatchMode=yes -o ConnectTimeout=6 "$PI" true 2>/dev/null; then break; fi
    printf '.'
    sleep 10
done
echo

# --- 8. verify ---------------------------------------------------------------

say "Verifying"
for check in "/dev/ttyS0:serial port" "/dev/i2c-1:I2C bus"; do
    dev="${check%%:*}"; label="${check#*:}"
    if ssh "$PI" "test -e $dev" 2>/dev/null; then echo "    $label present"; else warn "$label MISSING ($dev)"; fi
done

CODE=""
for _ in $(seq 1 12); do
    CODE="$(ssh "$PI" "curl -fsS -o /dev/null -w '%{http_code}' http://127.0.0.1/ws/status 2>/dev/null" 2>/dev/null || true)"
    [ "$CODE" = "200" ] && break
    sleep 5
done

if [ "$CODE" = "200" ]; then
    printf '\n\033[1mReady.\033[0m  http://%s/\n\n' "$HOST"
else
    warn "the API answered '${CODE:-nothing}' rather than 200"
    ssh "$PI" 'journalctl -u bartendro --no-pager -n 25 -o cat' 2>/dev/null | tail -25
    echo
    die "provisioned, but the server is not healthy -- see the log above"
fi
