#!/usr/bin/env bash
#
# Build an SD card image a bar can flash and use, with nothing to clone and
# nothing to run: Raspberry Pi OS Lite with Bartendro already provisioned.
#
#     ./scripts/build-image.sh            # -> dist-image/bartendro-<version>.img.xz
#
# Needs Docker, and nothing else on the host but Node for the frontend. The
# work happens in a privileged arm64 container (scripts/image/), natively on
# an arm64 machine and under emulation on anything else -- slower there, and
# the same image either way. CI runs this on a tag; see
# .github/workflows/image.yml.
#
# The base is pinned, checksum and all, so an image can be built again from
# the same commit. Move both lines together to follow a new release.

set -euo pipefail

BASE_URL="https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-09-15/2026-09-15-raspios-trixie-arm64-lite.img.xz"
BASE_SHA256="cdf4f3bfac35ae947b46e4e767f935453810549779ac3290e05a6754aee627e5"

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CACHE="$REPO/.image-cache"
OUT="$REPO/dist-image"
# Only this project's own v* tags: the original project's release-2014xxxx
# tags are still in the history, and describe would otherwise name every image
# after one of them.
VERSION="${VERSION:-$(cd "$REPO" && git describe --tags --match 'v*' --always --dirty 2>/dev/null || echo dev)}"

say() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { printf '\033[31merror: %s\033[0m\n' "$*" >&2; exit 1; }

command -v docker >/dev/null || die "Docker is needed to build the image"
command -v npm >/dev/null || die "Node is needed to build the frontend"

sha256() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

mkdir -p "$CACHE" "$OUT"
BASE="$CACHE/$(basename "$BASE_URL")"
if [ ! -f "$BASE" ] || [ "$(sha256 "$BASE")" != "$BASE_SHA256" ]; then
    say "Downloading $(basename "$BASE_URL")"
    curl -fL --progress-bar -o "$BASE.part" "$BASE_URL"
    mv "$BASE.part" "$BASE"
fi
[ "$(sha256 "$BASE")" = "$BASE_SHA256" ] || die "$(basename "$BASE") does not match its checksum"

say "Building the frontend"
( cd "$REPO/frontend" && { [ -d node_modules ] || npm ci; } && npm run build )

say "Building the builder"
docker build --platform linux/arm64 -t bartendro-image-builder "$REPO/scripts/image"

say "Building bartendro-$VERSION.img (several minutes natively, far longer emulated)"
docker run --rm --privileged --platform linux/arm64 \
    -v "$REPO:/src:ro" -v "$CACHE:/work" -v "$OUT:/out" \
    -e VERSION="$VERSION" \
    bartendro-image-builder \
    /bin/bash /src/scripts/image/build.sh "/work/$(basename "$BASE")"

say "Done"
ls -lh "$OUT/bartendro-$VERSION.img.xz"
