#!/usr/bin/env bash
#
# What a card flashed from the Bartendro image does on the Pi, because the
# image was built on some other machine that could not know it.
#
# Once, on the first boot:
#
#   - The GPIO package. RPi.GPIO cannot drive a Pi 5, whose GPIO hangs off the
#     RP1 chip; rpi-lgpio offers the same API on top of lgpio. The image is
#     built with RPi.GPIO and both are in its uv cache, so a Pi 5 swaps
#     offline -- on its own hotspot it has no internet to fetch from.
#   - The radio. Raspberry Pi OS keeps wifi soft-blocked until a country is
#     set; the image sets one on the kernel command line, and this lifts the
#     block that was already saved.
#
# Every boot, and a no-op once done:
#
#   - The login user, if Imager made one. The checkout is handed to them and
#     they may restart the service, which is what scripts/deploy.sh needs -- the
#     same arrangement provision.sh makes for whoever ran it. Every boot rather
#     than once because cloud-init may create that user after this has run.
#
# The certificate authority and the session key are not here and not in the
# image: Caddy and the server each make their own the first time they start,
# so no two machines share one.

set -u

REPO=/opt/bartendro
MARK=/var/lib/bartendro/image-first-boot

log() { echo "bartendro-firstboot: $*"; }

if [ -f "$MARK" ]; then
    MODEL="$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo unknown)"
    log "first boot on: $MODEL"
    if echo "$MODEL" | grep -q "Raspberry Pi 5"; then
        if (cd "$REPO" && UV_CACHE_DIR=/var/cache/bartendro/uv UV_PYTHON=/usr/bin/python3 \
                /usr/local/bin/uv sync --offline --no-dev --extra hardware-pi5); then
            log "Pi 5: rpi-lgpio in place of RPi.GPIO"
        else
            log "Pi 5: could not swap to rpi-lgpio; the status LED will not work"
        fi
    fi
    rfkill unblock wifi 2>/dev/null || true
    rm -f "$MARK"
fi

USER_1000="$(getent passwd 1000 | cut -d: -f1)"
if [ -n "$USER_1000" ] && [ "$(stat -c %U "$REPO/www")" != "$USER_1000" ]; then
    chown -R "$USER_1000":"$(id -gn "$USER_1000")" "$REPO"
    SUDOERS="$(mktemp)"
    for cmd in "restart bartendro" "start bartendro" "stop bartendro" "restart caddy"; do
        echo "$USER_1000 ALL=(root) NOPASSWD: /usr/bin/systemctl $cmd" >> "$SUDOERS"
    done
    if visudo -c -f "$SUDOERS" >/dev/null 2>&1; then
        install -m 0440 -o root -g root "$SUDOERS" /etc/sudoers.d/bartendro-deploy
    fi
    rm -f "$SUDOERS"
    log "$USER_1000 owns $REPO and may restart the service"
fi

exit 0
