#!/usr/bin/env bash
#
# Write a Raspberry Pi OS image to an SD card and apply the headless setup that
# Raspberry Pi Imager would normally apply.
#
# Exists because rpi-imager 2.0.11.1 segfaults partway through writing on
# macOS 26. This does the same job with dd plus a custom.toml, and unlike the
# GUI it is repeatable and scriptable.
#
#     ./scripts/flash-card.sh <image.img.xz> <disk>
#     ./scripts/flash-card.sh ~/Downloads/2026-06-18-raspios-trixie-arm64-lite.img.xz disk3
#
# macOS only. No password is ever passed as an argument -- you are prompted,
# and what lands on the card is a hash, not the plaintext.

set -euo pipefail

IMAGE="${1:-}"
DISK="${2:-}"

die()  { printf '\033[31merror: %s\033[0m\n' "$*" >&2; exit 1; }
say()  { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

# Card device numbers shift between insertions, so never assume last time's.
# With no disk argument, show what is actually plugged in right now.
if [ -z "$DISK" ]; then
    echo "Removable external disks currently attached:" >&2
    echo >&2
    diskutil list external physical 2>/dev/null |
        awk '/^\/dev\/disk/{d=$1} /Removable|FDisk_partition|GUID_partition/{if(d){print "  " d; d=""}}' >&2
    diskutil list external physical >&2
    echo >&2
    die "usage: $0 <image.img.xz> <diskN>   (pick the disk from the list above)"
fi

[ -n "$IMAGE" ] || die "usage: $0 <image.img.xz> <diskN>"
[ -f "$IMAGE" ] || die "no such image: $IMAGE"
[ "$(uname)" = "Darwin" ] || die "this script is macOS-specific"

DISK="${DISK#/dev/}"
DEV="/dev/$DISK"
RAW="/dev/r$DISK"   # the raw node: dd to this is an order of magnitude faster

# --- refuse to write to anything that is not a removable external disk ------

INFO="$(diskutil info "$DISK" 2>/dev/null)" || die "no such disk: $DISK"
grep -q "Removable Media:.*Removable"  <<<"$INFO" || die "$DISK is not removable -- refusing"
grep -qE "Internal:.*No|Device Location.*External" <<<"$INFO" || die "$DISK looks internal -- refusing"

SIZE="$(awk -F'[()]' '/Disk Size/{print $2; exit}' <<<"$INFO")"
NAME="$(awk -F': *' '/Device \/ Media Name/{print $2; exit}' <<<"$INFO")"

cat <<EOF

  About to ERASE and overwrite:

      device : $DEV
      media  : $NAME
      size   : $SIZE

  Everything on it will be destroyed.

EOF
read -r -p "  Type the disk name ($DISK) to continue: " CONFIRM
[ "$CONFIRM" = "$DISK" ] || die "aborted"

# --- collect the settings that go onto the card -----------------------------

say "Headless setup"
read -r -p "  Pi hostname [bartendro]: " HOSTNAME
HOSTNAME="${HOSTNAME:-bartendro}"
read -r -p "  Username for the Pi [$(whoami)]: " PIUSER
PIUSER="${PIUSER:-$(whoami)}"

read -r -s -p "  Password for $PIUSER: " PIPASS; echo
[ -n "$PIPASS" ] || die "a password is required"
read -r -s -p "  Confirm password: " PIPASS2; echo
[ "$PIPASS" = "$PIPASS2" ] || die "passwords do not match"

read -r -p "  Wifi SSID (blank to skip wifi and use ethernet): " WIFI_SSID
if [ -n "$WIFI_SSID" ]; then
    read -r -s -p "  Wifi password: " WIFI_PASS; echo
    read -r -p "  Wifi country code [CA]: " WIFI_CC
    WIFI_CC="${WIFI_CC:-CA}"
fi
read -r -p "  Timezone [America/Vancouver]: " TZONE
TZONE="${TZONE:-America/Vancouver}"

# SHA-512 crypt, the same format Imager writes.
PWHASH="$(openssl passwd -6 "$PIPASS")"

# The wifi PSK is derived here so the plaintext passphrase never touches the
# card: PBKDF2-HMAC-SHA1 over the SSID, 4096 rounds, which is what WPA uses.
if [ -n "$WIFI_SSID" ]; then
    WIFI_PSK="$(SSID="$WIFI_SSID" PASS="$WIFI_PASS" python3 -c '
import hashlib, os
print(hashlib.pbkdf2_hmac("sha1", os.environ["PASS"].encode(),
                          os.environ["SSID"].encode(), 4096, 32).hex())')"
fi

# --- write ------------------------------------------------------------------

# Prime sudo now. Otherwise its password prompt turns up in the middle of the
# xz|dd pipeline, where it is easy to mistake for part of the write.
sudo -v

say "Unmounting $DEV"
diskutil unmountDisk "$DEV"

say "Writing the image (a few minutes; ctrl-T shows progress)"
# bs=4m is the sweet spot on macOS raw devices.
if [[ "$IMAGE" == *.xz ]]; then
    xz -dc "$IMAGE" | sudo dd of="$RAW" bs=4m
else
    sudo dd if="$IMAGE" of="$RAW" bs=4m
fi
sync

say "Mounting the boot partition"
# macOS often re-mounts on its own after dd; give it a moment either way.
sleep 3
diskutil mountDisk "$DEV" >/dev/null 2>&1 || true
sleep 2

BOOT=""
for candidate in /Volumes/bootfs /Volumes/boot; do
    [ -d "$candidate" ] && BOOT="$candidate" && break
done
[ -n "$BOOT" ] || die "could not find the boot partition -- is the card still inserted?"
echo "    boot partition at $BOOT"

# --- apply the headless configuration ---------------------------------------

say "Writing custom.toml"
# Processed on first boot by raspberrypi-sys-mods, the same mechanism Imager
# uses. Doing it this way means no firstrun.sh hand-rolling.
{
    echo 'config_version = 1'
    echo
    echo '[system]'
    echo "hostname = \"$HOSTNAME\""
    echo
    echo '[user]'
    echo "name = \"$PIUSER\""
    echo "password = \"$PWHASH\""
    echo 'password_encrypted = true'
    echo
    echo '[ssh]'
    echo 'enabled = true'
    echo 'password_authentication = true'
    if [ -n "$WIFI_SSID" ]; then
        echo
        echo '[wlan]'
        echo "ssid = \"$WIFI_SSID\""
        echo "password = \"$WIFI_PSK\""
        echo 'password_encrypted = true'
        echo 'hidden = false'
        echo "country = \"$WIFI_CC\""
    fi
    echo
    echo '[locale]'
    echo "timezone = \"$TZONE\""
    echo 'keymap = "us"'
} > "$BOOT/custom.toml"

# Belt and braces: an empty `ssh` file turns SSH on even if custom.toml is not
# processed for some reason.
touch "$BOOT/ssh"

say "Ejecting"
sync
diskutil eject "$DEV"

cat <<EOF

Done. Put the card in the Pi and power it up.

  First boot takes a couple of minutes (it resizes the filesystem and applies
  custom.toml, then reboots). After that:

      ssh $PIUSER@$HOSTNAME.local

  Then follow docs/sdcard.md from "First boot and copy the code".

EOF
