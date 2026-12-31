# Sourced by flash-card.sh after mounting the boot partition.
# --- apply the headless configuration ---------------------------------------

if [ -f "$BOOT/user-data" ] && [ -f "$BOOT/meta-data" ]; then
    say "Writing cloud-init settings"
    # NoCloud reads these files from /boot/firmware. JSON is valid YAML
    # and quotes SSIDs, password hashes and user input without a YAML dependency.
    PI_HOST="$HOSTNAME" PI_USER="$PIUSER" HASH="$PWHASH" TZ_NAME="$TZONE" \
    SSID="$WIFI_SSID" PSK="${WIFI_PSK:-}" COUNTRY="${WIFI_CC:-}" python3 - "$BOOT" <<'PY'
import json, os, re, sys
from pathlib import Path

boot = Path(sys.argv[1])
env = os.environ
user = {"name": env["PI_USER"], "passwd": env["HASH"],
        "lock_passwd": False, "shell": "/bin/bash"}
config = {"hostname": env["PI_HOST"], "manage_etc_hosts": True,
          "users": [user], "ssh_pwauth": True, "timezone": env["TZ_NAME"],
          "keyboard": {"layout": "us"}}
(boot / "user-data").write_text("#cloud-config\n" + json.dumps(config, indent=2) + "\n")
if env["SSID"]:
    country = env["COUNTRY"].upper()
    wifi = {"dhcp4": True, "optional": True, "regulatory-domain": country,
            "access-points": {env["SSID"]: {"password": env["PSK"]}}}
    network = {"version": 2, "wifis": {"wlan0": wifi},
               "ethernets": {"eth0": {"dhcp4": True, "optional": True}}}
    (boot / "network-config").write_text(json.dumps(network, indent=2) + "\n")
    cmdline = boot / "cmdline.txt"
    if cmdline.exists():
        line = re.sub(r"cfg80211\.ieee80211_regdom=\S+",
                      "cfg80211.ieee80211_regdom=" + country, cmdline.read_text())
        cmdline.write_text(line)
PY
else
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
fi

touch "$BOOT/ssh"
