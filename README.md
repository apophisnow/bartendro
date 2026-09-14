# Bartendro

Everything that runs a Bartendro drink robot: the board firmware, the hardware
designs, the Flask server that drives the pumps, and the web interface people
actually touch.

This is a fork of the original Party Robotics tree, brought up to Python 3 and
given a new frontend. See [Licence](#licence) below.

## The two halves

| | |
|---|---|
| [`ui/`](ui) | Flask server. Owns the database, the pump driver, and the `/ws/*` JSON API. Python 3.11+, `uv`. |
| [`frontend/`](frontend) | React 19 + TypeScript + Vite. Builds to static files nginx serves. |

They talk over HTTP and nothing else, but they live together so that a change
to the API and the change to its caller are one commit. Keeping them apart is
what let the frontend describe fields the server did not have.

## The contract between them

`ui/bartendro/schema.py` holds a pydantic model per response, and the endpoints
serialise through them. Everything else is generated from there:

```
ui/bartendro/schema.py   ->   ui/openapi.json   ->   frontend/src/schema.d.ts
                    uv run scripts/gen-openapi.py    npm run gen:api
```

Two guards keep it honest. A response that does not match its model fails the
request instead of quietly sending something else, and CI checks the committed
spec and types are current -- so changing a response without regenerating
breaks the build rather than the browser.

Every `/ws/` endpoint answers with JSON. Real failures are status codes (400
bad ask, 401 logged out, 503 busy, 500 broken); something that can fail without
being an error, like a pump that will not answer a ping, comes back as
`{ok: false, message}` at 200.

## Quick start

```sh
./scripts/dev.sh
```

Flask with simulated pumps, Vite in front of it, both on
<http://localhost:5173>. Nothing needs to be plugged in. Ctrl-C stops both.

Pass `--hardware` to talk to a router board wired to this machine instead.

## Setting up a robot

A Raspberry Pi that boots, is on the network, and has SSH enabled is the only
prerequisite. From your laptop:

```sh
./scripts/bootstrap.sh                  # bartendro@bartendro.local
./scripts/bootstrap.sh pi@10.42.10.40   # somewhere else
```

That installs packages, enables I²C and the UART, builds the venv, creates the
database, installs nginx and the systemd unit, copies a frontend build across,
reboots, and checks the machine answers. Safe to re-run.

Afterwards, to push changes:

```sh
./scripts/deploy.sh          # both halves
./scripts/deploy.sh --api    # Flask only
./scripts/deploy.sh --ui     # frontend only -- the fast loop
```

## On the robot

Everything lives in `/opt/bartendro`.

```
nginx :80                the only thing exposed
  /            ->  www/           the frontend build
  /ws/         ->  127.0.0.1:8080 Flask, via systemd (bartendro.service)
  /static/     ->  127.0.0.1:8080 uploaded drink photos
```

Flask runs as root: the router board is reached over I²C and the serial port,
the status LED over GPIO, and the wifi switching shells out to `nmcli`.

Four things on the machine are never overwritten by a deploy, because the
robot's copies are the real ones: `ui/bartendro.db`, `ui/dispensers.json`
(which pump is on which port), the uploaded images under
`ui/content/static/images/`, and `.venv` (built for the Pi's architecture).

## Tests

```sh
uv run pytest                        # the server
cd frontend && npm test              # the frontend
uv run scripts/gen-openapi.py --check  # the spec still matches the endpoints
```

## Layout

```
ui/          Flask server, the database, and the pump driver.
frontend/    React web interface.
firmware/    C for the dispenser and router boards.
hardware/    Schematics and layouts for those boards.
scripts/     dev, bootstrap, deploy, gen-openapi, and the systemd and nginx config.
docs/        Notes on the dispenser boards and the SD card image.
```

## Licence

Created by Pierre Michael and Robert Kaye. Copyright © Party Robotics 2010–2013.

Source code is under the GNU General Public License 2.0. The hardware
schematics and layouts are under Creative Commons Attribution-ShareAlike 3.0
Unported. Subdirectories may carry their own README and COPYING files.
