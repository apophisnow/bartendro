#!/usr/bin/env bash
#
# Turn a freshly flashed Raspberry Pi OS card into a Bartendro.
#
# Flash stock Raspberry Pi OS (64-bit, Bookworm or newer) with Raspberry Pi
# Imager or balenaEtcher, boot it, copy this repo onto the Pi, then:
#
#     sudo ./scripts/provision.sh
#
# Safe to re-run: every step checks before it changes anything.
#
# It also builds the SD card image. scripts/image/build.sh runs it inside the
# mounted image with BARTENDRO_IMAGE=1, which is a chroot on some other
# machine rather than a Pi: there is no board to ask for its model, no running
# systemd to start anything in, no address worth putting in a certificate and
# no login user to hand the checkout to. Each of those is skipped here and
# done, where it has to be, by scripts/image/firstboot.sh on the Pi itself.

set -euo pipefail

IMAGE="${BARTENDRO_IMAGE:-0}"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WWW="$REPO/www"

say()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[33m    warning: %s\033[0m\n' "$*"; }

if [ "$(id -u)" -ne 0 ]; then
    echo "Run this with sudo." >&2
    exit 1
fi

# --- work out what board and OS we are on ----------------------------------

if [ "$IMAGE" = 1 ]; then
    MODEL="(an image, for whichever board it is flashed for)"
else
    MODEL="$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo unknown)"
fi
say "Board: $MODEL"

# Bookworm moved the boot partition. Older releases still use /boot.
if [ -d /boot/firmware ]; then BOOT=/boot/firmware; else BOOT=/boot; fi
CONFIG="$BOOT/config.txt"
CMDLINE="$BOOT/cmdline.txt"
[ -f "$CONFIG" ] || { echo "Cannot find $CONFIG -- is this Raspberry Pi OS?" >&2; exit 1; }

# RPi.GPIO talks to the SoC registers directly and cannot work on the Pi 5,
# whose GPIO hangs off the RP1 chip. rpi-lgpio presents the identical
# `RPi.GPIO` API on top of lgpio, so no application code changes.
if echo "$MODEL" | grep -q "Raspberry Pi 5"; then
    GPIO_EXTRA="hardware-pi5"
    warn "Pi 5 detected: installing rpi-lgpio in place of RPi.GPIO."
else
    GPIO_EXTRA="hardware"
fi

# --- packages ---------------------------------------------------------------

say "Installing system packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
# python3-dev and a compiler are not optional: RPi.GPIO ships as a source
# distribution with a C extension and has no prebuilt aarch64 wheel. Nor does
# lgpio, under the Pi 5's rpi-lgpio, which also wants swig and its own C
# library to build against -- installed on every board, because an image is
# built before anybody knows which board it is for.
apt-get install -y -qq \
    memcached i2c-tools avahi-daemon network-manager \
    curl ca-certificates git sqlite3 \
    debian-keyring debian-archive-keyring apt-transport-https \
    python3 python3-dev build-essential swig liblgpio-dev

# Caddy is the front door, and it is what makes https free: it runs a
# certificate authority of its own and reissues from it every twelve hours,
# with nothing to run and nothing to expire. Debian has carried it since
# bookworm, but an older or trimmed index has not, so fall back to the
# project's own repository rather than failing here.
if ! apt-cache policy caddy 2>/dev/null | grep -q 'Candidate: [0-9]'; then
    warn "no caddy in the apt index; adding the project's repository"
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
        | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
    curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
        > /etc/apt/sources.list.d/caddy-stable.list
    apt-get update -qq
fi
apt-get install -y -qq caddy

# --- enable the buses that actually drive the machine -----------------------
#
# Drinks are poured over the serial UART; the router board that selects which
# dispenser hears those commands is on I2C. GPIO is only the status LED.

say "Enabling I2C and the serial port"
add_config() {
    if ! grep -qxF "$1" "$CONFIG"; then
        echo "$1" >> "$CONFIG"
        echo "    added to config.txt: $1"
    fi
}
cp -n "$CONFIG" "$CONFIG.bartendro-backup" 2>/dev/null || true
add_config "dtparam=i2c_arm=on"
add_config "enable_uart=1"

# A login console on the same UART will fight the router board for the port.
if grep -qE 'console=(serial0|ttyAMA0|ttyS0)[^ ]*' "$CMDLINE"; then
    cp -n "$CMDLINE" "$CMDLINE.bartendro-backup" 2>/dev/null || true
    sed -i -E 's/console=(serial0|ttyAMA0|ttyS0)[^ ]*[ ]?//g' "$CMDLINE"
    echo "    removed the serial console from cmdline.txt"
fi
systemctl disable --now serial-getty@ttyS0.service    2>/dev/null || true
systemctl disable --now serial-getty@ttyAMA0.service  2>/dev/null || true

# Load i2c-dev now so the first run does not need a reboot to see the bus.
grep -qxF "i2c-dev" /etc/modules || echo "i2c-dev" >> /etc/modules
modprobe i2c-dev 2>/dev/null || true

# --- python -----------------------------------------------------------------

say "Installing uv and Python dependencies"
if ! command -v uv >/dev/null 2>&1; then
    curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh
fi
cd "$REPO"
if [ "$IMAGE" = 1 ]; then
    # The board is not known until the card is in one, so both GPIO packages
    # are built now and kept in a cache the image carries. firstboot.sh swaps
    # to the Pi 5 one from that cache, offline -- a machine on its own hotspot
    # has no internet to fetch it from. RPi.GPIO in particular has no aarch64
    # wheel and is compiled from source, which is not a thing to do on a Pi at
    # first boot anyway. The Debian python, never one uv would download.
    export UV_CACHE_DIR=/var/cache/bartendro/uv UV_PYTHON=/usr/bin/python3
    uv sync --no-dev --extra hardware-pi5
fi
# --extra pulls in smbus2 plus whichever GPIO package suits this board, and
# --no-dev leaves out pytest and the browser driver the screenshots use, which
# a machine pouring drinks has no use for.
uv sync --no-dev --extra "$GPIO_EXTRA"

# This script runs as root, so the venv it just built is root-owned -- and
# deploy.sh runs as the login user, whose `uv sync` would then fail with a
# permission error. The service runs as root and reads it either way.
if [ -n "${SUDO_USER:-}" ] && [ -d "$REPO/.venv" ]; then
    chown -R "$SUDO_USER":"$(id -gn "$SUDO_USER")" "$REPO/.venv"
fi

# --- database ---------------------------------------------------------------

say "Preparing the database"
cd "$REPO/ui"
if [ ! -f bartendro.db ]; then
    cp bartendro.db.default bartendro.db
    if [ -d catalog/photos ]; then
        python3 catalog/photos.py
    fi
    echo "    created bartendro.db from the default"
else
    cp bartendro.db "bartendro.db.backup-$(date +%s)"
    echo "    existing database backed up"
fi
uv run --no-sync alembic upgrade head
if [ "$IMAGE" = 1 ]; then
    # Running the migration imports the app, and importing the app makes this
    # machine's session signing key if there is none. In an image that would
    # be one key on every card flashed from it; without it, each makes its own
    # the first time it starts.
    rm -rf "$REPO/ui/instance"
fi

# --- frontend ---------------------------------------------------------------

say "Checking for the built frontend"
if [ ! -f "$WWW/index.html" ]; then
    warn "No frontend at $WWW."
    warn "Build it on your laptop (npm run build in frontend/) and copy"
    warn "the dist/ directory here, e.g.:"
    warn "    ./scripts/deploy.sh --ui"
    mkdir -p "$WWW"
fi
# This script runs as root, so anything it creates is root-owned. Hand the
# frontend directory to the login user or deploy.sh cannot rsync into it.
if [ -n "${SUDO_USER:-}" ]; then
    chown -R "$SUDO_USER":"$(id -gn "$SUDO_USER")" "$WWW"
fi

# --- services ---------------------------------------------------------------

say "Installing the Caddy site"
# The shipped config is written against /opt/bartendro; point it at wherever
# this checkout actually lives.
mkdir -p /etc/caddy
sed "s#/opt/bartendro#$REPO#g" "$REPO/scripts/Caddyfile" > /etc/caddy/Caddyfile

# Which addresses to put in a certificate.
#
# Names are stable and are written into the Caddyfile. Addresses are not, and
# they cannot be left to Caddy's on-demand issuance: a browser opening
# https://192.168.1.47/ sends no server name, so the certificate has to exist
# before the connection does. Whatever the machine answers on right now goes in
# here; re-running this after it moves networks refreshes it.
ADDRESSES=""
# In an image, `hostname -I` is the build machine's addresses -- the names and
# the hotspot are what every flashed card has in common.
[ "$IMAGE" = 1 ] || for addr in $(hostname -I 2>/dev/null || true); do
    case "$addr" in
        127.*|10.0.0.1) ;;
        *.*.*.*) ADDRESSES="$ADDRESSES, https://$addr" ;;
    esac
done
cat > /etc/default/bartendro-caddy <<ADDRS
# Extra addresses to put in this machine's certificate, beyond the names and
# the hotspot address already in /etc/caddy/Caddyfile. Rewritten by
# provision.sh; a leading comma is required.
BARTENDRO_ADDRESSES="$ADDRESSES"
ADDRS
echo "    certificate covers$([ -n "$ADDRESSES" ] && echo "$ADDRESSES" || echo " the names and 10.0.0.1")"

# Debian's caddy.service reads no environment file of its own.
mkdir -p /etc/systemd/system/caddy.service.d
cat > /etc/systemd/system/caddy.service.d/bartendro.conf <<'DROPIN'
[Service]
EnvironmentFile=-/etc/default/bartendro-caddy
DROPIN
systemctl daemon-reload

# A machine provisioned before Caddy still has nginx holding port 80, and two
# web servers cannot both have it. Left installed but disabled rather than
# removed: undoing this is then one systemctl away.
if systemctl is-enabled nginx >/dev/null 2>&1; then
    rm -f /etc/nginx/sites-enabled/bartendro
    systemctl disable --now nginx
    echo "    nginx stopped and disabled -- Caddy has port 80 now"
fi

# Said loudly if it fails: Caddy is the only thing exposed, so a config it
# will not load is a machine nobody can reach at all.
# Somewhere to put whatever validating provisions, so none of it is left in
# an image: `local_certs` can mint a certificate authority just by loading, and
# one baked into an image would be the same authority on every machine.
VALIDATE_HOME="$(mktemp -d)"
if [ "${BARTENDRO_SKIP_CADDY_VALIDATE:-0}" = 1 ]; then
    warn "not checking the Caddyfile: an emulated image build, where Caddy itself can crash"
elif HOME="$VALIDATE_HOME" XDG_DATA_HOME="$VALIDATE_HOME" XDG_CONFIG_HOME="$VALIDATE_HOME" \
        caddy validate --config /etc/caddy/Caddyfile >/dev/null 2>&1; then
    echo "    Caddyfile is valid"
else
    HOME="$VALIDATE_HOME" XDG_DATA_HOME="$VALIDATE_HOME" XDG_CONFIG_HOME="$VALIDATE_HOME" \
        caddy validate --config /etc/caddy/Caddyfile 2>&1 | grep -v '"level":"info"' | tail -5
    rm -rf "$VALIDATE_HOME"
    echo "Caddy will not load that config -- refusing to continue." >&2
    exit 1
fi
rm -rf "$VALIDATE_HOME"
systemctl enable caddy

say "Installing the bartendro service"
# Created once and then left alone, so a redeploy never silently flips a
# machine back into hardware mode while the bench still has no router board.
if [ ! -f /etc/default/bartendro ]; then
    cat > /etc/default/bartendro <<'DEFAULTS'
# Settings for the bartendro service.
#
# Set to 1 to run without a router board attached -- the UI works, drinks are
# simulated rather than poured. Leave at 0 on a real machine.
BARTENDRO_SOFTWARE_ONLY=0
DEFAULTS
    echo "    created /etc/default/bartendro"
fi

sed "s#/opt/bartendro#$REPO#g" "$REPO/scripts/bartendro.service" \
    > /etc/systemd/system/bartendro.service
systemctl daemon-reload
systemctl enable bartendro

say "Allowing the deploy user to restart the service"
# deploy.sh restarts the service on every push; without this it stops to ask
# for a password each time. Scoped to these exact commands rather than blanket
# NOPASSWD, so a stolen deploy key still cannot open a root shell. Validated
# before installing, because a malformed sudoers file locks sudo out entirely.
if [ -n "${SUDO_USER:-}" ]; then
    SUDOERS_TMP="$(mktemp)"
    for cmd in "restart bartendro" "start bartendro" "stop bartendro" "restart caddy"; do
        echo "$SUDO_USER ALL=(root) NOPASSWD: /usr/bin/systemctl $cmd" >> "$SUDOERS_TMP"
    done
    if visudo -c -f "$SUDOERS_TMP" >/dev/null 2>&1; then
        install -m 0440 -o root -g root "$SUDOERS_TMP" /etc/sudoers.d/bartendro-deploy
        echo "    $SUDO_USER may now restart bartendro without a password"
    else
        warn "generated sudoers rule failed validation; skipping"
    fi
    rm -f "$SUDOERS_TMP"
fi

# Enabled and started on a Pi; only enabled in an image, where there is no
# running systemd to start anything in.
enable_now() {
    if [ "$IMAGE" = 1 ]; then systemctl enable "$@"; else systemctl enable --now "$@"; fi
}

say "Enabling NetworkManager"
# The AP/client switching on the admin Network page is driven through nmcli.
enable_now NetworkManager 2>/dev/null || \
    warn "Could not enable NetworkManager -- the Network admin page will not work."

say "Checking the hostname"
# With avahi running, the hostname is how the machine is reached once it joins
# a normal network. Only claim the name if the card is still on the stock
# default -- a hostname the operator chose deliberately is not ours to take,
# and renaming it out from under them breaks the address they are using to
# talk to the machine right now.
if [ "$IMAGE" = 1 ]; then
    # `hostname` here is the build container's. The image's own name is in
    # its files, and Imager rewrites it at first boot if somebody chose one.
    echo bartendro > /etc/hostname
    sed -i -E 's/^127\.0\.1\.1[[:space:]].*/127.0.1.1\tbartendro/' /etc/hosts
    grep -q "^127.0.1.1" /etc/hosts || printf '127.0.1.1\tbartendro\n' >> /etc/hosts
    echo "    named 'bartendro'"
    CURRENT_HOST=bartendro
else
    CURRENT_HOST="$(hostname)"
fi
if [ "$IMAGE" = 1 ]; then
    :
elif [ "$CURRENT_HOST" = "raspberrypi" ]; then
    hostnamectl set-hostname bartendro
    grep -q "127.0.1.1.*bartendro" /etc/hosts || echo "127.0.1.1 bartendro" >> /etc/hosts
    echo "    renamed from the default to 'bartendro'"
else
    grep -q "127.0.1.1.*$CURRENT_HOST" /etc/hosts || echo "127.0.1.1 $CURRENT_HOST" >> /etc/hosts
    echo "    keeping '$CURRENT_HOST'"
fi
enable_now avahi-daemon

if [ "$IMAGE" = 1 ]; then
    say "Preparing the image's first boot"
    # The radio stays soft-blocked on Raspberry Pi OS until a wifi country is
    # set, and then the hotspot never appears. Imager replaces this with the
    # country somebody picked; this is only what a card nobody customised has.
    if ! grep -q 'cfg80211.ieee80211_regdom=' "$CMDLINE"; then
        sed -i 's/$/ cfg80211.ieee80211_regdom=US/' "$CMDLINE"
        echo "    wifi country US, until somebody says otherwise"
    fi
    install -m 0644 "$REPO/scripts/image/bartendro-firstboot.service" \
        /etc/systemd/system/bartendro-firstboot.service
    systemctl enable bartendro-firstboot
    mkdir -p /var/lib/bartendro
    touch /var/lib/bartendro/image-first-boot
    apt-get clean
    exit 0
fi

say "Starting everything"
systemctl restart bartendro
systemctl restart caddy

cat <<EOF

Done.

  Reboot now -- the serial port and I2C changes need it:

      sudo reboot

  After rebooting the machine answers on:
      http://bartendro.local/      (on a normal network)
      http://10.0.0.1/             (when serving its own wifi)

  And on https at the same addresses, which is what a phone needs before
  Chrome will let it read the tag in a glass. Caddy issues those certificates
  from an authority it keeps on this machine and renews them itself; what you
  do once is teach a phone to trust that authority:

      http://bartendro.local/bartendro-ca.crt

  then Settings -> Security -> Encryption & credentials -> Install a
  certificate -> CA certificate. The glasses page can then read tags
  with the phone that is looking at it.

  Nobody can log in yet. Open the machine in a browser and it will ask you to
  make an administrator -- it ships without a password rather than with one
  everybody knows. Check on it with:
      systemctl status bartendro
      journalctl -u bartendro -f

EOF
