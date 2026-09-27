# Building a Bartendro SD card

Two ways, and they end in the same machine:

- **Flash the ready-made image.** Nothing to clone and nothing to run -- write
  it to a card, boot, and open a browser. Section 0.
- **Flash stock Raspberry Pi OS and provision it from a checkout**, with
  `scripts/bootstrap.sh`. The way to go when you are working on the code, and
  what the image is built by. Sections 1 onwards.

Either way the target is **Raspberry Pi OS 64-bit, Bookworm or newer**. The
server needs Python 3.11+, which rules out the old Raspbian images the original
Bartendro shipped on. Any Pi that runs it will do, the Pi 5 included.

---

## 0. The ready-made image

Download `bartendro-<version>.img.xz` from the repository's GitHub Releases
and write it with Raspberry Pi Imager (*Choose OS → Use custom*). Imager's
settings are optional and all of them are honoured:

- **Nothing set** -- the machine comes up as its own open wifi network,
  `bartendro`. Join it and open `http://10.0.0.1/`.
- **Wifi set** -- it joins your network instead, and is at
  `http://bartendro.local/`. If it cannot connect within 45 seconds -- a
  mistyped password, a network out of range -- it puts up the `bartendro`
  hotspot anyway, so a headless machine is never stranded. Until somebody picks
  a mode on **Admin → Network**, that is the rule; once they have, it is theirs.
- **Wifi country** -- the hotspot needs one. The image assumes **US**; set yours
  in Imager if you are elsewhere.
- **A user and SSH** -- the image has neither, like stock Raspberry Pi OS. Set
  both if you want a shell; the web interface needs neither. That user is
  given the checkout on first boot, so `scripts/deploy.sh` works against the
  machine from then on, exactly as on one set up by bootstrap.

Then section 5: the first browser to open it makes the administrator.

What the image does on its first boot, and nothing more: picks the GPIO
package for the board it is in (a Pi 5 needs a different one, which the image
carries, since a machine on its own hotspot has no internet), lifts the
soft block on the radio, and makes the two secrets that must differ between
machines -- Caddy's certificate authority and the session key. Neither is in
the image.

### Building the image

```sh
./scripts/build-image.sh      # -> dist-image/bartendro-<version>.img.xz
```

Needs Docker and Node. It downloads the pinned Raspberry Pi OS Lite release
(checksum checked), builds the frontend, and runs `provision.sh` *inside* the
image in a privileged arm64 container -- the same script bootstrap runs on a
Pi, with the parts only a real Pi can answer left to
`scripts/image/firstboot.sh`. On an arm64 machine that takes minutes; on an
Intel one Docker emulates arm64 and it takes a good deal longer.

Pushing a `v*` tag builds it on GitHub's arm64 runners and attaches it to the
release (`.github/workflows/image.yml`); running the workflow by hand leaves it
as an artifact to try first. To follow a new Raspberry Pi OS release, change
the URL and checksum at the top of `build-image.sh` together.

---

## 1. Flash the card

### Raspberry Pi Imager, if it works for you

balenaEtcher writes the image faithfully but it **cannot pre-configure the
OS**. Imager can, and that matters here: since Bookworm there is no default
`pi` user and SSH is off, so a card flashed with Etcher boots with no way in
except a monitor and keyboard.

In Imager, pick *Raspberry Pi OS (64-bit)*, then open the settings gear before
writing and set:

- hostname `bartendro`
- a username and password
- **enable SSH**
- your wifi network — the Pi needs internet to install packages

### `scripts/flash-card.sh`, if it does not

Imager 2.0.11.1 segfaults partway through writing on macOS 26, which is why
this script exists. It does the same job with `dd` and a `custom.toml`, and
unlike the GUI it is repeatable:

```sh
./scripts/flash-card.sh ~/Downloads/raspios-arm64-lite.img.xz disk3
```

Run it with no disk argument and it lists the removable disks actually attached
rather than letting you guess — card device numbers shift between insertions.
It prompts for the password and writes a hash to the card, never the plaintext.
macOS only.

### If the customisation does not take

`custom.toml` is only read once, by a first-boot hook (`init=.../firstboot` in
`cmdline.txt`). If the card has been booted before, that hook is already gone
and the file is ignored silently — you get the interactive setup wizard
instead. Two ways to tell a card has already booted:

```sh
grep -o 'init=[^ ]*' /Volumes/bootfs/cmdline.txt   # missing => already booted
diskutil list external                             # rootfs grown past ~2.4 GB
```

The fix is to reflash rather than to edit `custom.toml`, which will not be
re-read. If you would rather finish setting the machine up by hand at the
console, see *Configuring wifi and SSH by hand* below.

---

## 2. One command from your laptop

Once the Pi boots, is on the network and answers SSH, everything else is one
command:

```sh
./scripts/bootstrap.sh                     # bartendro@bartendro.local
./scripts/bootstrap.sh pi@10.42.10.40      # somewhere else
SOFTWARE_ONLY=1 ./scripts/bootstrap.sh     # bench, no router board wired
```

It records the host key, checks sudo, copies this repo to `/opt/bartendro`,
runs `provision.sh` on the Pi, builds the frontend **on your laptop** and
rsyncs it over, reboots for the I2C and UART changes, and then waits for
`/ws/status` to answer 200 before it says Ready. If the server is not healthy
it prints the last 25 lines of the log rather than claiming success.

Safe to re-run -- the machine's own database, session key, pump map and
uploads are never copied over -- but it is for setting a machine up. The
ordinary way to push a change to one that is already running is
`./scripts/deploy.sh`, or `./scripts/deploy.sh --ui` for the frontend alone.

Everything below is what that command does, for when you want to do a piece of
it by hand or work out why it did not.

---

## 3. The long way round

```sh
ssh bartendro@bartendro.local        # or the IP from your router

sudo mkdir -p /opt/bartendro
sudo chown "$USER" /opt/bartendro
git clone <your-bartendro-remote> /opt/bartendro
```

`/opt/bartendro` is only the path the shipped Caddy and systemd files assume;
`provision.sh` rewrites them to wherever the repo actually is.

The frontend is built on your laptop rather than on the Pi — installing a Node
toolchain on the robot is not worth it. It lives in `frontend/` in this repo:

```sh
cd frontend
npm ci
npm run build
rsync -av dist/ bartendro@bartendro.local:/opt/bartendro/www/
```

`./scripts/deploy.sh --ui` does those last two lines. Nothing needs restarting
— Caddy serves the files straight off disk.

Then, on the Pi:

```sh
cd /opt/bartendro
sudo ./scripts/provision.sh
sudo reboot
```

It is idempotent, so re-run it after pulling new code. What it does:

| Step | Why |
|---|---|
| Installs Caddy, memcached, avahi, NetworkManager, i2c-tools, sqlite3 | Runtime |
| Adds Caddy's own apt repository if Debian has no package for it | Bookworm does not always carry one |
| `dtparam=i2c_arm=on`, `enable_uart=1` | The buses that pour drinks |
| Strips `console=serial0` from `cmdline.txt`, disables `serial-getty` | A login console on that UART fights the router board for the port |
| Installs `uv` and syncs Python deps | Flask 3 / SQLAlchemy 2 stack |
| Picks `RPi.GPIO` **or** `rpi-lgpio` | See *Pi 5* below |
| Creates `bartendro.db`, backs up any existing one, runs `alembic upgrade head` | Schema |
| Writes `/etc/caddy/Caddyfile` and every address the machine answers on | See *https* below |
| Disables nginx if an older provisioning left it holding port 80 | Two servers cannot both have it |
| Installs a `bartendro` systemd unit | Replaces the old restartd setup |
| Sets the hostname to `bartendro`, unless somebody chose another | Makes `bartendro.local` resolve |

The reboot is not optional — the I2C and UART changes only take effect then.

---

## 4. https, and why the phone needs it

Chrome offers Web NFC to a secure context and nothing else, so **reading a
glass with a phone means https**. There is no public name to get a real
certificate for, and the machine spends half its life serving its own wifi with
no route to a certificate authority — so Caddy runs an authority of its own,
issues twelve hours at a time and renews itself. Nothing expires quietly two
years from now.

Plain http is served as plain http, deliberately: Caddy's redirect to https is
switched off, because a browser that has not been taught to trust this
machine's authority meets a full-page warning, and that would be the first
thing every guest saw.

The one thing you do by hand, once per phone, is teach it to trust that
authority:

```
http://bartendro.local/bartendro-ca.crt
```

then **Settings → Security → Encryption & credentials → Install a certificate
→ CA certificate**. The glasses page can then read tags with the phone looking
at it.

`provision.sh` writes the addresses the machine answers on into
`/etc/default/bartendro-caddy`. A browser opening `https://10.0.0.1/` sends no
server name — there is no name to send — so the certificate has to exist before
the connection does, which is why they are spelled out rather than issued on
demand. **Re-run `provision.sh` after the machine moves to a network you want
to reach it by address on.**

---

## 5. Nobody can log in yet

The machine ships with no administrator password rather than with one everybody
knows. Open it in a browser and the first thing it does is ask you to make one:

```
http://bartendro.local/        (on a normal network)
http://10.0.0.1/               (when serving its own wifi)
```

The first browser to ask claims the machine for thirty minutes, so two people
opening a brand new Bartendro at once do not both end up an administrator.

---

## 6. Choose how it joins the network

Log in and go to **Admin → Network**. Two modes:

- **Own hotspot** — broadcasts `bartendro`, and the machine is at `10.0.0.1`.
  This is the party mode: no infrastructure needed.
- **Join an existing network** — sits on your wifi like anything else. Reach it
  at `bartendro.local`.

Switching to a network is probationary: if it cannot get an IP within 45
seconds it puts the hotspot back automatically, so a mistyped password cannot
strand a headless machine.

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

### The tag reader

A USB reader is a keyboard as far as Linux is concerned, and it types the tag
number followed by Enter. `bartendro/scanner.py` finds it by name and grabs the
device, so tags do not land in whatever has focus. Readers name themselves
badly — one calls itself `ARM CM0 USB HID Keyboard` and says nothing about
RFID — so if yours is not found, put its name in `/etc/default/bartendro`:

```sh
BARTENDRO_SCANNER_NAME="ARM CM0 USB HID Keyboard"
```

`journalctl -u bartendro -b | grep -i "tag reader"` says which it picked, or
that it found none. A machine with no reader still works; tags are typed in
instead.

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
empty `wifi list` means the radio is still blocked — check `rfkill list`, and
set the country code, which is what unblocks it.

These are NetworkManager commands, which is the same stack the Network admin
page drives, so getting this far also confirms that page will work.

---

## Troubleshooting

```sh
systemctl status bartendro
journalctl -u bartendro -f
sudo caddy validate --config /etc/caddy/Caddyfile
journalctl -u caddy -n 50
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

**Frontend loads but every API call fails.** Caddy is up and Flask is not:
`journalctl -u bartendro -n 50`.

**The browser warns about the certificate.** Expected until the phone or laptop
has been taught this machine's authority — see *https* above. Plain http keeps
working; what it costs is Web NFC, so the glasses page cannot scan with that
phone.

**A page is served but the API 404s, or an admin page reloads to nothing.**
Caddy serves the React build for everything it does not proxy, and proxies
`/ws/*` and `/static/*` to Flask on 8080. If those stopped agreeing about where
the repo lives, re-run `provision.sh`, which rewrites the Caddyfile from
`scripts/Caddyfile` with the real path.
