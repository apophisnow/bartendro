#!/usr/bin/env bash
#
# Pretend somebody tapped a glass on the reader.
#
#     ./scripts/tap.sh 04:A2:24:B1          # against the dev server
#     ./scripts/tap.sh 04A224B1 bartendro.local
#
# The tag goes into the same hub the real reader publishes into, marked as the
# reader's, so every screen watching /ws/scans sees it exactly as it would see
# a real tap -- the counter's welcome included. This is the bench substitute
# for the hardware, not a shortcut past it.
#
# Case and separators do not matter: 04:A2:24:B1 and 04a224b1 are one glass.
#
# Needs an admin login: standing in for the reader is the one tap that logs
# somebody in at the counter, so staff and scanner phones cannot claim it. Say who with BARTENDRO_USER
# and BARTENDRO_PASSWORD -- there is no default password to fall back on, because
# a machine no longer ships with one.

set -euo pipefail

TAG="${1:-}"
HOST="${2:-127.0.0.1:8080}"
USER_NAME="${BARTENDRO_USER:-bartendro}"
PASSWORD="${BARTENDRO_PASSWORD:-}"

if [ -z "$TAG" ]; then
    echo "usage: $(basename "$0") <tag> [host]" >&2
    echo "       $(basename "$0") 04:A2:24:B1" >&2
    exit 2
fi

if [ -z "$PASSWORD" ]; then
    # Guessing would be worse than asking: the only passwords this script could
    # have guessed were the ones every Bartendro used to ship with.
    echo "set BARTENDRO_PASSWORD (and BARTENDRO_USER if not '$USER_NAME')" >&2
    exit 2
fi

case "$HOST" in
    http://*|https://*) BASE="$HOST" ;;
    *)                  BASE="http://$HOST" ;;
esac

JAR="$(mktemp)"
trap 'rm -f "$JAR"' EXIT

code=$(curl -sS -c "$JAR" -o /dev/null -w '%{http_code}' \
    -X POST "$BASE/ws/session" \
    -H 'Content-Type: application/json' \
    -d "{\"name\":\"$USER_NAME\",\"password\":\"$PASSWORD\"}")
if [ "$code" != "200" ]; then
    echo "could not log in to $BASE as $USER_NAME (HTTP $code)" >&2
    echo "check BARTENDRO_USER and BARTENDRO_PASSWORD" >&2
    exit 1
fi

code=$(curl -sS -b "$JAR" -o /dev/null -w '%{http_code}' \
    -X POST "$BASE/ws/scans" \
    -H 'Content-Type: application/json' \
    -d "{\"nfc_uid\":\"$TAG\",\"source\":\"reader\"}")
if [ "$code" != "200" ]; then
    echo "the machine would not take that tag (HTTP $code)" >&2
    exit 1
fi

echo "tapped $TAG"
