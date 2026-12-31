#!/usr/bin/env bash
# Exercise only the configuration writer, never the disk operations.
set -euo pipefail
BOOT=$(mktemp -d)
trap 'rm -rf "$BOOT"' EXIT
HOSTNAME=bartendro PIUSER=robot PWHASH='$6$test$fixture' TZONE=America/Vancouver
WIFI_SSID='Bar "A"' WIFI_CC=CA WIFI_PSK=$(printf '%064d' 1)
say() { :; }
write_config() {
    source "$(dirname "$0")/card-config.sh"
}
echo '#cloud-config' > "$BOOT/user-data"
echo 'instance_id: rpios-image' > "$BOOT/meta-data"
echo 'rootwait cfg80211.ieee80211_regdom=US' > "$BOOT/cmdline.txt"
write_config
python3 - "$BOOT" <<'PY'
import json, pathlib, sys
boot = pathlib.Path(sys.argv[1])
header, data = (boot/'user-data').read_text().split('\n', 1)
assert header == '#cloud-config'
cfg = json.loads(data)
assert cfg['users'][0]['name'] == 'robot'
assert cfg['users'][0]['passwd'] == '$6$test$fixture'
assert cfg['users'][0]['lock_passwd'] is False
assert cfg['ssh_pwauth'] and (boot/'ssh').exists()
net = json.loads((boot/'network-config').read_text())
assert net['wifis']['wlan0']['access-points']['Bar "A"']['password'] == '1'.zfill(64)
assert 'regdom=CA' in (boot/'cmdline.txt').read_text()
PY
rm "$BOOT/user-data" "$BOOT/meta-data"
write_config
grep -q 'name = "robot"' "$BOOT/custom.toml"
