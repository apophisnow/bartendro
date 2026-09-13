# Building a Bartendro SD card

The card is stock Raspberry Pi OS plus a provisioning script. There is no
custom image to build: flash the official OS, boot it, run
`scripts/provision.sh`.

Tested target: **Raspberry Pi OS 64-bit, Bookworm or newer**. The server needs
Python 3.11+, which rules out the old Raspbian images the original Bartendro
shipped on.

---

## 1. Flash the card

### Use Raspberry Pi Imager if you can

balenaEtcher writes the image faithfully but it **cannot pre-configure the
OS**. Raspberry Pi Imager can, and that matters here: since Bookworm there is
no default `pi` user and SSH is off, so a card flashed with Etcher boots with
no way in except a monitor and keyboard.

In Imager, pick *Raspberry Pi OS (64-bit)*, then open the settings gear before
writing and set:

- hostname `bartendro`
- a username and password
- **enable SSH**
- your wifi network — the Pi needs internet to install packages

### If you are using balenaEtcher

Flash *Raspberry Pi OS (64-bit)*, then before ejecting, add two files to the
small `bootfs` partition that appears on your desktop:

1. An empty file named `ssh` (no extension) — turns SSH on.
2. `userconf.txt`, one line, with a password hash you generate:

   ```sh
   echo "karl:$(echo 'yourpassword' | openssl passwd -6 -stdin)" > /Volumes/bootfs/userconf.txt
   ```

That gets you a login. For the network, plug the Pi into **ethernet** for
provisioning — configuring wifi by hand on Bookworm means hand-writing a
NetworkManager profile, and you are about to install a UI that does exactly
that for you.

### If the customisation does not take

`custom.toml` is only read once, by a first-boot hook (`init=.../firstboot` in
`cmdline.txt`). If the card has been booted before, that hook is already gone
and the file is ignored silently -- you get the interactive setup wizard
instead. Two ways to tell a card has already booted:

```sh
grep -o 'init=[^ ]*' /Volumes/bootfs/cmdline.txt   # missing => already booted
diskutil list external                             # rootfs grown past ~2.4 GB
```

The fix is to reflash rather than to edit `custom.toml`, which will not be
re-read. If you would rather just finish setting the machine up by hand at the
console, see *Configuring wifi and SSH by hand* below.

---

## 2. First boot and copy the code

```sh
ssh karl@bartendro.local        # or the IP from your router

sudo mkdir -p /opt/bartendro
sudo chown "$USER" /opt/bartendro
git clone <your-bartendro-remote> /opt/bartendro
```

The script works from wherever the repo lives — `/opt/bartendro` is just the
path the shipped nginx and systemd files assume, and the script rewrites them
to match if you put it elsewhere.

---

## 3. Build and copy the frontend

The UI is a separate repo (`barbot`) and is built on your laptop, not on the
Pi — installing a Node toolchain on the robot is not worth it.

On your laptop:

```sh
cd ~/repos/barbot
npm ci
npm run build
rsync -av dist/ karl@bartendro.local:/opt/bartendro/www/
```

Re-run those last two lines any time you change the frontend. Nothing needs
restarting — nginx serves the files straight off disk.

---

## 4. Provision

```sh
cd /opt/bartendro
sudo ./scripts/provision.sh
sudo reboot
```

It is idempotent, so re-run it after pulling new code. What it does:

| Step | Why |
|---|---|
| Installs nginx, memcached, avahi, NetworkManager, i2c-tools | Runtime |
| `dtparam=i2c_arm=on`, `enable_uart=1` | The buses that pour drinks |
| Strips `console=serial0` from `cmdline.txt` | A login console on that UART fights the router board for the port |
| Installs `uv` and syncs Python deps | Flask 3 / SQLAlchemy 2 stack |
| Picks `RPi.GPIO` **or** `rpi-lgpio` | See *Pi 5* below |
| Creates `bartendro.db`, runs `alembic upgrade head` | Schema |
| Installs an nginx site and a `bartendro` systemd unit | Replaces the old restartd setup |
| Sets the hostname to `bartendro` | Makes `bartendro.local` resolve |

The reboot is not optional — the I2C and UART changes only take effect then.

---

## How the hardware is actually driven

Worth knowing before you debug anything:

- **Serial UART** (`/dev/ttyS0`, 9600 baud) carries every motor command —
  `dispense_ticks`, `dispense_time`, `set_motor_direction`. This is what pours
  drinks.
- **I2C** (bus 1, address 4) is the router board, which selects *which*
  dispenser hears those serial commands.
- **GPIO** drives one thing: the three-pin status LED (BOARD 18/16/22). It is
  cosmetic. Nothing stops working if it fails.

Check the first two after provisioning:

```sh
i2cdetect -y 1      # the router board should appear at address 04
ls -l /dev/ttyS0
```

### Pi 5

`RPi.GPIO` cannot work on a Pi 5 — its GPIO hangs off the RP1 southbridge
rather than the SoC. `provision.sh` detects the board and installs `rpi-lgpio`
instead, which provides the same `RPi.GPIO` import, so no code changes. The
serial and I2C paths that actually pour drinks are unaffected either way.

---

## 5. Choose how it joins the network

Log in at `http://bartendro.local/` and go to **Network**. Two modes:

- **Own hotspot** — broadcasts `bartendro`, and the machine is at `10.0.0.1`.
  This is the party mode: no infrastructure needed.
- **Join an existing network** — sits on your wifi like anything else. Reach it
  at `bartendro.local`.

Switching to a network is probationary: if it cannot get an IP within 45
seconds it puts the hotspot back automatically, so a mistyped password cannot
strand a headless machine.

---

## Configuring wifi and SSH by hand

Needed if you set the card up through the interactive wizard rather than
`custom.toml`. Run these at the Pi's console:

```sh
# Keyboard first -- Raspberry Pi OS defaults to the UK layout, so on a US
# keyboard " comes out as @. Until this is fixed, " is Shift+2.
sudo raspi-config nonint do_configure_keyboard us

# SSH
sudo systemctl enable --now ssh

# The radio stays soft-blocked until a country is set
sudo raspi-config nonint do_wifi_country US
sudo rfkill unblock wifi

# Join the network. --ask prompts for the password rather than taking it as an
# argument: no quoting (helpful on a wrong keymap) and nothing left in history.
sudo nmcli device wifi list
sudo nmcli --ask device wifi connect your-ssid

# Check
nmcli device status
hostname -I
```

`nmcli device status` should report `wlan0  wifi  connected  <your-ssid>`. An
empty `wifi list` means the radio is still blocked -- check `rfkill list`, and
set the country code, which is what unblocks it.

These are NetworkManager commands, which is the same stack the Network admin
page drives, so getting this far also confirms that page will work.

---

## Troubleshooting

```sh
systemctl status bartendro
journalctl -u bartendro -f
sudo nginx -t
```

**Server will not start, complains about the router board.** Check the serial
console really is gone (`cat /boot/firmware/cmdline.txt`) and that you
rebooted. To bring the UI up without hardware while you investigate:

```sh
cd /opt/bartendro/ui
sudo BARTENDRO_SOFTWARE_ONLY=1 uv run --no-sync python bartendro_server.py --software-only
```

**Network page says NetworkManager is not available.** `sudo systemctl enable
--now NetworkManager`. On an image that still uses `dhcpcd`, the two conflict —
NetworkManager must be the one in charge.

**Frontend loads but every API call 502s.** nginx is up and Flask is not:
`journalctl -u bartendro -n 50`.
