#!/usr/bin/env bash
#
# Turn a Raspberry Pi OS Lite image into a Bartendro one. Runs as root inside
# the arm64 container scripts/build-image.sh starts -- not by hand, and not on
# a Pi.
#
#     build.sh <raspios .img.xz>
#
# with the repo at /src (the frontend already built into frontend/dist), the
# downloaded base in /work, and the result written to /out.
#
# The image is provisioned by provision.sh itself, run inside it, so a card
# from here and a card set up by bootstrap.sh are made by the same script.
# What only the Pi can decide is left to firstboot.sh.

set -euo pipefail

BASE="$1"
VERSION="${VERSION:-dev}"
SRC=/src
OUT=/out
# Working files live in the container, not in /work: on Docker Desktop that is
# a folder shared with the Mac, where every write of a multi-gigabyte image
# crosses into macOS -- and where a read-only file left by a failed run cannot
# be overwritten by the next one.
WORK="$(mktemp -d /var/tmp/bartendro-image.XXXXXX)"
IMG="$WORK/bartendro-$VERSION.img"
ROOT=/mnt/bartendro
# Room for the packages, the venv and both GPIO builds. Whatever is left over
# costs nothing once compressed, and the first boot grows the root partition
# to fill the card anyway.
GROW=2G

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

ROOT_LOOP=""
BOOT_LOOP=""
unmount() {
    set +e
    for m in boot/firmware dev/pts dev proc sys run; do
        mountpoint -q "$ROOT/$m" && umount -l "$ROOT/$m"
    done
    mountpoint -q "$ROOT" && umount -l "$ROOT"
    [ -n "$BOOT_LOOP" ] && losetup -d "$BOOT_LOOP"
    [ -n "$ROOT_LOOP" ] && losetup -d "$ROOT_LOOP"
    BOOT_LOOP=""
    ROOT_LOOP=""
    set -e
}
trap 'unmount; rm -rf "$WORK"' EXIT

say "Unpacking $(basename "$BASE")"
xz -dc "$BASE" > "$IMG"

say "Making room"
truncate -s "+$GROW" "$IMG"
echo ", +" | sfdisk --quiet --no-reread --no-tell-kernel -N 2 "$IMG"

# Each partition gets a loop device of its own at its offset. Scanning the
# image for partitions (losetup -P) needs udev to make the nodes, and a
# container has none -- Docker Desktop's in particular.
part() {  # part <n> -> "<start> <size>" in sectors
    sfdisk -d "$IMG" | grep "^${IMG}$1 " \
        | sed -E 's/.*start= *([0-9]+), *size= *([0-9]+).*/\1 \2/'
}
read -r BOOT_START BOOT_SIZE < <(part 1)
read -r ROOT_START ROOT_SIZE < <(part 2)
BOOT_LOOP="$(losetup --find --show --offset $((BOOT_START * 512)) --sizelimit $((BOOT_SIZE * 512)) "$IMG")"
ROOT_LOOP="$(losetup --find --show --offset $((ROOT_START * 512)) --sizelimit $((ROOT_SIZE * 512)) "$IMG")"
e2fsck -fy "$ROOT_LOOP" >/dev/null || [ $? -le 1 ]
resize2fs "$ROOT_LOOP" >/dev/null

say "Mounting"
mkdir -p "$ROOT"
mount "$ROOT_LOOP" "$ROOT"
mount "$BOOT_LOOP" "$ROOT/boot/firmware"
for m in dev dev/pts proc sys run; do
    mount --bind "/$m" "$ROOT/$m"
done

# Nothing may start while packages install: there is no running system here to
# start it in, and a daemon that did start would be running in this container.
cat > "$ROOT/usr/sbin/policy-rc.d" <<'EOF'
#!/bin/sh
exit 101
EOF
chmod +x "$ROOT/usr/sbin/policy-rc.d"
# The image's own resolv.conf is NetworkManager's, and empty. Borrowed for the
# build and put back after.
cp -a "$ROOT/etc/resolv.conf" "$WORK/resolv.conf.image" 2>/dev/null || true
rm -f "$ROOT/etc/resolv.conf"
cp /etc/resolv.conf "$ROOT/etc/resolv.conf"
# Empty in a released image, which is what makes each card mint its own on
# first boot. Kept that way whatever the packages do to it.
cp -a "$ROOT/etc/machine-id" "$WORK/machine-id.image"

say "Copying Bartendro into /opt/bartendro"
mkdir -p "$ROOT/opt/bartendro/www"
# The same exclusions deploy.sh makes, and for the same reason: what is in the
# build machine's checkout beyond the source -- its database, its session key,
# its uploads -- belongs to that machine, and an image would give it to every
# card flashed from it.
rsync -a --delete \
    --exclude '.git/' --exclude '.venv/' --exclude '__pycache__/' \
    --exclude 'frontend/' --exclude '.mypy_cache/' --exclude '.DS_Store' \
    --exclude '.image-cache/' --exclude 'dist-image/' \
    --exclude 'ui/bartendro.db' --exclude 'ui/bartendro.db.backup-*' \
    --exclude 'ui/.db-backups/' --exclude 'ui/dispensers.json' \
    --exclude 'ui/instance/' --exclude 'ui/logs/' \
    --exclude 'ui/content/static/images/' --exclude 'ui/content/static/sounds/' \
    --exclude 'www/' \
    "$SRC/" "$ROOT/opt/bartendro/"
rsync -a --delete "$SRC/frontend/dist/" "$ROOT/opt/bartendro/www/"
echo "$VERSION" > "$ROOT/opt/bartendro/ui/version.txt"

# An arm64 container on an x86 machine is QEMU underneath, and /proc/cpuinfo
# still describes the x86 host. Caddy, like any Go program, can crash under
# QEMU user emulation for reasons that have nothing to do with its config, so
# there its validation is skipped rather than failing the build -- on an arm64
# machine, which is where CI builds the released images, it always runs.
EMULATED=0
grep -qiE 'GenuineIntel|AuthenticAMD' /proc/cpuinfo && EMULATED=1
[ "$EMULATED" = 1 ] && echo "    emulated build: Caddy's config check will be skipped"

say "Provisioning inside the image"
chroot "$ROOT" /usr/bin/env -i \
    HOME=/root PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LANG=C.UTF-8 BARTENDRO_IMAGE=1 BARTENDRO_SKIP_CADDY_VALIDATE="$EMULATED" \
    /bin/bash /opt/bartendro/scripts/provision.sh

say "Tidying up"
rm -f "$ROOT/usr/sbin/policy-rc.d"
rm -f "$ROOT/etc/resolv.conf"
[ -e "$WORK/resolv.conf.image" ] && cp -a "$WORK/resolv.conf.image" "$ROOT/etc/resolv.conf"
cp -a "$WORK/machine-id.image" "$ROOT/etc/machine-id"
rm -rf "$ROOT/root/.cache" "$ROOT/tmp/"* "$ROOT/var/tmp/"*
# Nothing a machine should inherit from the build: Caddy's authority and the
# session key are made per machine, and neither may exist yet.
for secret in "$ROOT/var/lib/caddy/.local/share/caddy" "$ROOT/root/.local/share/caddy" \
              "$ROOT/opt/bartendro/ui/instance"; do
    if [ -e "$secret" ]; then
        echo "refusing to ship $secret -- it would be the same on every card" >&2
        exit 1
    fi
done

unmount

# Blocks the packages freed are still full of whatever was in them; zeroed,
# they compress to nothing.
ROOT_LOOP="$(losetup --find --show --offset $((ROOT_START * 512)) --sizelimit $((ROOT_SIZE * 512)) "$IMG")"
zerofree "$ROOT_LOOP"
losetup -d "$ROOT_LOOP"
ROOT_LOOP=""

say "Compressing"
mkdir -p "$OUT"
xz -T0 -6 -c "$IMG" > "$OUT/$(basename "$IMG").xz"
rm -f "$IMG"
(cd "$OUT" && sha256sum "$(basename "$IMG").xz" > "$(basename "$IMG").xz.sha256")
ls -lh "$OUT/$(basename "$IMG").xz"
